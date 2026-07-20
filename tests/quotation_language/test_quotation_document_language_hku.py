"""Quotation document-language matrix for HKU."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[2]))
from tests.quotation_language.quotation_document_language_runner import run_document_language_test
TENANT = "HKU"
test_slug = "quotation_document_language_hku"
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--headless", action="store_true"); ap.add_argument("--record-video", action="store_true"); ap.add_argument("--keep-video", action="store_true"); args = ap.parse_args(); run_document_language_test(TENANT, **vars(args))
