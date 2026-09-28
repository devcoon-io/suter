"""SILO-2229 verification: the three new OwnCloud project folders.

Supposed to be (SUP-498 + comments 48233 and 48291): a newly created project
gets «Abmeldung / Rückholung» (DeregistrationReturn), «Service / Reklamationen»
(ServiceComplaints) and «Bestellungen» (Orders) alongside the existing folders.

Andrii's comment 48276 carries two deploy dependencies that decide whether a
'missing folder' finding means anything at all:
  1. Existing projects do NOT get the folders. Only freshly created ones do.
     So this must be checked on a project created after the deploy.
  2. Permissions must be set on the SuperAdmin page after deploy, or the
     folders exist but are invisible. Roman confirmed these are set.

This run is read-only: it reads the OwnCloud tab of the newest project on a
tenant and reports which folders are present. It creates nothing.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2229"
OUT.mkdir(parents=True, exist_ok=True)

# English labels the UI renders for the three new folders, plus the pre-existing set.
NEW = ["Deregistration", "Service", "Orders"]
EXISTING = ["Acquisition", "Order", "Photo", "Delivery", "Plans", "Reports",
            "Invoices", "SEPA"]


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("SET", "HKU"):
            switch_tenant(page, tenant)
            pr = api(page, "/api/projects")
            projects = pr["json"] or []
            # newest first: the folders only exist on projects created post-deploy
            projects.sort(key=lambda x: x.get("createdAt") or "", reverse=True)
            print(f"\n=== {tenant}: {len(projects)} projects")

            for proj in projects[:3]:
                print(f"\n  project {proj.get('number')} "
                      f"{str(proj.get('name'))[:40]} created={proj.get('createdAt')}")
                page.goto(
                    f"{BASE}/projects/kanbanBoard/{proj['_id']}?navItem=ownCloud",
                    wait_until="domcontentloaded", timeout=40000)
                page.wait_for_timeout(9000)

                body = page.evaluate("() => document.body.innerText")
                rows = page.evaluate(
                    """() => [...document.querySelectorAll(
                         'table tr, mat-list-item, .folder, [class*=folder], li')]
                       .map(e => (e.innerText||'').trim().split('\\n')[0])
                       .filter(t => t && t.length < 60)"""
                )
                uniq = []
                for r in rows:
                    if r not in uniq:
                        uniq.append(r)
                print("   visible rows:", uniq[:24])
                for want in NEW:
                    print(f"     {want:16s} present={want.lower() in body.lower()}")

                fn = OUT / f"{tenant}_{proj.get('number') or proj['_id'][:6]}.jpeg"
                page.screenshot(path=str(fn), quality=60, type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
