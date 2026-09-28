"""SILO-2246: does a PUT to /api/proposal actually persist objects[].equipments[].price?

Isolates the question that blocked the thousands-separator test: the PUT returns
200 but the regenerated PDF still shows the old figure. Writes, reads back,
reports, then restores unconditionally.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

BIG = 1234.5


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        pr = api(page, "/api/projects")
        for proj in (pr["json"] or []):
            d = api(page, f"/api/proposalsByProject?id={proj['_id']}")
            props = d["json"]
            if not isinstance(props, list) or not props:
                continue
            prop = props[0]
            pid_prop = prop["_id"]
            objs = prop.get("objects") or []
            if not objs or not (objs[0].get("equipments") or []):
                continue

            eq = objs[0]["equipments"][0]
            original = eq.get("price")
            print("proposal:", prop.get("number"), pid_prop)
            print("equipment keys:", sorted(eq.keys()))
            print("original price:", original)

            prop["objects"][0]["equipments"][0]["price"] = BIG
            up = api(page, "/api/proposal", "PUT", prop)
            print("PUT status:", up["status"])

            back = api(page, f"/api/proposal?id={pid_prop}")
            b = back["json"]
            b = b[0] if isinstance(b, list) else b
            now = b["objects"][0]["equipments"][0].get("price") if b else None
            print("re-read price after PUT:", now,
                  "-> PERSISTED" if now == BIG else "-> NOT PERSISTED")

            # restore
            prop["objects"][0]["equipments"][0]["price"] = original
            api(page, "/api/proposal", "PUT", prop)
            fin = api(page, f"/api/proposal?id={pid_prop}")
            f = fin["json"]
            f = f[0] if isinstance(f, list) else f
            print("restored to:", f["objects"][0]["equipments"][0].get("price") if f else "?")
            break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
