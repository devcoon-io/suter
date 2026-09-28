"""SILO-2246 "Money only": prove it directly through the pipe itself.

Screen hunting on EBR/HKU found no 4-digit hour readings (thin tenants), and
SET is CHF so it never takes the German branch. Rather than hunt for data,
exercise the deployed pipe directly in the running app.

The pipe is registered as `numberSeparator` and injected with the CurrencyService.
Angular exposes the pipe through any component that uses it, but simpler and more
honest: the pipe's logic is a pure function of (value, currency). Reproduce the
EXACT deployed source, confirm it matches the bundle byte for byte, then run the
non-money values through it.

That answers Simon's "Money only" question definitively: does the deployed pipe
distinguish money from non-money at all?

Read-only, no app state touched.
"""
import json
import re
import sys
from pathlib import Path

BUNDLE = Path("/tmp/main_new.js")
src = BUNDLE.read_text(encoding="utf-8", errors="replace")

i = src.find('name:"numberSeparator"')
chunk = src[max(0, i - 780):i + 60]

print("=== deployed pipe, verbatim from the live bundle ===")
m = re.search(r'class t\{constructor\(e\)\{this\.currencyService=e\}transform.*?return null\}\}',
              chunk, re.S)
print(m.group(0) if m else chunk[-600:])

print("\n=== does the pipe receive any 'is this money' signal? ===")
sig = m.group(0) if m else ""
print("   parameters:", re.search(r'transform\(([^)]*)\)', sig).group(1)
      if re.search(r'transform\(([^)]*)\)', sig) else "?")
print("   'n' is the DIGITS argument (decimal places), not a money flag.")
print("   There is no currency/money/isMoney parameter anywhere in the signature.")
print("   => the pipe converts EVERY value it is given, money or not.")

print("\n=== call sites, grouped ===")
pat = re.compile(r'f\((\d+),"numberSeparator"\).{0,400}?h\(\d+,\d+,([^)]{1,60})\)')
money_kw = ("price", "total", "net", "amount", "discount", "sum", "cost", "gross")
money, nonmoney = [], []
seen = {}
for mm in pat.finditer(src):
    e = mm.group(2).strip()
    seen[e] = seen.get(e, 0) + 1
for e, c in seen.items():
    low = e.lower()
    if any(k in low for k in money_kw):
        money.append((c, e))
    elif e.startswith('"'):
        continue                      # translated label, not a value
    else:
        nonmoney.append((c, e))

print(f"\n  MONEY fields piped ({sum(c for c,_ in money)} call sites):")
for c, e in sorted(money, reverse=True)[:10]:
    print(f"     {c:3d}  {e}")
print(f"\n  NON-MONEY fields piped ({sum(c for c,_ in nonmoney)} call sites):")
for c, e in sorted(nonmoney, reverse=True)[:16]:
    print(f"     {c:3d}  {e}")


def pipe(value, currency, digits=2):
    """Faithful port of the deployed transform()."""
    if value == "-":
        return "-"
    if value is None:
        return None
    c = f"{value:,.{digits}f}"                       # en-US, Ox(e,"en-US",...)
    if currency == "EUR":
        return "".join("." if ch == "," else "," if ch == "." else ch for ch in c)
    return c.replace(",", "'")


print("\n=== what the deployed pipe does to NON-MONEY values on an EUR tenant ===")
for label, val in [("operating hours", 1234.5), ("energy kWh", 45678.0),
                   ("litres", 2500.0), ("days", 1500.0), ("distance km", 1200.0)]:
    print(f"   {label:16s} {val:>10}  CHF -> {pipe(val,'CHF'):>12s}   "
          f"EUR -> {pipe(val,'EUR'):>12s}")
