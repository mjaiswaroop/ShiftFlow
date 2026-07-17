import os
import sqlite3
from pathlib import Path
from dataclasses import dataclass, field
import pandas as pd
from shiftflow.core.schema import SchemaProposal

@dataclass
class RowCountResult:
    table_name: str
    expected: int
    actual: int
    matches: bool

@dataclass
class OrphanFKResult:
    table_name: str
    column_name: str
    references_table: str
    orphaned_row_count: int
    sample_orphaned_values: list

@dataclass
class DuplicateResult:
    table_name: str
    duplicate_group_count: int
    sample_duplicate_keys: list

@dataclass
class AuditReport:
    row_counts: list[RowCountResult] = field(default_factory=list)
    orphaned_fks: list[OrphanFKResult] = field(default_factory=list)
    duplicates: list[DuplicateResult] = field(default_factory=list)
    passed: bool = True

def run_all_checks(schema: SchemaProposal, tables: dict[str, pd.DataFrame], sqlite_path: str) -> AuditReport:
    """Run every check against the written database and original source data."""
    # Convert path to resolved file URI for read-only mode connection to handle Windows paths correctly
    db_uri = Path(sqlite_path).resolve().as_uri() + "?mode=ro"
    
    row_counts = []
    orphaned_fks = []
    duplicates = []
    passed = True
    
    conn = sqlite3.connect(db_uri, uri=True)
    try:
        cursor = conn.cursor()
        
        # 1. Row count reconciliation
        for table_proposal in schema.tables:
            cursor.execute(f"SELECT COUNT(*) FROM {table_proposal.name};")
            actual_count = cursor.fetchone()[0]
            
            df_source = tables[table_proposal.source_table]
            pk_col = next((col.name for col in table_proposal.columns if col.is_primary_key), None)
            
            if table_proposal.name == table_proposal.source_table:
                expected_count = len(df_source)
            else:
                expected_count = df_source[pk_col].nunique()
                
            matches = (expected_count == actual_count)
            if not matches:
                passed = False
                
            row_counts.append(RowCountResult(
                table_name=table_proposal.name,
                expected=expected_count,
                actual=actual_count,
                matches=matches
            ))
            
        # 2. Orphaned FK detection
        for table_proposal in schema.tables:
            for col in table_proposal.columns:
                if col.is_foreign_key:
                    fk_col = col.name
                    ref_table = col.references_table
                    ref_col = col.references_column
                    
                    # Find count of orphaned rows
                    query_count = f"""
                        SELECT COUNT(*) FROM {table_proposal.name}
                        WHERE {fk_col} IS NOT NULL
                          AND {fk_col} NOT IN (SELECT {ref_col} FROM {ref_table});
                    """
                    cursor.execute(query_count)
                    orphaned_count = cursor.fetchone()[0]
                    
                    if orphaned_count > 0:
                        passed = False
                        
                        # Find distinct sample orphaned values
                        query_samples = f"""
                            SELECT DISTINCT {fk_col} FROM {table_proposal.name}
                            WHERE {fk_col} IS NOT NULL
                              AND {fk_col} NOT IN (SELECT {ref_col} FROM {ref_table})
                            LIMIT 5;
                        """
                        cursor.execute(query_samples)
                        samples = [row[0] for row in cursor.fetchall()]
                        
                        orphaned_fks.append(OrphanFKResult(
                            table_name=table_proposal.name,
                            column_name=fk_col,
                            references_table=ref_table,
                            orphaned_row_count=orphaned_count,
                            sample_orphaned_values=samples
                        ))
                        
        # 3. Duplicate row detection (only on extracted tables)
        for table_proposal in schema.tables:
            if table_proposal.name != table_proposal.source_table:
                # Read SQLite table into df
                df = pd.read_sql_query(f"SELECT * FROM {table_proposal.name};", conn)
                pk_col = next((col.name for col in table_proposal.columns if col.is_primary_key), None)
                if not pk_col:
                    continue
                    
                non_pk_cols = [col.name for col in table_proposal.columns if not col.is_primary_key]
                if not non_pk_cols:
                    continue
                    
                # Group by all non-PK columns, get PK values
                groups = df.groupby(non_pk_cols)[pk_col].apply(list)
                duplicate_groups = groups[groups.str.len() > 1]
                
                if len(duplicate_groups) > 0:
                    dup_group_count = len(duplicate_groups)
                    
                    sample_keys = []
                    for g in duplicate_groups.head(5):
                        sample_keys.extend(g)
                    sample_keys = sample_keys[:5]
                    
                    duplicates.append(DuplicateResult(
                        table_name=table_proposal.name,
                        duplicate_group_count=dup_group_count,
                        sample_duplicate_keys=sample_keys
                    ))
                    
    finally:
        conn.close()
        
    return AuditReport(
        row_counts=row_counts,
        orphaned_fks=orphaned_fks,
        duplicates=duplicates,
        passed=passed
    )
