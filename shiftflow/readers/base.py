from abc import ABC, abstractmethod
import pandas as pd

class Reader(ABC):
    @abstractmethod
    def read(self, path: str) -> dict[str, pd.DataFrame]:
        """Return {table_name: dataframe}. A single CSV yields one entry;
        a multi-sheet Excel file yields one entry per sheet."""
