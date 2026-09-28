"""SILO-2246: find offers with totals above 1000 so the thousands separator is
genuinely exercised, across EUR and CHF tenants.

Note: the endpoint is /api/proposalsByProject?id=<projectId>. Using projectId=
as the param silently returns nothing, which looks like 'no data' rather than
'wrong query'.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

TENANTS = ("HKU", "SUD", "E4R", "EBR", "SET", "SUR")


def money_fields(prop):
    out = {}
    for k, v in prop.items():
        if isinstance(v, (int, float)) and v and abs(v) >= 1000:
            out[k] = v
    return out


def main():
    results = {}
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in TENANTS:
            switch_tenant(page, tenant)
            comp = api(page, "/api/company")
            c = comp["json"]
            c = c[0] if isinstance(c, list) else c
            pr = api(page, "/api/projects")
            projects = pr["json"] or []
            print(f"\n=== {tenant} currency={c.get('currency')!r} n={len(projects)}")

            found = []
            for x in projects:
                d = api(page, f"/api/proposalsByProject?id={x['_id']}")
                body = d["json"]
                if not isinstance(body, list):
                    continue
                for prop in body:
                    big = money_fields(prop)
                    found.append({
                        "number": x.get("number"), "name": str(x.get("name"))[:34],
                        "state": x.get("state"), "pid": x["_id"],
                        "propId": prop.get("_id"), "big": big,
                    })
            found.sort(key=lambda r: -max(r["big"].values(), default=0))
            results[tenant] = found
            for r in found[:5]:
                top = sorted(r["big"].items(), key=lambda kv: -kv[1])[:4]
                print(f"   {r['number']!s:12s} {r['name']:34s} {r['state']:8s} "
                      f"{'>1000: ' + str(top) if top else 'all < 1000'}")
            if not found:
                print("    no proposals at all")

        ctx.close()
        browser.close()

    Path("/tmp/silo2246_targets.json").write_text(json.dumps(results, indent=1))
    print("\nwrote /tmp/silo2246_targets.json")


if __name__ == "__main__":
    main()
