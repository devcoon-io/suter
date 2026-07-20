import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[3]))
from tests.create_project.tenant_project_creation_runner import run_project_creation_test

test_slug = "create_offer_warmair_ebr"

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--record-video", action="store_true")
    parser.add_argument("--keep-video", action="store_true")
    args = parser.parse_args()
    run_project_creation_test(tenant="EBR", application="warmair", test_file=__file__, **vars(args))
