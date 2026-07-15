import os
from pathlib import Path
import pandas as pd
from shiftflow.readers.base import Reader

class CSVExcelReader(Reader):
    def read(self, path: str) -> dict[str, pd.DataFrame]:
        """Return {table_name: dataframe}. A single CSV yields one entry;
        a multi-sheet Excel file yields one entry per sheet."""
        file_path = Path(path)
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {path}")
        
        suffix = file_path.suffix.lower()
        if suffix == '.csv':
            # A single CSV yields one entry using the file stem as table name
            df = pd.read_csv(file_path)
            return {file_path.stem: df}
        elif suffix in ('.xlsx', '.xls'):
            # A multi-sheet Excel file yields one entry per sheet.
            # Using openpyxl engine as specified in PLAN.md
            dict_df = pd.read_excel(file_path, sheet_name=None, engine='openpyxl')
            # Ensure the values are indeed DataFrames
            return {sheet_name: df for sheet_name, df in dict_df.items()}
        else:
            raise ValueError(f"Unsupported file format: {suffix}. Only CSV and Excel (.xlsx, .xls) are supported.")
