"""Extract numeric tokens from a generated PDF and classify the separator style.

Used by the SILO-2246 verification to turn a PDF into evidence: which format
did each figure actually print in?
"""
import re
import sys
from pathlib import Path

from pypdf import PdfReader

SWISS = re.compile(r"^\d{1,3}(?:['’]\d{3})+\.\d{2}$")      # 1'000.00
GERMAN = re.compile(r"^\d{1,3}(?:\.\d{3})+,\d{2}$")        # 1.000,00
US = re.compile(r"^\d{1,3}(?:,\d{3})+\.\d{2}$")            # 1,000.00
DOT_DEC = re.compile(r"^\d+\.\d{2}$")                      # 100.00
COMMA_DEC = re.compile(r"^\d+,\d{2}$")                     # 100,00


def classify(path):
    reader = PdfReader(str(path))
    text = "\n".join((pg.extract_text() or "") for pg in reader.pages)
    tokens = re.findall(r"\d[\d.,'’]*\d", text)

    buckets = {"swiss_1'000.00": [], "german_1.000,00": [], "us_1,000.00": [],
               "dot_dec_100.00": [], "comma_dec_100,00": [], "other": []}
    for t in tokens:
        if SWISS.match(t):
            buckets["swiss_1'000.00"].append(t)
        elif GERMAN.match(t):
            buckets["german_1.000,00"].append(t)
        elif US.match(t):
            buckets["us_1,000.00"].append(t)
        elif DOT_DEC.match(t):
            buckets["dot_dec_100.00"].append(t)
        elif COMMA_DEC.match(t):
            buckets["comma_dec_100,00"].append(t)
        else:
            buckets["other"].append(t)
    return text, buckets


def main():
    for arg in sys.argv[1:]:
        path = Path(arg)
        print(f"\n{'='*70}\n{path.name}  ({path.stat().st_size} bytes)")
        text, buckets = classify(path)
        print(f"extracted chars: {len(text)}")
        for name, vals in buckets.items():
            if name == "other":
                continue
            print(f"  {name:20s} count={len(vals):4d}  {vals[:12]}")
        print(f"  {'other':20s} count={len(buckets['other']):4d}  "
              f"{buckets['other'][:12]}")

        # thousands-separated only: the discriminating evidence
        big_swiss = buckets["swiss_1'000.00"]
        big_german = buckets["german_1.000,00"]
        print(f"\n  VERDICT INPUT -> swiss-thousands={len(big_swiss)} "
              f"german-thousands={len(big_german)} "
              f"dot-decimals={len(buckets['dot_dec_100.00'])} "
              f"comma-decimals={len(buckets['comma_dec_100,00'])}")


if __name__ == "__main__":
    main()
