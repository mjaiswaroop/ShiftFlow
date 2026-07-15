# ShiftFlow — Phase 1 Build Spec (Schema Inference MVP)

This is the contract for Phase 1. Nothing outside what's described here should be built yet — later phases (validation, legacy-format readers, packaging) plug into the interfaces defined below without modifying them.

## 1. Goal
Given one messy CSV or Excel file, automatically:
1. Profile every column (type, nulls, uniqueness).
2. Detect likely primary keys.
3. Detect functional dependencies that indicate the data should be split into multiple normalized tables (e.g. `customer_name` always following `customer_id` means it belongs in its own `customers` table).
4. Propose a normalized schema (multiple related tables) with primary/foreign keys.
5. Let the user review the proposal (simple web UI).
6. Generate a real SQLite database from the accepted proposal, splitting and inserting the data correctly.

That's the whole Phase 1 scope. No multi-file joins across separate uploads yet, no legacy formats, no Postgres — those are later phases and must not be built now.

## 2. Non-Goals (explicitly out of scope for Phase 1)
- Reading `.mdb`, `.dbf`, or any legacy format (Phase 3)
- Writing to Postgres or any target besides SQLite (later phase)
- Data validation/audit reports (Phase 2)
- Fuzzy/typo-tolerant matching ("Acme Corp" vs "ACME Corp.") — exact-match dependency detection only for now
- Composite (multi-column) primary keys — single-column PKs only
- Any paid API calls of any kind. Everything must run with free/local libraries.

### Known Phase 1 Limitations
- Cross-table foreign key detection between already-separate input tables/sheets (via value containment + name similarity) is not implemented in Phase 1 — only single-table functional dependency splitting is. This is a candidate for a later phase.

## 3. Tech stack
- Python 3.11+
- `pandas` for dataframes, `openpyxl` for Excel reading
- `sqlite3` (standard library) for the writer
- `FastAPI` + plain HTML/Jinja2 templates for the UI (no React needed)
- `pytest` for tests
- No paid LLM/API calls anywhere in Phase 1 — all inference is heuristic/statistical

## 4. Repository structure
```text
shiftflow/
  readers/
    __init__.py
    base.py            # Reader ABC
    csv_excel.py       # CSV + Excel implementation
  core/
    __init__.py
    profiler.py        # column profiling
    inference.py       # PK detection + functional dependency detection
    schema.py          # SchemaProposal data model (dataclasses)
  writers/
    __init__.py
    base.py            # Writer ABC
    sqlite_writer.py   # SQLite implementation
  ui/
    app.py             # FastAPI app
    templates/
      upload.html
      review.html
  tests/
    fixtures/
      orders_denormalized.csv
    test_readers.py
    test_profiler.py
    test_inference.py
    test_writers.py
  cli.py
  PLAN.md              # this file
```

## 5. Core interfaces
```python
# readers/base.py
from abc import ABC, abstractmethod
import pandas as pd

class Reader(ABC):
    @abstractmethod
    def read(self, path: str) -> dict[str, pd.DataFrame]:
        """Return {table_name: dataframe}. A single CSV yields one entry;
        a multi-sheet Excel file yields one entry per sheet."""
```

```python
# core/schema.py
from dataclasses import dataclass, field

@dataclass
class ColumnProposal:
    name: str
    inferred_type: str # "integer" | "float" | "text" | "date" | "boolean"
    nullable: bool
    is_primary_key: bool = False
    is_foreign_key: bool = False
    references_table: str | None = None
    references_column: str | None = None
    confidence: float = 1.0 # 0-1, how sure the inference is

@dataclass
class TableProposal:
    name: str
    source_table: str # which original table this was derived from
    columns: list[ColumnProposal] = field(default_factory=list)
    notes: list[str] = field(default_factory=list) # human-readable reasoning

@dataclass
class SchemaProposal:
    tables: list[TableProposal] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
```

```python
# writers/base.py
from abc import ABC, abstractmethod
import pandas as pd
from core.schema import SchemaProposal

class Writer(ABC):
    @abstractmethod
    def write(self, schema: SchemaProposal, tables: dict[str, pd.DataFrame], output_path: str) -> None:
        """Materialize the accepted schema proposal into a real database file."""
```

## 6. Module specs

### core/profiler.py
For each column in each input dataframe, compute:
- `dtype`: inferred type (try numeric → date → boolean → text, in that order)
- `null_count`, `null_pct`
- `distinct_count`, `distinct_ratio` (`distinct_count / row_count`)
- `sample_values`: first 5 non-null values
- for numeric/date columns: `min`, `max`
- for text columns: `avg_length`
- `looks_like_id`: True if column name matches regex `r'(^id$|_id$|^pk$)'` (case-insensitive)

### core/inference.py
Primary key detection (per table):
- Candidate score = 1.0 if `distinct_ratio == 1.0` and `null_count == 0`, else 0
- Add +0.2 bonus if `looks_like_id` is True
- Pick the highest-scoring column as PK. If no column scores ≥ 0.8, mark the table as having no clear PK and add a warning.

Functional dependency detection (per table):
- Only run if `row_count >= 20`
- For every column D where `1 < distinct_count < row_count * 0.5`:
  - Group the dataframe by D
  - For every other column X, check whether X has exactly 1 distinct non-null value within every group
  - If true for all groups, record dependency D → X
- Collect all dependents of each determinant D. If D has one or more dependents, propose extracting a new table: name it by stripping a trailing `_id` from D and pluralizing (e.g. `customer_id` → `customers`), with D as its primary key and the dependent columns as its other columns. The original table keeps D as a foreign key and drops the dependent columns.
- Skip a determinant if it's already the detected primary key of its own table.

### writers/sqlite_writer.py
Given the accepted `SchemaProposal` and the original tables:
1. `CREATE TABLE` for each `TableProposal`, mapping `inferred_type` to a SQLite type affinity.
2. For tables created by functional-dependency splitting: deduplicate the extracted rows before inserting.
3. Insert all data, preserving every original row in the "fact" table with its foreign keys intact.
4. After writing, run a sanity check: `SELECT COUNT(*)` on the original source table must equal the row count of its corresponding fact table in the new schema — if not, raise an error.

### ui/app.py
Minimal FastAPI app, three routes:
- `GET /` — upload form
- `POST /upload` — read file via `readers/csv_excel.py`, run profiler + inference, render `review.html` showing the proposed tables/columns/relationships in a simple editable form (checkboxes to accept/reject each proposed split)
- `POST /generate` — take the accepted proposal, run `sqlite_writer.py`, return the `.sqlite` file as a download

## 7. Test fixture
Create `tests/fixtures/orders_denormalized.csv` with at least 30 rows and these columns:
`order_id, customer_id, customer_name, customer_email, product_id, product_name, price, quantity, order_date`

## 8. Definition of done for Phase 1
- `readers/csv_excel.py` correctly reads a CSV and a multi-sheet Excel file into `dict[str, DataFrame]`
- `core/profiler.py` produces correct stats on the test fixture
- `core/inference.py` correctly identifies `order_id` as the PK
- `core/inference.py` correctly detects `customer_id` → `customer_name`, `customer_email` and `product_id` → `product_name`, `price` as functional dependencies
- The resulting `SchemaProposal` contains three tables: `orders`, `customers`, `products`, with correct foreign keys
- `writers/sqlite_writer.py` produces a `.sqlite` file where row counts match the original data exactly and foreign keys resolve correctly
- `cli.py infer` runs the full pipeline end-to-end on the fixture without errors
- The FastAPI UI can upload the fixture, show the proposal, and download a working `.sqlite` file
- `pytest` passes for all modules

## 9. Instructions for building this with Antigravity
1. Build `readers/base.py`, `readers/csv_excel.py`, `core/schema.py`, and `tests/fixtures/orders_denormalized.csv` first. Write `tests/test_readers.py`. Run tests before continuing.
2. Build `core/profiler.py` + `tests/test_test_profiler.py`.
3. Build `core/inference.py` + `tests/test_inference.py`.
4. Build `writers/base.py`, `writers/sqlite_writer.py` + `tests/test_writers.py`.
5. Build `cli.py`.
6. Build `ui/app.py` + templates.
