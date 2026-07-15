import os
import re
import sqlite3
import tempfile
import pytest
from pathlib import Path
from fastapi.testclient import TestClient

from shiftflow.ui.app import app

client = TestClient(app)

def test_ui_upload():
    # Arrange
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    
    # Act
    with open(csv_path, "rb") as f:
        response = client.post(
            "/upload",
            files={"file": (csv_path.name, f, "text/csv")}
        )
        
    # Assert
    assert response.status_code == 200
    html = response.text
    assert "customers" in html
    assert "products" in html
    assert "orders_denormalized" in html
    
    # Verify the hidden field containing temp path is present
    assert "temp_file_path" in html
    match = re.search(r'name="temp_file_path" value="([^"]+)"', html)
    assert match is not None
    temp_file_path = match.group(1)
    assert os.path.exists(temp_file_path)
    
    # Clean up file and its parent temp directory manually since this test doesn't call /generate
    if os.path.exists(temp_file_path):
        os.remove(temp_file_path)
        temp_dir = os.path.dirname(temp_file_path)
        if os.path.exists(temp_dir):
            import shutil
            shutil.rmtree(temp_dir)

def test_ui_generate_with_rejection():
    # Arrange
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    
    # Act - Step 1: Upload to get temp path
    with open(csv_path, "rb") as f:
        upload_response = client.post(
            "/upload",
            files={"file": (csv_path.name, f, "text/csv")}
        )
    html = upload_response.text
    match = re.search(r'name="temp_file_path" value="([^"]+)"', html)
    temp_file_path = match.group(1)
    
    # Act - Step 2: Call generate with products accepted, customers rejected
    # (By omitting "customers" from accepted_tables form fields)
    generate_response = client.post(
        "/generate",
        data={
            "temp_file_path": temp_file_path,
            "accepted_tables": ["products"]
        }
    )
    
    # Assert
    assert generate_response.status_code == 200
    assert generate_response.headers["content-type"] == "application/x-sqlite3"
    
    # Write response bytes to a temporary file to query it
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as db_tmp:
        db_tmp.write(generate_response.content)
        db_tmp_path = db_tmp.name
        
    try:
        # Check SQLite db contents
        conn = sqlite3.connect(db_tmp_path)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = {row[0] for row in cursor.fetchall()}
            
            # Assert "customers" table is merged/not created, but "products" exists
            assert "customers" not in tables
            assert "products" in tables
            assert "orders_denormalized" in tables
            
            # Assert that customer_name and customer_email are merged back to orders_denormalized
            cursor.execute("PRAGMA table_info(orders_denormalized);")
            columns = {row[1] for row in cursor.fetchall()}
            assert "customer_name" in columns
            assert "customer_email" in columns
            assert "customer_id" in columns
        finally:
            conn.close()
    finally:
        if os.path.exists(db_tmp_path):
            os.remove(db_tmp_path)

def test_ui_generate_all_accepted():
    # Arrange
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    
    # Act - Step 1: Upload to get temp path
    with open(csv_path, "rb") as f:
        upload_response = client.post(
            "/upload",
            files={"file": (csv_path.name, f, "text/csv")}
        )
    html = upload_response.text
    match = re.search(r'name="temp_file_path" value="([^"]+)"', html)
    temp_file_path = match.group(1)
    
    # Act - Step 2: Call generate with all extracted tables accepted
    generate_response = client.post(
        "/generate",
        data={
            "temp_file_path": temp_file_path,
            "accepted_tables": ["customers", "products"]
        }
    )
    
    # Assert
    assert generate_response.status_code == 200
    
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as db_tmp:
        db_tmp.write(generate_response.content)
        db_tmp_path = db_tmp.name
        
    try:
        # Check SQLite db contents
        conn = sqlite3.connect(db_tmp_path)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = {row[0] for row in cursor.fetchall()}
            
            # Assert both "customers" and "products" tables exist
            assert "customers" in tables
            assert "products" in tables
            assert "orders_denormalized" in tables
            
            # Verify records exist inside products and customers
            cursor.execute("SELECT COUNT(*) FROM customers;")
            assert cursor.fetchone()[0] == 4
            cursor.execute("SELECT COUNT(*) FROM products;")
            assert cursor.fetchone()[0] == 5
        finally:
            conn.close()
    finally:
        if os.path.exists(db_tmp_path):
            os.remove(db_tmp_path)
