import os
import sys
import sqlite3
import subprocess
import pytest
from pathlib import Path

def test_cli_execution(tmp_path):
    # Arrange
    fixture_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    output_path = tmp_path / "cli_output.db"
    
    # Act
    cmd = [
        sys.executable,
        "-m",
        "shiftflow.cli",
        "infer",
        str(fixture_path),
        "--output",
        str(output_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    
    # Assert - check output messages
    assert "SHIFTFLOW SCHEMA INFERENCE" in result.stdout
    assert "Successfully materialized normalized schema" in result.stdout
    
    # Assert - check file created
    assert output_path.exists()
    
    # Assert - verify SQLite table schema and structure
    with sqlite3.connect(output_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = {row[0] for row in cursor.fetchall()}
        assert "customers" in tables
        assert "products" in tables
        assert "orders_denormalized" in tables
        
        # Verify customer record count
        cursor.execute("SELECT COUNT(*) FROM customers;")
        assert cursor.fetchone()[0] == 4
