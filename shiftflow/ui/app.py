import os
import shutil
import tempfile
import zipfile
from pathlib import Path
import pandas as pd
from fastapi import FastAPI, Request, Form, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

from shiftflow.readers.csv_excel import CSVExcelReader
from shiftflow.core.profiler import profile_tables
from shiftflow.core.inference import propose_schema
from shiftflow.writers.sqlite_writer import SQLiteWriter
from shiftflow.validation.checks import run_all_checks
from shiftflow.validation.report import format_audit_report

app = FastAPI(title="ShiftFlow Normalizer UI")

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
STATIC_DIR = Path(__file__).resolve().parent / "static"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

def cleanup_files(*filepaths):
    """Safely delete files and their temporary directories after they have been served."""
    for path in filepaths:
        if path and os.path.exists(path):
            try:
                if os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            except OSError:
                pass
                
    # Clean up the containing temporary folder for the uploaded data
    if filepaths and filepaths[0]:
        temp_file_path = filepaths[0]
        temp_dir = os.path.dirname(temp_file_path)
        sys_temp = tempfile.gettempdir()
        # Verify temp_dir is a direct subdirectory of sys_temp, and is not sys_temp itself
        if os.path.exists(temp_dir) and Path(sys_temp) in Path(temp_dir).parents:
            try:
                shutil.rmtree(temp_dir)
            except OSError:
                pass

@app.get("/", response_class=HTMLResponse)
async def get_upload_page(request: Request):
    return templates.TemplateResponse(request=request, name="upload.html", context={})

@app.post("/upload", response_class=HTMLResponse)
async def upload_file(
    request: Request,
    file: UploadFile = File(...)
):
    # Extract original file suffix to preserve CSV vs Excel reading behavior
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".csv", ".xlsx", ".xls"):
        raise HTTPException(status_code=400, detail="Invalid file extension. Only CSV and Excel are supported.")
        
    # Use tempfile to create a unique temporary directory to preserve the original filename in its stem
    temp_dir = tempfile.mkdtemp()
    temp_file_path = os.path.join(temp_dir, Path(file.filename or "uploaded_file").name)
    
    try:
        with open(temp_file_path, 'wb') as tmp:
            shutil.copyfileobj(file.file, tmp)
    except Exception as e:
        if os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except OSError:
                pass
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded file: {e}")
        
    try:
        # Read using CSVExcelReader
        reader = CSVExcelReader()
        tables = reader.read(temp_file_path)
        
        # Profile and propose schema
        profiles = profile_tables(tables)
        schema = propose_schema(tables, profiles)
        
        # Render the review page
        return templates.TemplateResponse(
            request=request,
            name="review.html",
            context={
                "schema": schema,
                "temp_file_path": temp_file_path,
                "input_filename": file.filename
            }
        )
    except Exception as e:
        # Clean up temp file and directory on parsing/inference failure
        if os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except OSError:
                pass
        raise HTTPException(status_code=500, detail=f"Inference pipeline failed: {e}")

@app.post("/generate")
async def generate(
    background_tasks: BackgroundTasks,
    temp_file_path: str = Form(...),
    accepted_tables: list[str] = Form(default=[])
):
    # Note: Passing the temp file path through a hidden form field means a modified request
    # could point the server at an arbitrary readable file — acceptable for a local single-user
    # Phase 1 tool, but a known security limitation.
    
    if not os.path.exists(temp_file_path):
        raise HTTPException(status_code=400, detail="Temporary upload file not found.")
        
    db_temp_path = None
    report_temp_path = None
    zip_temp_path = None
    
    try:
        # 1. Read original tables using temp path
        reader = CSVExcelReader()
        tables = reader.read(temp_file_path)
        
        # 2. Re-profile and run inference
        profiles = profile_tables(tables)
        schema = propose_schema(tables, profiles)
        
        # 3. Reconstruct schema based on accepted_tables selection
        rejected_tables = [t for t in schema.tables if t.name != t.source_table and t.name not in accepted_tables]
        
        restored_columns = {}
        restored_fks_to_remove = {}
        for rt in rejected_tables:
            pk_col = next((c for c in rt.columns if c.is_primary_key), None)
            if pk_col:
                if rt.source_table not in restored_fks_to_remove:
                    restored_fks_to_remove[rt.source_table] = []
                restored_fks_to_remove[rt.source_table].append(pk_col.name)
                
            dependents = [c for c in rt.columns if not c.is_primary_key]
            if rt.source_table not in restored_columns:
                restored_columns[rt.source_table] = []
            restored_columns[rt.source_table].extend(dependents)
            
        final_tables = []
        for t in schema.tables:
            if t.name in [rt.name for rt in rejected_tables]:
                continue
                
            if t.name == t.source_table:
                new_cols = []
                for col in t.columns:
                    if col.name in restored_fks_to_remove.get(t.name, []):
                        col.is_foreign_key = False
                        col.references_table = None
                        col.references_column = None
                    new_cols.append(col)
                    
                for d_col in restored_columns.get(t.name, []):
                    new_cols.append(d_col)
                    
                t.columns = new_cols
                
            final_tables.append(t)
            
        schema.tables = final_tables
        
        # 4. Create a unique temp SQLite file using tempfile module
        fd_db, db_temp_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd_db)  # Close file descriptor so SQLiteWriter can open it
        
        # 5. Write to database
        writer = SQLiteWriter()
        writer.write(schema, tables, db_temp_path)
        
        # 6. Run validation checks and generate audit report
        report = run_all_checks(schema, tables, db_temp_path)
        report_text = format_audit_report(report)
        
        # 7. Write audit report to a temporary text file
        fd_rep, report_temp_path = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(fd_rep, 'w', encoding='utf-8') as rep_f:
            rep_f.write(report_text)
            
        # 8. Create a temporary ZIP file containing both files
        fd_zip, zip_temp_path = tempfile.mkstemp(suffix=".zip")
        os.close(fd_zip)
        
        with zipfile.ZipFile(zip_temp_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(db_temp_path, arcname="normalized_schema.sqlite")
            zf.write(report_temp_path, arcname="audit_report.txt")
            
        # 9. Schedule background task to delete all temporary files
        background_tasks.add_task(
            cleanup_files,
            temp_file_path,
            db_temp_path,
            report_temp_path,
            zip_temp_path
        )
        
        # 10. Return ZIP response
        return FileResponse(
            zip_temp_path,
            media_type="application/zip",
            filename="migration_package.zip"
        )
        
    except Exception as e:
        # Failsafe Cleanup: delete any files/folders created so far in the try block
        for path in (temp_file_path, db_temp_path, report_temp_path, zip_temp_path):
            if path and os.path.exists(path):
                try:
                    if os.path.isdir(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        # Clean up containing directory of upload if it exists
        if temp_file_path:
            temp_dir = os.path.dirname(temp_file_path)
            if os.path.exists(temp_dir) and "tmp" in Path(temp_dir).name:
                try:
                    shutil.rmtree(temp_dir)
                except OSError:
                    pass
        raise HTTPException(status_code=500, detail=f"Database generation failed: {e}")
