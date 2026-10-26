"""Switches for staging features that are turned off on purpose.

Flip a flag here (or set the env var) to re-enable the tests that depend on it.
"""

import os

# OwnCloud is switched off on staging (Roman, 2026-10-26). While it is off:
# - the two OwnCloud upload tests report SKIP (run_suite.py counts them as skipped),
# - the project functionality tests do not check the OwnCloud tab folder tree,
# - time sheet signing no longer opens the "Documents" dialog (its signed PDF is
#   uploaded to OwnCloud first), so the invoicing tests that sign a time sheet
#   continue without that dialog.
# Re-enable: set OWNCLOUD_ENABLED = True here, or run with OWNCLOUD_ENABLED=1.
OWNCLOUD_ENABLED = os.getenv("OWNCLOUD_ENABLED", "0") == "1"
OWNCLOUD_DISABLED_REASON = "OwnCloud disabled on staging (Roman, 2026-10-26)"
