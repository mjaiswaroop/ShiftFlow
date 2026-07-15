import re
from datetime import datetime
import pandas as pd
import numpy as np
from pandas.errors import OutOfBoundsDatetime

# Regex matching YYYY-MM-DD (with optional time component)
DATE_REGEX = re.compile(
    r'^\d{4}[-/.]\d{2}[-/.]\d{2}'
    r'(?:\s+\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:[Zz]|[+-]\d{2}:?\d{2})?)?$'
)

def _infer_type(series: pd.Series) -> str:
    non_nulls = series.dropna()
    if len(non_nulls) == 0:
        return "text"
        
    # Check if already boolean or all values are python/numpy booleans
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
        
    if all(isinstance(v, (bool, np.bool_)) for v in non_nulls):
        return "boolean"
        
    # Try boolean representations first (heuristic for 0/1, true/false, yes/no, etc.)
    # Note: A 0/1 column stored as float (e.g. 0.0/1.0 due to nulls elsewhere forcing float representation in pandas)
    # won't be caught by this string-based heuristic and will fall through to numeric.
    bool_values = {'true', 'false', 't', 'f', '1', '0', 'yes', 'no', 'y', 'n'}
    non_null_str_set = {str(v).strip().lower() for v in non_nulls}
    if non_null_str_set.issubset(bool_values) and len(non_null_str_set) > 0:
        return "boolean"
        
    # Check if already datetime
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
        
    # Try numeric
    try:
        coerced = pd.to_numeric(non_nulls, errors='raise')
        if np.all(np.mod(coerced, 1) == 0):
            return "integer"
        else:
            return "float"
    except (ValueError, TypeError):
        pass
        
    # Try date (only if all values match the ISO date regex layout or are datetimes to avoid parsing arbitrary strings/numbers)
    looks_like_date = all(
        (isinstance(v, str) and DATE_REGEX.match(v.strip())) or isinstance(v, (datetime, pd.Timestamp, np.datetime64))
        for v in non_nulls
    )
    if looks_like_date:
        try:
            pd.to_datetime(non_nulls, errors='raise', format='mixed')
            return "date"
        except (ValueError, TypeError, OutOfBoundsDatetime):
            pass
        
    return "text"

def profile_column(col_name: str, series: pd.Series) -> dict:
    row_count = len(series)
    non_nulls = series.dropna()
    null_count = int(series.isna().sum())
    null_pct = float(null_count / row_count) if row_count > 0 else 0.0
    
    distinct_count = int(non_nulls.nunique())
    distinct_ratio = float(distinct_count / row_count) if row_count > 0 else 0.0
    
    dtype = _infer_type(series)
    
    # sample_values (first 5 non-null values converted to python native types)
    raw_samples = non_nulls.head(5)
    sample_values = []
    for val in raw_samples:
        if hasattr(val, 'item'):
            val = val.item()
        if isinstance(val, pd.Timestamp):
            val = val.to_pydatetime()
        sample_values.append(val)
        
    # min, max, avg_length
    min_val = None
    max_val = None
    avg_length = None
    
    if dtype in ("integer", "float"):
        coerced = pd.to_numeric(non_nulls)
        if len(coerced) > 0:
            min_val = coerced.min()
            max_val = coerced.max()
            if hasattr(min_val, 'item'):
                min_val = min_val.item()
            if hasattr(max_val, 'item'):
                max_val = max_val.item()
    elif dtype == "date":
        coerced = pd.to_datetime(non_nulls, format='mixed')
        if len(coerced) > 0:
            min_val = coerced.min()
            max_val = coerced.max()
            if isinstance(min_val, pd.Timestamp):
                min_val = min_val.to_pydatetime()
            if isinstance(max_val, pd.Timestamp):
                max_val = max_val.to_pydatetime()
    elif dtype == "text":
        if len(non_nulls) > 0:
            avg_len = non_nulls.astype(str).str.len().mean()
            avg_length = float(avg_len) if not pd.isna(avg_len) else 0.0
            
    # looks_like_id regex
    looks_like_id = re.search(r'(^id$|_id$|^pk$)', col_name, re.IGNORECASE) is not None
    
    return {
        "dtype": dtype,
        "null_count": null_count,
        "null_pct": null_pct,
        "distinct_count": distinct_count,
        "distinct_ratio": distinct_ratio,
        "sample_values": sample_values,
        "min": min_val,
        "max": max_val,
        "avg_length": avg_length,
        "looks_like_id": looks_like_id
    }

def profile_dataframe(df: pd.DataFrame) -> dict[str, dict]:
    """Profile every column in the input dataframe.
    Returns a dict mapping column name to its profile stats."""
    return {col: profile_column(col, df[col]) for col in df.columns}

def profile_tables(tables: dict[str, pd.DataFrame]) -> dict[str, dict[str, dict]]:
    """Profile all tables in the input dict.
    Returns a dict mapping table_name -> column_name -> profile_stats."""
    return {table_name: profile_dataframe(df) for table_name, df in tables.items()}
