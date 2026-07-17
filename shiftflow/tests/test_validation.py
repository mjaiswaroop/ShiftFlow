import os
import sqlite3
import pytest
import pandas as pd
from pathlib import Path
from shiftflow.readers.csv_excel import CSVExcelReader
from shiftflow.core.profiler import profile_dataframe
from shiftflow.core.inference import propose_schema
from shiftflow.writers.sqlite_writer import SQLiteWriter
from shiftflow.validation.checks import run_all_checks
from shiftflow.validation.report import format_audit_report

def test_validation_happy_path(tmp_path):
    # Arrange
    reader = CSVExcelReader()
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    tables = reader.read(str(csv_path))
    profiles = {"orders_denormalized": profile_dataframe(tables["orders_denormalized"])}
    schema = propose_schema(tables, profiles)
    
    db_path = tmp_path / "happy_path.db"
    writer = SQLiteWriter()
    writer.write(schema, tables, str(db_path))
    
    # Act
    report = run_all_checks(schema, tables, str(db_path))
    report_text = format_audit_report(report)
    
    # Assert
    assert report.passed is True
    assert len(report.orphaned_fks) == 0
    assert len(report.duplicates) == 0
    
    # Check row counts match expected
    for r in report.row_counts:
        assert r.matches is True
        
    assert "OVERALL: PASSED" in report_text
    assert "No orphaned foreign keys found." in report_text
    assert "No duplicate rows found." in report_text

def test_validation_orphaned_fk(tmp_path):
    # Arrange
    reader = CSVExcelReader()
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    tables = reader.read(str(csv_path))
    profiles = {"orders_denormalized": profile_dataframe(tables["orders_denormalized"])}
    schema = propose_schema(tables, profiles)
    
    db_path = tmp_path / "orphaned_test.db"
    writer = SQLiteWriter()
    writer.write(schema, tables, str(db_path))
    
    # Act - Step 1: Connect with FK checks OFF and UPDATE an existing order's customer_id to 'C999'.
    # This isolates the orphan check specifically and avoids row-count mismatches.
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys = OFF;")
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE orders_denormalized
            SET customer_id = 'C999'
            WHERE order_id = 1;
        """)
        conn.commit()
    finally:
        conn.close()
        
    # Act - Step 2: Run checks
    report = run_all_checks(schema, tables, str(db_path))
    report_text = format_audit_report(report)
    
    # Assert
    assert report.passed is False
    assert len(report.orphaned_fks) == 1
    assert report.orphaned_fks[0].table_name == "orders_denormalized"
    assert report.orphaned_fks[0].column_name == "customer_id"
    assert report.orphaned_fks[0].orphaned_row_count == 1
    assert "C999" in report.orphaned_fks[0].sample_orphaned_values
    
    # Row counts should still match since it was an UPDATE
    for r in report.row_counts:
        assert r.matches is True
        
    assert "OVERALL: FAILED" in report_text
    assert "1 orphaned rows found" in report_text
    assert "C999" in report_text

def test_validation_duplicates(tmp_path):
    # Arrange
    reader = CSVExcelReader()
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    tables = reader.read(str(csv_path))
    
    # Append a row to source DataFrame with customer_id 'C105' but name/email identical to C101
    df_orig = tables["orders_denormalized"]
    new_row = df_orig.iloc[0].copy()
    new_row["order_id"] = 999
    new_row["customer_id"] = "C105"
    tables["orders_denormalized"] = pd.concat([df_orig, pd.DataFrame([new_row])], ignore_index=True)
    
    profiles = {"orders_denormalized": profile_dataframe(tables["orders_denormalized"])}
    schema = propose_schema(tables, profiles)
    
    db_path = tmp_path / "duplicate_test.db"
    writer = SQLiteWriter()
    writer.write(schema, tables, str(db_path))
    
    # Act
    report = run_all_checks(schema, tables, str(db_path))
    report_text = format_audit_report(report)
    
    # Assert
    assert len(report.duplicates) == 1
    assert report.duplicates[0].table_name == "customers"
    assert report.duplicates[0].duplicate_group_count == 1
    # Both C101 and duplicate key C105 should be listed in the sample
    assert "C101" in report.duplicates[0].sample_duplicate_keys
    assert "C105" in report.duplicates[0].sample_duplicate_keys
    
    # Passed status is not affected by duplicates (only row count or orphans set it to False)
    assert report.passed is True
    
    assert "OVERALL: PASSED" in report_text
    assert "duplicate row groups found" in report_text
    assert "C101" in report_text
    assert "C105" in report_text
