import os
import re
import sqlite3
import tempfile
import pytest
import zipfile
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
    assert "Extracted from functional dependency: customer_id -&gt; customer_name, customer_email" in html
    assert "Extracted from functional dependency: product_id -&gt; product_name, price" in html
    assert "Original table containing facts and foreign keys." in html
    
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

def test_ui_generate_with_rejection(tmp_path):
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
    generate_response = client.post(
        "/generate",
        data={
            "temp_file_path": temp_file_path,
            "accepted_tables": ["products"]
        }
    )
    
    # Assert
    assert generate_response.status_code == 200
    assert generate_response.headers["content-type"] == "application/zip"
    
    # Write response bytes to a temporary zip file and extract
    zip_tmp_path = os.path.join(tmp_path, "rejection_test.zip")
    with open(zip_tmp_path, "wb") as z_f:
        z_f.write(generate_response.content)
        
    try:
        with zipfile.ZipFile(zip_tmp_path, 'r') as zf:
            namelist = zf.namelist()
            assert "normalized_schema.sqlite" in namelist
            assert "audit_report.txt" in namelist
            
            db_tmp_path = os.path.join(tmp_path, "rejection_extracted.sqlite")
            with open(db_tmp_path, "wb") as db_f:
                db_f.write(zf.read("normalized_schema.sqlite"))
                
            report_text = zf.read("audit_report.txt").decode("utf-8")
            assert "SHIFTFLOW AUDIT REPORT" in report_text
            assert "OVERALL: PASSED" in report_text
            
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
        if os.path.exists(zip_tmp_path):
            os.remove(zip_tmp_path)

def test_ui_generate_all_accepted(tmp_path):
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
    assert generate_response.headers["content-type"] == "application/zip"
    
    zip_tmp_path = os.path.join(tmp_path, "all_accepted_test.zip")
    with open(zip_tmp_path, "wb") as z_f:
        z_f.write(generate_response.content)
        
    try:
        with zipfile.ZipFile(zip_tmp_path, 'r') as zf:
            namelist = zf.namelist()
            assert "normalized_schema.sqlite" in namelist
            assert "audit_report.txt" in namelist
            
            db_tmp_path = os.path.join(tmp_path, "all_accepted_extracted.sqlite")
            with open(db_tmp_path, "wb") as db_f:
                db_f.write(zf.read("normalized_schema.sqlite"))
                
            report_text = zf.read("audit_report.txt").decode("utf-8")
            assert "SHIFTFLOW AUDIT REPORT" in report_text
            assert "OVERALL: PASSED" in report_text
            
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
        if os.path.exists(zip_tmp_path):
            os.remove(zip_tmp_path)

def test_ui_generate_cleanup(tmp_path, monkeypatch):
    csv_path = Path(__file__).parent / "fixtures" / "orders_denormalized.csv"
    
    # Record paths created via tempfile.mkstemp
    created_mkstemp_paths = []
    original_mkstemp = tempfile.mkstemp
    
    def mock_mkstemp(*args, **kwargs):
        fd, path = original_mkstemp(*args, **kwargs)
        created_mkstemp_paths.append(path)
        return fd, path
        
    monkeypatch.setattr(tempfile, "mkstemp", mock_mkstemp)
    
    # --- Path A: Success Cleanup ---
    with open(csv_path, "rb") as f:
        upload_resp = client.post("/upload", files={"file": (csv_path.name, f, "text/csv")})
    match = re.search(r'name="temp_file_path" value="([^"]+)"', upload_resp.text)
    temp_file_path = match.group(1)
    temp_dir = os.path.dirname(temp_file_path)
    
    # Assert temp upload dir and file exist before generate
    assert os.path.exists(temp_file_path)
    assert os.path.exists(temp_dir)
    
    # Call generate (TestClient runs BackgroundTasks synchronously)
    gen_resp = client.post("/generate", data={"temp_file_path": temp_file_path, "accepted_tables": ["products"]})
    assert gen_resp.status_code == 200
    
    # Assert upload files and folders are cleaned up from disk
    assert not os.path.exists(temp_file_path)
    assert not os.path.exists(temp_dir)
    
    # Assert all generated db, report text, and zip files are cleaned up from disk
    assert len(created_mkstemp_paths) > 0
    for path in created_mkstemp_paths:
        assert not os.path.exists(path)
        
    # Reset paths list for Path B
    created_mkstemp_paths.clear()

    # --- Path B: Failure Cleanup ---
    with open(csv_path, "rb") as f:
        upload_resp = client.post("/upload", files={"file": (csv_path.name, f, "text/csv")})
    match = re.search(r'name="temp_file_path" value="([^"]+)"', upload_resp.text)
    temp_file_path = match.group(1)
    temp_dir = os.path.dirname(temp_file_path)
    
    # Monkeypatch zipfile to raise error during generate execution
    def mock_zip_write(*args, **kwargs):
        raise RuntimeError("Forced Zip Compression Failure")
    monkeypatch.setattr(zipfile.ZipFile, "write", mock_zip_write)
    
    gen_resp = client.post("/generate", data={"temp_file_path": temp_file_path, "accepted_tables": ["products"]})
    assert gen_resp.status_code == 500
    assert "Forced Zip Compression Failure" in gen_resp.text
    
    # Assert upload files and folders are still cleaned up from disk on error
    assert not os.path.exists(temp_file_path)
    assert not os.path.exists(temp_dir)
    
    # Assert all generated db and report text files are cleaned up on failure (zip file may not be created)
    assert len(created_mkstemp_paths) > 0
    for path in created_mkstemp_paths:
        assert not os.path.exists(path)
