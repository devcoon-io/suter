"""Update the Suter results Google Sheet from local test artifacts.

Walks docs/artifacts/<test_slug>/<test_slug>.json, extracts each test's
metadata, then writes the following columns of the matching row:

  GOOGLE_SHEET_STATUS_COLUMN  ← "Pass" / "Fail"
  GOOGLE_SHEET_ENV_COLUMN     ← "Staging" / "Production" (from environment URL)
  GOOGLE_SHEET_DATE_COLUMN    ← started_at timestamp
  GOOGLE_SHEET_JIRA_COLUMN    ← jira_link (only written when non-empty)

The row to update is found by matching test_case_id against the values in
GOOGLE_SHEET_ID_COLUMN.

Usage:
    python3 scripts/update_sheet.py
    python3 scripts/update_sheet.py --dry-run
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from utils.google_auth import get_sheets_service

SPREADSHEET_ID = os.getenv("GOOGLE_SHEET_ID")
SHEET_NAME = os.getenv("GOOGLE_SHEET_TAB", "Sheet1")
ID_COLUMN = os.getenv("GOOGLE_SHEET_ID_COLUMN", "A")
STATUS_COLUMN = os.getenv("GOOGLE_SHEET_STATUS_COLUMN", "C")
ENV_COLUMN = os.getenv("GOOGLE_SHEET_ENV_COLUMN", "")
DATE_COLUMN = os.getenv("GOOGLE_SHEET_DATE_COLUMN", "")
JIRA_COLUMN = os.getenv("GOOGLE_SHEET_JIRA_COLUMN", "")

if not SPREADSHEET_ID:
    raise RuntimeError(
        "Missing GOOGLE_SHEET_ID in .env. "
        "Set it to the Sheet ID from the spreadsheet URL "
        "(https://docs.google.com/spreadsheets/d/<THIS_PART>/edit)."
    )


def _quoted_sheet(name: str) -> str:
    """Single-quote a sheet name for use in an A1 range. Required when the
    name contains spaces, &, or other punctuation. Embedded single quotes
    are escaped by doubling per the Sheets API spec."""
    return "'" + name.replace("'", "''") + "'"


def _environment_label(value: str) -> str:
    """Translate the environment URL stored in artifacts into the human label
    used in the sheet. st.* hosts → Staging, bt.* hosts → Production."""
    if not value:
        return ""
    m = re.search(r"https?://([a-z0-9-]+)\.", value, re.I)
    if m:
        prefix = m.group(1).lower()
        if prefix == "st":
            return "Staging"
        if prefix == "bt":
            return "Production"
    return value


def collect_results():
    """Scan docs/artifacts/ for results JSONs; return a dict keyed by
    test_case_id with the fields we can publish to the sheet."""
    artifacts_dir = Path(__file__).parent.parent / "docs" / "artifacts"
    results = {}

    if not artifacts_dir.exists():
        print("No docs/artifacts/ directory found.")
        return results

    for json_file in artifacts_dir.rglob("*.json"):
        # Skip generated index / suite summary files.
        if json_file.name in {"artifacts-index.json", "suite_summary.json"}:
            continue
        # Only top-level per-test result files: docs/artifacts/<slug>/<slug>.json
        if json_file.parent.parent != artifacts_dir:
            continue

        try:
            data = json.loads(json_file.read_text())
        except (json.JSONDecodeError, OSError):
            continue

        test_case_id = data.get("test_case_id")
        overall_status = data.get("overall_status")
        if not test_case_id or not overall_status:
            continue

        results[test_case_id] = {
            "status":      "Pass" if overall_status == "pass" else "Fail",
            "environment": _environment_label(data.get("environment", "")),
            "date":        data.get("started_at", ""),
            "jira":        data.get("jira_link", ""),
        }

    return results


def update_sheet(results, dry_run=False):
    if not results:
        print("No test results to update.")
        return

    service = get_sheets_service()

    sheet_ref = _quoted_sheet(SHEET_NAME)
    range_name = f"{sheet_ref}!{ID_COLUMN}:{ID_COLUMN}"
    response = service.spreadsheets().values().get(
        spreadsheetId=SPREADSHEET_ID,
        range=range_name,
    ).execute()
    rows = response.get("values", [])

    # Columns we know about, in display order. Empty column letter = skip.
    column_plan = [
        (STATUS_COLUMN, "status",      True),   # always write
        (ENV_COLUMN,    "environment", True),   # always write
        (DATE_COLUMN,   "date",        True),   # always write
        (JIRA_COLUMN,   "jira",        False),  # only when value is non-empty
    ]

    updates = []
    matched = 0
    for row_idx, row in enumerate(rows):
        if not row:
            continue
        cell_value = row[0].strip()
        if cell_value not in results:
            continue
        matched += 1
        record = results[cell_value]
        sheet_row = row_idx + 1  # rows in Sheets are 1-indexed

        for col_letter, key, always in column_plan:
            if not col_letter:
                continue
            value = record.get(key, "")
            if not always and not value:
                continue
            cell = f"{sheet_ref}!{col_letter}{sheet_row}"
            updates.append({"range": cell, "values": [[value]]})

        cells_for_id = ", ".join(
            f"{col}{sheet_row}={record.get(key, '')!r}"
            for col, key, always in column_plan
            if col and (always or record.get(key))
        )
        print(f"  {cell_value} → {cells_for_id}")

    if not updates:
        print("No matching test case IDs found in the sheet.")
        return

    if dry_run:
        print(f"\nDry run — {len(updates)} cells across {matched} row(s) would be updated.")
        return

    body = {"valueInputOption": "USER_ENTERED", "data": updates}
    service.spreadsheets().values().batchUpdate(
        spreadsheetId=SPREADSHEET_ID,
        body=body,
    ).execute()
    print(f"\nUpdated {len(updates)} cells across {matched} row(s) in the sheet.")


def main():
    parser = argparse.ArgumentParser(description="Update Google Sheet with Suter test results")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview changes without writing to the sheet")
    args = parser.parse_args()

    print("Collecting test results from docs/artifacts/…\n")
    results = collect_results()

    if results:
        print(f"Found {len(results)} test results:\n")
        for tid, status in sorted(results.items()):
            print(f"  {tid}: {status}")
        print()
    else:
        print("(no per-test result JSONs found)\n")

    update_sheet(results, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
