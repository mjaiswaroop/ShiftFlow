import os
import sqlite3
from pathlib import Path
from datetime import datetime
import pandas as pd
from shiftflow.writers.base import Writer
from shiftflow.core.schema import SchemaProposal

TYPE_MAP = {
    "integer": "INTEGER",
    "float": "REAL",
    "text": "TEXT",
    "date": "TEXT",
    "boolean": "INTEGER"
}

class SQLiteWriter(Writer):
    def write(self, schema: SchemaProposal, tables: dict[str, pd.DataFrame], output_path: str) -> None:
        """Materialize the accepted schema proposal into a real database file."""
        out_p = Path(output_path)
        temp_path = out_p.with_suffix(out_p.suffix + ".tmp")
        
        conn = None
        try:
            try:
                conn = sqlite3.connect(str(temp_path))
                conn.execute("PRAGMA foreign_keys = ON;")
                cursor = conn.cursor()
                
                # 1. CREATE TABLE statements (dependencies first)
                for table_proposal in schema.tables:
                    column_defs = []
                    fk_defs = []
                    for col in table_proposal.columns:
                        sql_type = TYPE_MAP.get(col.inferred_type, "TEXT")
                        col_def = f"{col.name} {sql_type}"
                        if col.is_primary_key:
                            # Note: SQLite doesn't enforce NOT NULL on non-INTEGER PRIMARY KEY columns by default;
                            # this relies on PK candidates already having null_count == 0 from inference.
                            col_def += " PRIMARY KEY"
                        elif not col.nullable:
                            col_def += " NOT NULL"
                        column_defs.append(col_def)
                        
                        if col.is_foreign_key:
                            fk_defs.append(f"FOREIGN KEY ({col.name}) REFERENCES {col.references_table} ({col.references_column})")
                            
                    all_defs = column_defs + fk_defs
                    create_sql = f"CREATE TABLE {table_proposal.name} (\n    " + ",\n    ".join(all_defs) + "\n);"
                    cursor.execute(create_sql)
                    
                # 2. Insert Data
                for table_proposal in schema.tables:
                    df_source = tables[table_proposal.source_table]
                    cols_to_keep = [col.name for col in table_proposal.columns]
                    
                    df_to_insert = df_source[cols_to_keep]
                    
                    # If it's an extracted table (different name than source), deduplicate by primary key
                    pk_col = next((col.name for col in table_proposal.columns if col.is_primary_key), None)
                    if table_proposal.name != table_proposal.source_table and pk_col:
                        df_to_insert = df_to_insert.drop_duplicates(subset=[pk_col])
                        
                    placeholders = ", ".join(["?"] * len(cols_to_keep))
                    insert_sql = f"INSERT INTO {table_proposal.name} ({', '.join(cols_to_keep)}) VALUES ({placeholders});"
                    
                    # Convert DataFrame rows into lists/tuples converting pd/np nulls to None
                    rows_to_insert = []
                    for r in df_to_insert.itertuples(index=False, name=None):
                        row_values = []
                        for v in r:
                            if pd.isna(v):
                                row_values.append(None)
                            else:
                                if isinstance(v, (pd.Timestamp, datetime)):
                                    row_values.append(v.isoformat())
                                elif hasattr(v, 'item') and not isinstance(v, str):
                                    row_values.append(v.item())
                                else:
                                    row_values.append(v)
                        rows_to_insert.append(tuple(row_values))
                        
                    self._execute_insert(cursor, insert_sql, rows_to_insert)
                    
                # 3. Post-write Row Count Verification Sanity Checks
                for table_proposal in schema.tables:
                    cursor.execute(f"SELECT COUNT(*) FROM {table_proposal.name};")
                    actual_count = cursor.fetchone()[0]
                    
                    df_source = tables[table_proposal.source_table]
                    pk_col = next((col.name for col in table_proposal.columns if col.is_primary_key), None)
                    
                    if table_proposal.name == table_proposal.source_table:
                        expected_count = len(df_source)
                    else:
                        expected_count = df_source[pk_col].nunique()
                        
                    if actual_count != expected_count:
                        raise ValueError(
                            f"Row count validation failed for table '{table_proposal.name}'. "
                            f"Expected {expected_count} rows, but database has {actual_count} rows."
                        )
                
                # Commit explicitly before closing connection
                conn.commit()
                
            except Exception:
                if conn:
                    try:
                        conn.rollback()
                    except sqlite3.Error:
                        pass
                raise
            finally:
                if conn:
                    conn.close()
            
            # Atomically replace target path with temp file (now that file lock is released)
            if temp_path.exists():
                os.replace(str(temp_path), str(out_p))
                
        except Exception:
            # Clean up the temp file on any exception
            if temp_path.exists():
                try:
                    os.remove(str(temp_path))
                except OSError:
                    pass
            raise
        
    def _execute_insert(self, cursor, sql, rows):
        cursor.executemany(sql, rows)
