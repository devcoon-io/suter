"""EBR variant of the established full project-lifecycle workflow."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from tests.project_lifecycle import test_project_lifecycle_hag as base

test_slug = "project_lifecycle_ebr"
base.__file__ = __file__
base.TENANT = "EBR"
base.test_name = "Project Lifecycle Workflow (EBR)"
base.test_description = (
    "Logs in, selects EBR, and moves the last Offered project through Ordered, Ready, Active, and Invoicing."
)
base.test_slug = test_slug
base.ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
base.SCREENSHOT_DIR = base.ARTIFACT_DIR / "screenshots"
base.RESULTS_PATH = base.ARTIFACT_DIR / f"{test_slug}.json"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run EBR project lifecycle test")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--record-video", action="store_true")
    parser.add_argument("--keep-video", action="store_true")
    args = parser.parse_args()
    base.run_login_flow(**vars(args))
