from abc import ABC, abstractmethod
import pandas as pd
from shiftflow.core.schema import SchemaProposal

class Writer(ABC):
    @abstractmethod
    def write(self, schema: SchemaProposal, tables: dict[str, pd.DataFrame], output_path: str) -> None:
        """Materialize the accepted schema proposal into a real database file."""
