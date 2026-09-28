"""SILO-2250: inspect a candidate billingTemplate so the delete can be targeted.

Three SET projects carry 3 billingTemplate equipments. Descriptions came back
empty in the recon, so dump the real shape: what identifies each position, what
order they sit in, and which one is LAST (the one the old bug wrongly deleted).

The verification needs a NON-LAST position to delete, so that "correct row gone"
and "last row gone" are distinguishable outcomes. With 3 positions, deleting
position 1 of 3 is the clean test:
    fixed  -> position 1 disappears, position 3 survives
    broken -> position 1 stays, position 3 disappears

Read-only.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

CANDIDATES = ["6a7ac06624db42ee1ec3df39",
              "6a82fe5c1f81ff9e9f0cbfd5",
              "6a858efc8c7b235cf59a9da7"]


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        try:
            login(page)
            switch_tenant(page, "SET")
            for pid in CANDIDATES:
                r = api(page, f"/api/billingByProject?id={pid}")
                data = r["json"]
                items = data if isinstance(data, list) else [data]
                print(f"\n########## project {pid} ##########")
                for it in items:
                    bt = (it or {}).get("billingTemplate") or {}
                    eqs = bt.get("equipments") or []
                    if not eqs:
                        continue
                    print(f"  billingTemplate._id: {bt.get('_id')}")
                    print(f"  date: {it.get('date')}  equipments: {len(eqs)}")
                    for i, e in enumerate(eqs):
                        grp = e.get("group") or {}
                        gname = grp.get("name") if isinstance(grp, dict) else grp
                        if isinstance(gname, dict):
                            gname = gname.get("en") or gname.get("de")
                        print(f"    [{i}] _id={e.get('_id')} "
                              f"static={e.get('static')} typeGroup={e.get('typeGroup')}")
                        print(f"         group={str(gname)[:40]} "
                              f"qty={e.get('qty')} days={e.get('days')} "
                              f"price={e.get('price')}")
                        if i == 0:
                            print("         KEYS:", list(e.keys()))
                    break
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
