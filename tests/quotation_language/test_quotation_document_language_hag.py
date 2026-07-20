"""
Test case: Quotation Document Language Matrix (HAG)

Creates a Sales quotation in Deutsch, Français and English for the HAG tenant and
verifies that both generated documents (order confirmation + offer PDF) render in the
selected language — i.e. the quotation language changes the produced documents.
"""
import argparse
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from tests.quotation_language.quotation_document_language_runner import run_document_language_test

TENANT = "HAG"
test_slug = "quotation_document_language_hag"


def run(headless=True, record_video=False, keep_video=False):
    run_document_language_test(TENANT, headless=headless, record_video=record_video, keep_video=keep_video)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Quotation document language matrix (HAG)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
