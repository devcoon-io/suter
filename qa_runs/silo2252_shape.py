"""SILO-2252: what shape does billingDashboardByQuery actually return?

Two things to settle before any verdict:

 1. My parser read `projects` and got an empty list while `count` said 40, so
    the array lives under a different key. Reading the wrong key would let me
    "recompute" 0.00 and report a false FAIL on arithmetic that is fine.

 2. The totals MOVED between two runs 30 minutes apart:
        run A (limit=25)  initial dueTotal=176374.137 dueCount=31 projectCount=40
        run B (limit=100) initial dueTotal=154604.335 dueCount=28 projectCount=37
    Either the page size is leaking into a supposedly filter-wide total, or the
    staging data changed underneath. This asks the same phase at several page
    sizes back to back, which separates the two: if the totals track limit, it
    is a real bug in summariseInvoiceDue; if they are stable now, run A vs B was
    a data change.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

OUT = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2252")
OUT.mkdir(parents=True, exist_ok=True)


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True)
        try:
            login(page, "super_user")
            switch_tenant(page, "SET")

            # ---- 1. response shape ------------------------------------------
            res = api(page, "/api/billingDashboardByQuery?page=0&limit=25"
                            "&order=&search=&phase=recurring")
            j = res.get("json")
            print("top-level type:", type(j).__name__)
            if isinstance(j, dict):
                print("top-level keys:", sorted(j.keys()))
                for k, v in j.items():
                    kind = type(v).__name__
                    n = len(v) if isinstance(v, (list, dict, str)) else ""
                    print(f"   {k:<22} {kind:<8} {n}")
                # find the array of projects whatever it is called
                for k, v in j.items():
                    if isinstance(v, list) and v and isinstance(v[0], dict):
                        print(f"\n   ARRAY '{k}' first element keys:")
                        print("     ", sorted(v[0].keys()))
                        due_keys = [x for x in v[0]
                                    if any(s in x.lower() for s in
                                           ("due", "interval", "prepared",
                                            "lastinvoice", "delta"))]
                        print("   SILO-2252 fields on it:", due_keys)
                        print("   sample:", json.dumps(
                            {x: v[0].get(x) for x in due_keys},
                            default=str)[:400])

            # ---- 2. do totals depend on page size? ---------------------------
            print("\n" + "=" * 76)
            print("same phase, different page sizes, back to back")
            print("=" * 76)
            for phase in ["initial", "recurring", "closing"]:
                print(f"\n  {phase}")
                for limit in [5, 25, 100]:
                    r = api(page, f"/api/billingDashboardByQuery?page=0"
                                  f"&limit={limit}&order=&search=&phase={phase}")
                    jj = r.get("json") or {}
                    t = jj.get("totals") or {}
                    arr = None
                    for k, v in jj.items():
                        if isinstance(v, list):
                            arr = (k, len(v))
                    print(f"     limit={limit:<4} count={jj.get('count')} "
                          f"array={arr} totals={json.dumps(t)}")
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
