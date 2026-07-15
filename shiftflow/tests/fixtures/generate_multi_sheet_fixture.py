import os
import pandas as pd
from pathlib import Path

def main():
    dir_path = Path(__file__).parent
    excel_path = dir_path / "multi_sheet_fixture.xlsx"
    
    # Create two sheets of data
    df_sheet1 = pd.DataFrame({
        "id": [1, 2],
        "val": ["A", "B"]
    })
    df_sheet2 = pd.DataFrame({
        "code": ["X", "Y", "Z"],
        "num": [10, 20, 30]
    })
    
    print(f"Writing Excel fixture to {excel_path}...")
    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        df_sheet1.to_excel(writer, sheet_name="SheetOne", index=False)
        df_sheet2.to_excel(writer, sheet_name="SheetTwo", index=False)
    print("Done!")

if __name__ == "__main__":
    main()
