"""SILO-2246: read the captured HKU PDF and classify its number formatting."""
import re
import sys
from pathlib import Path

from pypdf import PdfReader

P = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest" / "pdf_HKU_icon33.pdf"

SWISS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")
COMMA_DEC = re.compile(r"\b\d+,\d{2}\b")
DOT_DEC = re.compile(r"\b\d+\.\d{2}\b")

r = PdfReader(str(P))
text = "\n".join(pg.extract_text() or "" for pg in r.pages)
print(f"file: {P.name}  pages: {len(r.pages)}  bytes: {P.stat().st_size}")
print(f"\nSwiss  1'000.00 style : {SWISS.findall(text)[:10]}")
print(f"German 1.000,00 style : {GERMAN.findall(text)[:10]}")
print(f"comma decimals  : {len(COMMA_DEC.findall(text)):3d}  {COMMA_DEC.findall(text)[:14]}")
print(f"dot decimals    : {len(DOT_DEC.findall(text)):3d}  {DOT_DEC.findall(text)[:14]}")

print("\n--- every line containing a decimal figure ---")
for ln in text.splitlines():
    if re.search(r"\d+[.,]\d{2}", ln):
        print("   ", ln.strip()[:112])
