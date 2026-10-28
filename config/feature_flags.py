"""Switches for staging features that can be turned off on purpose.

Flip a flag here (or set the env var) to re-enable the tests that depend on it.
"""

import os

# OwnCloud is on on staging again (Roman, 2026-10-28; it was off 2026-10-26..27). While it is on:
# - the two OwnCloud upload tests run,
# - the project functionality tests check the OwnCloud tab folder tree,
# - time sheet signing opens the "Documents" dialog (utils.timesheet_sign_helper checks and closes it).
# Switch off for a run with OWNCLOUD_ENABLED=0 (then those tests skip or take the OwnCloud-off path,
# where signing without a Documents dialog is recorded as a KNOWN DEFECT).
OWNCLOUD_ENABLED = os.getenv("OWNCLOUD_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")
OWNCLOUD_DISABLED_REASON = "OwnCloud switched off for this run (OWNCLOUD_ENABLED=0)"
