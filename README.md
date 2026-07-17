# ✨ ShiftFlow

> **ShiftFlow** is a powerful, local-first database normalization tool that automatically transforms flat, messy spreadsheets (`.csv`, `.xlsx`, `.xls`) into structured, relational SQLite databases.

---

## 🚀 Key Features

* **Intelligent Profiling**: Analyzes data structures, type matching, uniqueness ratios, and empty states.
* **Relational Schema Inference**: Uses heuristic statistics and functional dependency grouping to detect candidate primary keys and propose normalized table splits.
* **Premium Immersive Web UI**: Designed with a space-dark theme featuring a mouse-reactive **3D rotating constellation canvas**, customized lagging ring cursors, and glowing key badges.
* **Robust Data Validation**: Audits database integrity after schema materialization, capturing duplicates, Row count matching, and orphaned foreign keys under disabled constraint layers.
* **Secure Bundled Output**: Downloads all proposed SQLite schemas packaged securely with dynamic `.zip` response packets alongside plain-text diagnostic audit reports.

---

## 🛠️ Tech Stack

* **Language**: Python 3.11+
* **Core Libraries**: `pandas`, `openpyxl` (data parsing), `sqlite3` (database materialization)
* **Backend API**: `FastAPI`, `uvicorn`
* **Template Engine**: `Jinja2` (HTML/CSS)
* **Visual Rendering**: Pure CSS animations and HTML5 `<canvas>` (3D mesh rendering)

---

## 📦 Setup and Installation

1. **Clone the repository** (or navigate to the workspace directory).
2. **Install python packages**:
   ```bash
   pip install -r requirements.txt
   ```

---

## 💻 CLI Usage

You can run the schema inference and validation pipeline headlessly via the command line:

```bash
python -m shiftflow.cli infer <input_file_path> --output <output_db_path> [--audit]
```

### Options
* `<input_file_path>`: Path to a CSV or Excel spreadsheet source.
* `--output <output_db_path>`: Destination path for the generated SQLite database.
* `--audit`: (Optional) Validates constraints and outputs an audit report `<output_db_path>.audit.txt`.

### Example
```bash
python -m shiftflow.cli infer shiftflow/tests/fixtures/orders_denormalized.csv --output target.sqlite --audit
```

---

## 🌐 Running the Web Server

Start the local FastAPI development server:

```bash
python -m uvicorn shiftflow.ui.app:app --reload --port 8080
```

Once running, navigate to:
👉 **[http://localhost:8080](http://localhost:8080)**

---

## 🧪 Testing

To run the complete test suite (readers, profilers, validation rules, CLI workflows, and background cleanup handlers):

```bash
python -m pytest
```

---

## 📄 Specifications and Architecture

For structural outlines and details, check out:
* 📑 **[PLAN.md](file:///c:/Users/jaisw/OneDrive/Desktop/db%20mig/PLAN.md)**: Original schema inference technical specifications.

---

## 📸 Screenshots

### Home / File Upload Page
![ShiftFlow Home Interface](media/landing_page.png)

### Schema Review Page
![ShiftFlow Schema Review Interface](media/review_page.png)
