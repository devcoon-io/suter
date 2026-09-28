"""Reset the SILO-2242 fixture so the regression test has a position to delete.

The test needs the Energy manual-change dialog to open with at least one row.
After a full-delete run the stored billing copy holds records: [], so the dialog
re-opens empty. This restores the copy to a single position via the API.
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


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        r = api(page, f"/api/billingByProject?id={PID}&date={DATE}")
        bt = (r["json"] or {}).get("billingTemplate") or {}
        copy = bt.get("billingCopy") or {}
        print("current energy records:", json.dumps(copy.get("energy"))[:200])
        print("billingCopy _id:", copy.get("_id"))

        # Deleting the whole copy makes the section revert to its template
        # positions, which is what the dialog reads when no copy exists.
        cid = copy.get("_id")
        if cid:
            for route, method in ((f"/api/billingCopy/{cid}", "DELETE"),):
                res = api(page, route, method)
                print(f"{method} {route} -> {res['status']}")

        after = api(page, f"/api/billingByProject?id={PID}&date={DATE}")
        bt2 = (after["json"] or {}).get("billingTemplate") or {}
        print("after:", json.dumps(bt2.get("billingCopy"))[:220])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
