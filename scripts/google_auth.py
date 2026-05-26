"""One-time Google Sheets OAuth setup.

Run this once after dropping config/google_credentials.json into place.
A browser window opens; sign in with the Google account that owns the
target spreadsheet. config/google_token.json is then written and reused
on every subsequent run of update_sheet.py.

Usage:
    python3 scripts/google_auth.py
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.google_auth import get_sheets_service


def main():
    print("Authenticating with the Google Sheets API…")
    print("A browser window will open — sign in with the account that owns")
    print("the target spreadsheet, then approve the requested permissions.\n")

    service = get_sheets_service()
    # Cheap probe: list nothing, just confirm the discovery doc loaded.
    _ = service.spreadsheets()
    print("Sheets API authenticated.")
    print("\nToken saved to: config/google_token.json")
    print("You can now run: python3 scripts/update_sheet.py")


if __name__ == "__main__":
    main()
