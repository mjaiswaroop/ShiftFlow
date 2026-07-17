from datetime import datetime
from shiftflow.validation.checks import AuditReport

def format_audit_report(report: AuditReport) -> str:
    """Format an AuditReport into readable plain text."""
    lines = []
    lines.append("SHIFTFLOW AUDIT REPORT")
    lines.append("=======================")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines.append(f"Generated: {timestamp}")
    lines.append("")
    
    # 1. Row counts
    lines.append("ROW COUNTS")
    lines.append("----------")
    for r in report.row_counts:
        status = "[OK]" if r.matches else "[MISMATCH]"
        lines.append(f"{r.table_name:<20} expected: {r.expected:<4} actual: {r.actual:<4} {status}")
    lines.append("")
    
    # 2. Orphaned FKs
    lines.append("ORPHANED FOREIGN KEYS")
    lines.append("----------------------")
    if report.orphaned_fks:
        for o in report.orphaned_fks:
            samples_str = ", ".join(map(str, o.sample_orphaned_values))
            lines.append(
                f"* Table '{o.table_name}', column '{o.column_name}' references '{o.references_table}': "
                f"{o.orphaned_row_count} orphaned rows found. Samples: [{samples_str}]"
            )
    else:
        lines.append("No orphaned foreign keys found.")
    lines.append("")
    
    # 3. Duplicate rows
    lines.append("DUPLICATE ROWS")
    lines.append("---------------")
    if report.duplicates:
        for d in report.duplicates:
            keys_str = ", ".join(map(str, d.sample_duplicate_keys))
            lines.append(
                f"* Table '{d.table_name}': {d.duplicate_group_count} duplicate row groups found. "
                f"Sample duplicate PKs: [{keys_str}]"
            )
    else:
        lines.append("No duplicate rows found.")
    lines.append("")
    
    # 4. Overall status
    overall_status = "PASSED" if report.passed else "FAILED"
    lines.append(f"OVERALL: {overall_status}")
    
    return "\n".join(lines)
