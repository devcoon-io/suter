"""Google OAuth + Sheets API helper.

Run scripts/google_auth.py once to authorize the app and produce
config/google_token.json. After that, get_sheets_service() returns an
authenticated client without any user interaction.

Setup checklist:
  1. Create an OAuth 2.0 Client ID (type "Desktop app") in Google Cloud
     Console for a project that has the Sheets API enabled.
  2. Download the client JSON and save it to config/google_credentials.json.
  3. Run: python3 scripts/google_auth.py
"""

from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
]

CONFIG_DIR = Path(__file__).parent.parent / "config"
CREDENTIALS_PATH = CONFIG_DIR / "google_credentials.json"
TOKEN_PATH = CONFIG_DIR / "google_token.json"


def get_credentials():
    """Authenticate and return Google OAuth credentials.

    Reuses config/google_token.json when valid, refreshes it when expired,
    or runs the local-server install flow for the first authorization.
    """
    creds = None

    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDENTIALS_PATH.exists():
                raise FileNotFoundError(
                    f"Google OAuth client not found at {CREDENTIALS_PATH}.\n"
                    "Download the OAuth client JSON from Google Cloud Console "
                    "(APIs & Services → Credentials → OAuth 2.0 Client IDs → "
                    "Desktop app) and save it to that path."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_PATH), SCOPES
            )
            creds = flow.run_local_server(port=0)

        TOKEN_PATH.write_text(creds.to_json())

    return creds


def get_sheets_service():
    """Return an authenticated Google Sheets API service."""
    return build("sheets", "v4", credentials=get_credentials())
