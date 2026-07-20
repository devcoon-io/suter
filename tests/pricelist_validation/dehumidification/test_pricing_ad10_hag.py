"""HAG variant of the AD10 price-tier validation."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[3]))
from tests.pricelist_validation.dehumidification import test_pricing_ad10_set as base
test_slug = "pricing_ad10_hag"
base.__file__ = __file__; base.TENANT = "HAG"; base.test_name = "Pricing Test - Adsorption dryer 1.0 (HAG)"
base.test_description = "Validates HAG AD10 rental price tiers on a project created by this test."
base.test_slug = test_slug; base.ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug; base.SCREENSHOT_DIR = base.ARTIFACT_DIR / "screenshots"; base.RESULTS_PATH = base.ARTIFACT_DIR / f"{test_slug}.json"
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--headless", action="store_true"); ap.add_argument("--record-video", action="store_true"); ap.add_argument("--keep-video", action="store_true"); base.run_pricing_test(**vars(ap.parse_args()))
