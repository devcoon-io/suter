"""SILO-2250 replication and verification on staging, in a real browser.

TICKET (Simon, SUP-520, High): on the Invoice screen, deleting the
"Schlauchbrücken" position deletes the LOWEST line item instead.

ROOT CAUSE, from the fix commit ba1e6ff4d (client-ts
project-invoice-equipment.component.ts):

    // BEFORE
    equipments.splice(equipments.indexOf(invoiceEquipment), 1)

`indexOf` compares by REFERENCE. The dialog hands back a fresh object, so
indexOf returns -1, and splice(-1, 1) removes the LAST element. That is exactly
"it deletes the lowest line item".

    // AFTER
    const index = invoiceEquipment
      ? equipments.findIndex(e => e._id === invoiceEquipment._id) : -1;
    if (_invoiceEquipment.remove) { if (index === -1) return;
                                    equipments.splice(index, 1); }

Deployed: bundle main.c646493bfb30b8b9.js contains the findIndex form and ZERO
occurrences of billingTemplate.equipments.indexOf.

THIS SCRIPT does the browser half: build a project carrying SEVERAL rental
equipment positions, open the Invoice screen, delete a NON-LAST position, and
prove the deleted row is the one that was chosen and that the last row survives.

Step 1 (this run): recon only. Find an existing project that already has several
billingTemplate equipments, so the fixture can be reused instead of built from
scratch. Prints candidates. Read-only.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2250"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        try:
            login(page)
            switch_tenant(page, "SET")

            projects = api(page, "/api/projects?limit=200")["json"] or []
            if isinstance(projects, dict):
                projects = projects.get("data") or projects.get("projects") or []
            print(f"SET projects: {len(projects)}")

            states = {}
            for pr in projects:
                states[pr.get("state")] = states.get(pr.get("state"), 0) + 1
            print("states:", states)

            # billing template lives per project; look for ones with equipments
            cands = []
            for pr in projects[:80]:
                pid = pr.get("_id")
                r = api(page, f"/api/billingByProject?id={pid}")
                if r["status"] != 200 or not r["json"]:
                    continue
                data = r["json"]
                items = data if isinstance(data, list) else [data]
                for it in items:
                    bt = (it or {}).get("billingTemplate") or {}
                    eqs = bt.get("equipments") or []
                    if len(eqs) >= 3:
                        cands.append((pid, pr.get("name"), pr.get("state"),
                                      len(eqs),
                                      [e.get("description", "")[:26] for e in eqs[:6]]))
                        break
                if len(cands) >= 6:
                    break

            print(f"\n=== projects with >=3 billingTemplate equipments: {len(cands)}")
            for pid, name, state, n, descs in cands:
                print(f"   {pid}  {str(name)[:30]:30s} state={state:14s} eqs={n}")
                for d in descs:
                    print(f"        - {d}")
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
