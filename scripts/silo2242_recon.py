"""SILO-2242 recon: find a project with an invoicing/billing surface to inspect.

READ ONLY. Reads billing figures and billing copies. Completes no invoice, so
nothing is submitted to Abacus.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        pr = api(page, "/api/projects")
        projects = pr["json"] or []
        states = {}
        for x in projects:
            states.setdefault(x.get("state"), []).append(x)
        print("states:", {k: len(v) for k, v in states.items()})

        # billing copies are the manual-change records at the heart of 2242
        for state in ("active", "postProcessing", "prepared", "ordered"):
            for proj in states.get(state, [])[:6]:
                r = api(page, f"/api/billingCopy?projectId={proj['_id']}")
                r2 = api(page, f"/api/billingCopyByProject?id={proj['_id']}")
                if r["status"] == 200 and r["json"]:
                    print(f"\n billingCopy HIT {state} {proj.get('number')} {proj['_id']}")
                    print("   ", json.dumps(r["json"])[:400])
                if r2["status"] == 200 and r2["json"]:
                    print(f"\n billingCopyByProject HIT {state} {proj.get('number')}")
                    print("   ", json.dumps(r2["json"])[:400])

        print("\nprobe route shapes:")
        for route in ("/api/billingCopy", "/api/billings", "/api/billing"):
            r = api(page, route)
            print(f"   {route:28s} -> {r['status']}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
