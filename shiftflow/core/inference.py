import re
import pandas as pd
import numpy as np
from shiftflow.core.schema import ColumnProposal, TableProposal, SchemaProposal

def pluralize_table_name(column_name: str) -> str:
    """Pluralize column name to table name by stripping trailing _id/_pk and suffixing."""
    name = column_name.lower()
    if name.endswith("_id"):
        name = name[:-3]
    elif name.endswith("_pk"):
        name = name[:-3]
        
    if name.endswith("y") and not name.endswith(("ay", "ey", "iy", "oy", "uy")):
        return name[:-1] + "ies"
    elif name.endswith(("s", "sh", "ch", "x", "z")):
        return name + "es"
    else:
        return name + "s"

def propose_schema(tables: dict[str, pd.DataFrame], profiles: dict[str, dict[str, dict]]) -> SchemaProposal:
    """Propose a normalized schema based on tables and their column profiles.
    
    This function detects primary keys and extracts tables based on functional dependencies.
    """
    proposed_tables = []
    schema_warnings = []
    
    for table_name, df in tables.items():
        table_profiles = profiles.get(table_name, {})
        row_count = len(df)
        
        # 1. Primary Key Detection
        pk_scores = {}
        for col in df.columns:
            col_prof = table_profiles.get(col, {})
            distinct_ratio = col_prof.get("distinct_ratio", 0.0)
            null_count = col_prof.get("null_count", 0)
            looks_like_id = col_prof.get("looks_like_id", False)
            
            score = 1.0 if (distinct_ratio == 1.0 and null_count == 0) else 0.0
            if looks_like_id:
                score += 0.2
                
            pk_scores[col] = score
            
        detected_pk = None
        if pk_scores:
            best_col = max(pk_scores, key=pk_scores.get)
            best_score = pk_scores[best_col]
            if best_score >= 0.8:
                detected_pk = best_col
            else:
                detected_pk = best_col  # fallback to highest scoring
                schema_warnings.append(
                    f"Table '{table_name}' has no clear primary key (best candidate '{best_col}' scored {best_score:.2f})."
                )
                
        # 2. Functional Dependency Detection
        dependencies = {}  # determinant -> list of dependents
        captured_dependents = set()
        
        if row_count >= 20:
            # Determinant candidates: 1 < distinct_count < row_count * 0.5
            candidate_cols = []
            for col in df.columns:
                col_prof = table_profiles.get(col, {})
                distinct_count = col_prof.get("distinct_count", 0)
                if 1 < distinct_count < row_count * 0.5:
                    candidate_cols.append(col)
                    
            # Sort candidates: looks_like_id=True first, then original column order.
            # Note: for mutual/bijective determinant pairs (two columns that fully determine each other), 
            # which one becomes the canonical determinant depends on column order — known limitation, not fixing now.
            sorted_candidates = sorted(
                candidate_cols,
                key=lambda col: (not table_profiles.get(col, {}).get("looks_like_id", False), df.columns.get_loc(col))
            )
            
            for D in sorted_candidates:
                if D == detected_pk:
                    continue
                if D in captured_dependents:
                    continue
                    
                # Find dependents X
                dependents_for_D = []
                for X in df.columns:
                    if X == D or X == detected_pk:
                        continue
                        
                    # Group by D and check if X has exactly 1 distinct non-null value in every group
                    grouped = df.groupby(D)[X].nunique(dropna=True)
                    if len(grouped) > 0 and np.all(grouped == 1):
                        dependents_for_D.append(X)
                        
                if dependents_for_D:
                    dependencies[D] = dependents_for_D
                    captured_dependents.update(dependents_for_D)
                    
        # 3. Build Proposed Tables
        extracted_table_proposals = []
        for D, dependents in dependencies.items():
            new_table_name = pluralize_table_name(D)
            new_cols = []
            
            # Primary Key of the extracted table
            col_prof = table_profiles.get(D, {})
            new_cols.append(ColumnProposal(
                name=D,
                inferred_type=col_prof.get("dtype", "text"),
                nullable=False,  # Primary key is not nullable
                is_primary_key=True,
                confidence=col_prof.get("confidence", 1.0)
            ))
            
            # Dependents
            for X in dependents:
                x_prof = table_profiles.get(X, {})
                new_cols.append(ColumnProposal(
                    name=X,
                    inferred_type=x_prof.get("dtype", "text"),
                    nullable=x_prof.get("null_count", 0) > 0,
                    is_primary_key=False,
                    confidence=x_prof.get("confidence", 1.0)
                ))
                
            extracted_table_proposals.append(TableProposal(
                name=new_table_name,
                source_table=table_name,
                columns=new_cols,
                notes=[f"Extracted from functional dependency: {D} -> {', '.join(dependents)}"]
            ))
            
        # Original Table Proposal (with modified columns)
        orig_cols = []
        for col in df.columns:
            if col in captured_dependents:
                continue
                
            col_prof = table_profiles.get(col, {})
            is_pk = (col == detected_pk)
            is_fk = (col in dependencies)
            
            ref_table = pluralize_table_name(col) if is_fk else None
            ref_column = col if is_fk else None
            
            orig_cols.append(ColumnProposal(
                name=col,
                inferred_type=col_prof.get("dtype", "text"),
                nullable=col_prof.get("null_count", 0) > 0 if not is_pk else False,
                is_primary_key=is_pk,
                is_foreign_key=is_fk,
                references_table=ref_table,
                references_column=ref_column,
                confidence=col_prof.get("confidence", 1.0)
            ))
            
        orig_table_proposal = TableProposal(
            name=table_name,
            source_table=table_name,
            columns=orig_cols,
            notes=[f"Original table containing facts and foreign keys."]
        )
        
        # Add dependencies first (extracted tables), then original table
        proposed_tables.extend(extracted_table_proposals)
        proposed_tables.append(orig_table_proposal)
        
    return SchemaProposal(tables=proposed_tables, warnings=schema_warnings)
