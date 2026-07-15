# ShiftFlow - Schema Inference MVP (Phase 1)

ShiftFlow is a local-first schema inference tool that analyzes messy CSV or Excel files, automatically detects primary keys and functional dependencies, proposes a normalized relational schema, and materializes the normalized schema and data into a structured SQLite database.

See [PLAN.md](file:///c:/Users/jaisw/OneDrive/Desktop/db%20mig/PLAN.md) for the detailed technical specification.

## Prerequisites

- Python 3.11+
- pip

## Installation

Install the required python dependencies:

```bash
pip install -r requirements.txt
```

## Running the CLI

Run the pipeline headlessly to infer a normalized schema from a file and write to a SQLite database:

```bash
python -m shiftflow.cli infer <path_to_input_file> --output <path_to_output_sqlite>
```

Example:
```bash
python -m shiftflow.cli infer shiftflow/tests/fixtures/orders_denormalized.csv --output out.sqlite
```

## Running the Web UI

To start the FastAPI web interface:

```bash
python -m uvicorn shiftflow.ui.app:app --reload --port 8080
```

Open your browser and navigate to:
[http://127.0.0.1:8080](http://127.0.0.1:8080)

## Running Tests

Run the full pytest suite to verify all components (readers, profilers, inference, writers, and CLI/UI endpoints):

```bash
python -m pytest
```
