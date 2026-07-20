"""EBR variant of the established ongoing-projects consistency test."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from tests.dashboard_functionality import test_ongoing_projects_hku as base

test_slug = "ongoing_projects_ebr"
base.__file__ = __file__
base.TENANT_NAME = "EBR"
base.test_name = "Ongoing Projects Count Verification - EBR"
base.test_description = "Verifies that the EBR dashboard ongoing-projects count is consistent with the Kanban board."
base.test_slug = test_slug
base.ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
base.SCREENSHOT_DIR = base.ARTIFACT_DIR / "screenshots"
base.RESULTS_PATH = base.ARTIFACT_DIR / f"{test_slug}.json"

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--record-video", action="store_true")
    parser.add_argument("--keep-video", action="store_true")
    args = parser.parse_args()
    base.run_ongoing_projects_test(**vars(args))
