"""
Helpers to detect the "energy re-invoiced" bug: when a new energy invoice is created it
must cover only the NOT-yet-invoiced days. If a new invoice's period restarts from the
original start date, it re-bills energy that was already invoiced — the invoiced periods
then overlap.

The core check is `find_overlaps(periods)`: given the list of invoiced energy periods
(as (start, end) dd.mm.yyyy tuples) it returns every overlapping pair. A correctly
behaving project produces consecutive, non-overlapping periods, so `find_overlaps`
returns an empty list.
"""

import re

DATE_RE = r'(\d{2}\.\d{2}\.\d{4})'
PERIOD_RE = re.compile(DATE_RE + r'\s*-\s*' + DATE_RE)


def date_to_int(d):
    """dd.mm.yyyy -> yyyymmdd int for comparison."""
    dd, mm, yy = d.split(".")
    return int(yy) * 10000 + int(mm) * 100 + int(dd)


def parse_periods(text):
    """Extract distinct 'dd.mm.yyyy - dd.mm.yyyy' invoiced periods from page text,
    preserving order."""
    seen, out = set(), []
    for a, b in PERIOD_RE.findall(text or ""):
        if (a, b) not in seen:
            seen.add((a, b))
            out.append((a, b))
    return out


def find_overlaps(periods):
    """Return list of overlapping period pairs. Two closed date ranges [a1,b1] and
    [a2,b2] overlap when a1 <= b2 and a2 <= b1."""
    overlaps = []
    ints = [(date_to_int(a), date_to_int(b), (a, b)) for a, b in periods]
    for i in range(len(ints)):
        for j in range(i + 1, len(ints)):
            a1, b1, p1 = ints[i]
            a2, b2, p2 = ints[j]
            if a1 <= b2 and a2 <= b1:
                overlaps.append((p1, p2))
    return overlaps


# The exact data from the reported bug (project "HW 8967 Widen, Schulanlage") — used as a
# deterministic regression fixture so the detection is validated even where the live
# energy-billing view is unavailable.
REPORTED_PERIODS = [
    ("11.05.2026", "31.05.2026"),  # invoice 1  (35'570 kWh, AbacusIds 208091-093)
    ("01.06.2026", "15.06.2026"),  # invoice 2  (14'890 kWh, AbacusIds 209334-336)
    ("11.05.2026", "16.06.2026"),  # invoice 3  (50'910 kWh) -> restarts at 11.05 = re-invoice
]
