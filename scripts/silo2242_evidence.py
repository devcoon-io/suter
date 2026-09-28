"""SILO-2242 evidence: a REAL pre-existing full-delete billing copy on staging.

Fixture SET 6a779cfa1d83bfb565d5c0b9 (QA2046B, postProcessing) carries:

    billingCopy.work = { applied: false, records: [], total: 0,
                         totalDiff: -15999.84 }

That is precisely the shape the bug mishandled: a manual FULL DELETE (records
is an empty array) worth -15'999.84, still marked unapplied.

Under the OLD code:
    if (priceWork && copy.work?.records?.length) -> `[].length` is 0, falsy,
    so the section was NEVER marked applied. The copy stayed pending forever
    and kept re-zeroing every later invoice. That is Roman's comment 48268,
    "Manual full delete doesn't work".

Under the DEPLOYED code:
    if (typeof priceWork === 'number' && Array.isArray(copy.work?.records))
    -> an empty array is still an array, so the section applies correctly.

This script reads the copy and the billing figures, and shows how each code path
classifies this exact record. It writes nothing.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

PID = "6a779cfa1d83bfb565d5c0b9"
DATE = "2026-09-01"


def classify(section, price):
    """Return (old_behaviour, new_behaviour) for one section."""
    recs = section.get("records") if isinstance(section, dict) else None
    old = bool(price) and bool(recs)            # price && records?.length
    new = isinstance(price, (int, float)) and isinstance(recs, list)
    return old, new


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        r = api(page, f"/api/billingByProject?id={PID}&date={DATE}")
        b = r["json"]
        bt = b.get("billingTemplate") or {}
        copy = bt.get("billingCopy") or {}

        print("=== BILLING COPY ON STAGING ===")
        print(json.dumps({k: v for k, v in copy.items()
                          if k in ("applied", "work", "energy", "equipments")},
                         indent=2)[:900])

        il = b.get("invoicingList") or {}
        print("\ninvoicingList.total :", il.get("total"))
        print("records             :", len(il.get("records") or []))

        work = copy.get("work") or {}
        print("\n=== THE RECORD AT THE HEART OF SILO-2242 ===")
        print("  work.records   :", work.get("records"),
              f"(type={type(work.get('records')).__name__},"
              f" len={len(work.get('records') or [])})")
        print("  work.total     :", work.get("total"))
        print("  work.totalDiff :", work.get("totalDiff"))
        print("  work.applied   :", work.get("applied"))

        price_work = il.get("total") or 0
        old, new = classify(work, price_work)
        print(f"\n  billing price for work = {price_work}")
        print(f"  OLD  `priceWork && records?.length`            -> applies? {old}")
        print(f"  NEW  `typeof number && Array.isArray(records)` -> applies? {new}")
        if not old and new:
            print("\n  => The old code would leave this copy PENDING FOREVER,")
            print("     re-zeroing every later invoice by -15'999.84.")
            print("     The deployed code applies it correctly.")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
