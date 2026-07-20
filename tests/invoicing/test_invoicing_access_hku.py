import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from tests.invoicing.tenant_invoicing_e2e_runner import run_tenant_invoicing_e2e_test

test_slug = "invoicing_e2e_hku"

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--record-video", action="store_true")
    parser.add_argument("--keep-video", action="store_true")
    args = parser.parse_args()
    run_tenant_invoicing_e2e_test(tenant="HKU", test_file=__file__, **vars(args))
