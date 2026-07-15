import os
import pytest
import pandas as pd
from pathlib import Path
from shiftflow.readers.csv_excel import CSVExcelReader
from shiftflow.core.schema import ColumnProposal, TableProposal, SchemaProposal

def test_csv_excel_reader_csv():
    # Arrange
    reader = CSVExcelReader()
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    
    # Act
    tables = reader.read(str(csv_path))
    
    # Assert
    assert isinstance(tables, dict)
    assert "orders_denormalized" in tables
    
    df = tables["orders_denormalized"]
    assert isinstance(df, pd.DataFrame)
    assert df.shape[0] == 30
    assert df.shape[1] == 9
    
    expected_cols = [
        "order_id", "customer_id", "customer_name", "customer_email",
        "product_id", "product_name", "price", "quantity", "order_date"
    ]
    assert list(df.columns) == expected_cols
    
    # Check specific row values
    assert df.iloc[0]["customer_id"] == "C101"
    assert df.iloc[0]["customer_name"] == "Alice Smith"
    assert df.iloc[0]["product_id"] == "P201"
    assert df.iloc[0]["price"] == 25.50

def test_csv_excel_reader_excel():
    # Arrange
    reader = CSVExcelReader()
    excel_path = Path(__file__).parent / "fixtures" / "multi_sheet_fixture.xlsx"
    
    # Act
    tables = reader.read(str(excel_path))
    
    # Assert
    assert isinstance(tables, dict)
    assert len(tables) == 2
    assert "SheetOne" in tables
    assert "SheetTwo" in tables
    
    df1 = tables["SheetOne"]
    assert df1.shape == (2, 2)
    assert list(df1.columns) == ["id", "val"]
    assert list(df1["val"]) == ["A", "B"]
    
    df2 = tables["SheetTwo"]
    assert df2.shape == (3, 2)
    assert list(df2.columns) == ["code", "num"]
    assert list(df2["num"]) == [10, 20, 30]

def test_csv_excel_reader_file_not_found():
    reader = CSVExcelReader()
    with pytest.raises(FileNotFoundError):
        reader.read("non_existent_file.csv")

def test_csv_excel_reader_unsupported_format(tmp_path):
    reader = CSVExcelReader()
    txt_file = tmp_path / "test.txt"
    txt_file.write_text("some content")
    with pytest.raises(ValueError) as excinfo:
        reader.read(str(txt_file))
    assert "Unsupported file format" in str(excinfo.value)

def test_schema_proposal_dataclasses():
    # Basic sanity check that dataclasses are defined with the specified fields
    col = ColumnProposal(
        name="id",
        inferred_type="integer",
        nullable=False,
        is_primary_key=True
    )
    assert col.name == "id"
    assert col.inferred_type == "integer"
    assert not col.nullable
    assert col.is_primary_key
    assert not col.is_foreign_key
    assert col.references_table is None
    assert col.references_column is None
    assert col.confidence == 1.0
    
    tbl = TableProposal(
        name="users",
        source_table="raw_users",
        columns=[col],
        notes=["Found primary key id"]
    )
    assert tbl.name == "users"
    assert tbl.source_table == "raw_users"
    assert tbl.columns == [col]
    assert tbl.notes == ["Found primary key id"]
    
    schema = SchemaProposal(
        tables=[tbl],
        warnings=["No foreign keys detected"]
    )
    assert schema.tables == [tbl]
    assert schema.warnings == ["No foreign keys detected"]
