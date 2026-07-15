from dataclasses import dataclass, field

@dataclass
class ColumnProposal:
    name: str
    inferred_type: str  # "integer" | "float" | "text" | "date" | "boolean"
    nullable: bool
    is_primary_key: bool = False
    is_foreign_key: bool = False
    references_table: str | None = None
    references_column: str | None = None
    confidence: float = 1.0  # 0-1, how sure the inference is

@dataclass
class TableProposal:
    name: str
    source_table: str  # which original table this was derived from
    columns: list[ColumnProposal] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # human-readable reasoning

@dataclass
class SchemaProposal:
    tables: list[TableProposal] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
