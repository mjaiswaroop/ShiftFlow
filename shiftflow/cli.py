import sys
import argparse
from shiftflow.readers.csv_excel import CSVExcelReader
from shiftflow.core.profiler import profile_tables
from shiftflow.core.inference import propose_schema
from shiftflow.writers.sqlite_writer import SQLiteWriter

def print_schema_proposal(schema, input_path, output_path):
    print("=" * 80)
    print("SHIFTFLOW SCHEMA INFERENCE")
    print("=" * 80)
    print(f"Input File:  {input_path}")
    print(f"Output DB:   {output_path}")
    print()
    print("-" * 80)
    print("PROPOSED SCHEMA")
    print("-" * 80)
    
    TYPE_MAP = {
        "integer": "INTEGER",
        "float": "REAL",
        "text": "TEXT",
        "date": "TEXT",
        "boolean": "INTEGER"
    }
    
    for table in schema.tables:
        print(f"[Table] {table.name} (source: {table.source_table})")
        for col in table.columns:
            sql_type = TYPE_MAP.get(col.inferred_type, "TEXT")
            indicator = "*" if col.is_primary_key else "-"
            
            constraint = "PRIMARY KEY" if col.is_primary_key else ""
            if col.is_foreign_key:
                constraint = f"FOREIGN KEY -> {col.references_table}.{col.references_column}"
            elif not col.is_primary_key and not col.nullable:
                constraint = "NOT NULL"
                
            print(f"  {indicator} {col.name:<20} [{sql_type:<7}]    {constraint}")
            
        if table.notes:
            print(f"  Reasoning: {', '.join(table.notes)}")
        print()
        
    print("-" * 80)
    print("WARNINGS")
    print("-" * 80)
    if schema.warnings:
        for warning in schema.warnings:
            print(f"* {warning}")
    else:
        print("None")
    print()

def main():
    parser = argparse.ArgumentParser(description="ShiftFlow CLI normalization pipeline.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    infer_parser = subparsers.add_parser("infer", help="Infer a normalized schema and load into SQLite.")
    infer_parser.add_argument("path", help="Path to input CSV or Excel file.")
    infer_parser.add_argument("--output", required=True, help="Path to output SQLite database file.")
    infer_parser.add_argument("--audit", action="store_true", help="Run audit validation checks after writing the database.")
    
    args = parser.parse_args()
    
    if args.command == "infer":
        try:
            # 1. Read
            reader = CSVExcelReader()
            tables = reader.read(args.path)
            
            # 2. Profile
            profiles = profile_tables(tables)
            
            # 3. Inference
            schema = propose_schema(tables, profiles)
            
            # 4. Print Schema Proposal
            print_schema_proposal(schema, args.path, args.output)
            
            # 5. Write to SQLite
            print("-" * 80)
            print("STATUS")
            print("-" * 80)
            print("Writing SQLite database...")
            
            writer = SQLiteWriter()
            writer.write(schema, tables, args.output)
            
            print(f"Successfully materialized normalized schema at: {args.output}")
            print("=" * 80)
            
            if args.audit:
                print("Running audit validation checks...")
                from shiftflow.validation.checks import run_all_checks
                from shiftflow.validation.report import format_audit_report
                
                report = run_all_checks(schema, tables, args.output)
                report_text = format_audit_report(report)
                
                # Print to terminal
                print()
                print(report_text)
                print("=" * 80)
                
                # Write to <output>.audit.txt
                audit_path = args.output + ".audit.txt"
                with open(audit_path, "w", encoding="utf-8") as f:
                    f.write(report_text)
                print(f"Audit report written to: {audit_path}")
                print("=" * 80)
            
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)

if __name__ == "__main__":
    main()
