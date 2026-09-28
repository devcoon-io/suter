"""SILO-2245 recon: find an active SET project usable for a delivery-delete test.

Read-only. Logs in as super_user, switches to SET, lists projects and their
material list logs so we can pick a target for the real exercise.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils import silo_qa as Q

OUT = Path("/tmp/silo2245_recon.json")


def main():
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            comp = Q.api(page, "/api/company")
            print("company status", comp["status"])
            c = comp["json"] or {}
            print("tenant:", c.get("name"), "currency:", repr(c.get("currency")), "id:", c.get("_id"))

            projs = Q.api(page, "/api/projects")
            print("projects status", projs["status"])
            plist = projs["json"] or []
            print("project count:", len(plist))

            by_state = {}
            for p in plist:
                by_state.setdefault(p.get("state"), 0)
                by_state[p.get("state")] += 1
            print("states:", by_state)

            actives = [p for p in plist if p.get("state") == "active"]
            print("active projects:", len(actives))

            rows = []
            for p in actives[-12:]:
                logs = Q.api(page, f"/api/materialListLogs?id={p['_id']}")
                lg = logs["json"] if logs["status"] == 200 else []
                if not isinstance(lg, list):
                    lg = []
                dels = [l for l in lg if l.get("state") == "deliveries"]
                rows.append({
                    "id": p["_id"],
                    "name": p.get("subName") or p.get("name"),
                    "number": p.get("projectNumber") or p.get("offerNumber"),
                    "logs": len(lg),
                    "deliveries": len(dels),
                    "delivery_detail": [
                        {
                            "id": d["_id"],
                            "approval": d.get("approval"),
                            "isInvoiced": d.get("isInvoiced"),
                            "storage": d.get("storage"),
                            "heaters": len(d.get("heaters") or []),
                            "silos": len(d.get("silos") or []),
                            "dehum": len(d.get("dehumidifications") or []),
                            "coolers": len(d.get("coolers") or []),
                            "date": d.get("date"),
                        }
                        for d in dels
                    ],
                })
            for r in rows:
                print(json.dumps(r, default=str))

            OUT.write_text(json.dumps({"actives": rows}, default=str, indent=2))
            print("wrote", OUT)
        finally:
            ctx.close()
            browser.close()


main()
