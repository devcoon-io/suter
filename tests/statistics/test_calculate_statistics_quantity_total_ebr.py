"""EBR variant of the established statistics total-consistency test."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from tests.statistics import test_calculate_statistics_quantity_total_hku as base

test_slug = "calculate_statistics_quantity_total_ebr"
base.__file__ = __file__
base.TENANT_NAME = "EBR"
base.test_name = "Calculate Statistics Quantity and Total - EBR"
base.test_description = "Verifies that EBR category quantities and totals match the displayed statistics totals."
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
    base.run_statistics_test(**vars(args))
