import os
import shutil
import tempfile
from pathlib import Path
import pandas as pd
from fastapi import FastAPI, Request, Form, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.templating import Jinja2Templates

from shiftflow.readers.csv_excel import CSVExcelReader
from shiftflow.core.profiler import profile_tables
from shiftflow.core.inference import propose_schema
from shiftflow.writers.sqlite_writer import SQLiteWriter

app = FastAPI(title="ShiftFlow Normalizer UI")

TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

def cleanup_files(temp_file_path, db_temp_path):
    """Safely delete files and their temporary directories after they have been served."""
    if temp_file_path and os.path.exists(temp_file_path):
        try:
            os.remove(temp_file_path)
        except OSError:
            pass
        # Clean up the containing temporary directory
        temp_dir = os.path.dirname(temp_file_path)
        if os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except OSError:
                pass
                
    if db_temp_path and os.path.exists(db_temp_path):
        try:
            os.remove(db_temp_path)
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
        fd, db_temp_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)  # Close file descriptor so SQLiteWriter can open it
        
        # 5. Write to database
        writer = SQLiteWriter()
        writer.write(schema, tables, db_temp_path)
        
        # 6. Schedule background task to delete both temp files after response completes
        background_tasks.add_task(cleanup_files, temp_file_path, db_temp_path)
        
        # 7. Serve file response
        return FileResponse(
            db_temp_path,
            media_type="application/x-sqlite3",
            filename="normalized_schema.sqlite"
        )
    except Exception as e:
        # Clean up both temp files on error
        if os.path.exists(temp_file_path):
            try:
                os.remove(temp_file_path)
            except OSError:
                pass
            temp_dir = os.path.dirname(temp_file_path)
            if os.path.exists(temp_dir):
                try:
                    shutil.rmtree(temp_dir)
                except OSError:
                    pass
        if db_temp_path and os.path.exists(db_temp_path):
            try:
                os.remove(db_temp_path)
            except OSError:
                pass
        raise HTTPException(status_code=500, detail=f"Database generation failed: {e}")
