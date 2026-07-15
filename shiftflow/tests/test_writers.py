import os
import sqlite3
import pytest
import pandas as pd
from pathlib import Path
from shiftflow.readers.csv_excel import CSVExcelReader
from shiftflow.core.profiler import profile_dataframe
from shiftflow.core.inference import propose_schema
from shiftflow.writers.sqlite_writer import SQLiteWriter
from shiftflow.core.schema import ColumnProposal, TableProposal, SchemaProposal

def test_sqlite_writer_success(tmp_path):
    # Arrange
    reader = CSVExcelReader()
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    tables = reader.read(str(csv_path))
    profiles = {"orders_denormalized": profile_dataframe(tables["orders_denormalized"])}
    schema = propose_schema(tables, profiles)
    
    db_path = tmp_path / "test_output.db"
    writer = SQLiteWriter()
    
    # Act
    writer.write(schema, tables, str(db_path))
    
    # Assert - check file created
    assert db_path.exists()
    
    # Assert - query tables and verify integrity
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        
        # Check tables list in sqlite
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        db_tables = {row[0] for row in cursor.fetchall()}
        assert "customers" in db_tables
        assert "products" in db_tables
        assert "orders_denormalized" in db_tables
        
        # Check row counts
        cursor.execute("SELECT COUNT(*) FROM customers;")
        assert cursor.fetchone()[0] == 4
        
        cursor.execute("SELECT COUNT(*) FROM products;")
        assert cursor.fetchone()[0] == 5
        
        cursor.execute("SELECT COUNT(*) FROM orders_denormalized;")
        assert cursor.fetchone()[0] == 30
        
        # Check FK linkage via a JOIN query
        # Fetch the customer name for the order with order_id = 1
        cursor.execute("""
            SELECT c.customer_name 
            FROM orders_denormalized o
            JOIN customers c ON o.customer_id = c.customer_id
            WHERE o.order_id = 1;
        """)
        cust_name = cursor.fetchone()[0]
        assert cust_name == "Alice Smith"
        
        # Fetch the product name for the order with order_id = 2
        cursor.execute("""
            SELECT p.product_name
            FROM orders_denormalized o
            JOIN products p ON o.product_id = p.product_id
            WHERE o.order_id = 2;
        """)
        prod_name = cursor.fetchone()[0]
        assert prod_name == "Mechanical Keyboard"

def test_sqlite_writer_sanity_check_fails(tmp_path):
    # Arrange
    reader = CSVExcelReader()
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    tables = reader.read(str(csv_path))
    profiles = {"orders_denormalized": profile_dataframe(tables["orders_denormalized"])}
    schema = propose_schema(tables, profiles)
    
    db_path = tmp_path / "failed_test.db"
    
    class CorruptedSQLiteWriter(SQLiteWriter):
        def _execute_insert(self, cursor, sql, rows):
            # Only drop a row when inserting into orders_denormalized
            # to avoid foreign key constraint errors on customer_id/product_id
            if "orders_denormalized" in sql and len(rows) > 0:
                rows = rows[:-1]  # drop one row to cause count mismatch
            super()._execute_insert(cursor, sql, rows)
            
    writer = CorruptedSQLiteWriter()
    
    # Act & Assert
    with pytest.raises(ValueError) as excinfo:
        writer.write(schema, tables, str(db_path))
    assert "Row count validation failed" in str(excinfo.value)
    
    # Verify no partial database files or temp files remain on error
    assert not db_path.exists()
    temp_path = db_path.with_suffix(db_path.suffix + ".tmp")
    assert not temp_path.exists()
