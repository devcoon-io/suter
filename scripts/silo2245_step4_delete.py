"""SILO-2245 step 4: delete the approved delivery with the new super-admin
button and read the equipment back from the API.

State going in (all measured, not assumed):
  log 6a97afc37b4964b4507b6423, state deliveries, approval approved,
  NO top-level storage key (the dialog never offers one for a delivery)
  heater 6a76599185462a8a490a4d0f  storage was 6177f698206677654158f94f
                                   -> null after approval
  silo   6a76573edccd008a3d2d80a7  (the silo actually on the log)

deleteLog's restore for an approved delivery is
    Heater.updateMany({_id: {$in: heaterIds}}, {storage: materialList.storage})
so with materialList.storage undefined the question is simply: what does the
heater's storage read as afterwards?
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils import silo_qa as Q

SHOTS = Path("/tmp/silo2245")
PROJECT_ID = "6a859eb273c72c643ad4f754"
LOG_ID = "6a97afc37b4964b4507b6423"
URL = f"{Q.BASE}/projects/kanbanBoard/{PROJECT_ID}?navItem=materialList"
HEATER = "6a76599185462a8a490a4d0f"
SILO_ON_LOG = "6a76573edccd008a3d2d80a7"
SEEDED_STORAGE = "6177f698206677654158f94f"


def shot(page, name):
    p = SHOTS / f"{name}.jpeg"
    page.screenshot(path=str(p), type="jpeg", quality=60)
    print("SHOT", p)


def sid(v):
    return v.get("_id") if isinstance(v, dict) else v


def devices(page, tag):
    h = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
    s = Q.api(page, f"/api/silo?id={SILO_ON_LOG}")["json"] or {}
    out = {"heater": {"storage": sid(h.get("storage")), "project": sid(h.get("project")),
                      "state": h.get("state"), "serial": h.get("serialNr")},
           "silo": {"storage": sid(s.get("storage")), "project": sid(s.get("project")),
                    "state": s.get("state"), "serial": s.get("serialNr")}}
    print(f"[{tag}] heater {out['heater']['serial']} storage={out['heater']['storage']} project={out['heater']['project']}")
    print(f"[{tag}] silo   {out['silo']['serial']} storage={out['silo']['storage']} project={out['silo']['project']}")
    return out


def main():
    trail = {}
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            proj_before = Q.api(page, f"/api/project?id={PROJECT_ID}")["json"] or {}
            mlist = proj_before.get("materialList") or {}
            print("project.materialList heaters before:", len(mlist.get("heaters") or []),
                  "silos:", len(mlist.get("silos") or []))
            trail["project_materialList_before"] = {
                "heaters": len(mlist.get("heaters") or []), "silos": len(mlist.get("silos") or [])}

            trail["t2_before_delete"] = devices(page, "t2 before delete")

            page.goto(URL, wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            shot(page, "30_before_delete")

            # The new control: mat-mini-fab color=warn, aria-label="delete delivery or return"
            btn = page.locator('button[aria-label="delete delivery or return"]')
            print("delete buttons found:", btn.count())
            trail["delete_button_count"] = btn.count()
            if not btn.count():
                print("BUTTON NOT FOUND, dumping row html")
                print(page.locator("app-project-material-list").inner_text()[:800])
                return

            print("delete button enabled:", btn.first.is_enabled())
            btn.first.click(force=True)
            page.wait_for_timeout(2500)
            shot(page, "31_confirm_dialog")

            body = page.locator("mat-dialog-container").inner_text() if page.locator("mat-dialog-container").count() else ""
            print("DIALOG TEXT:", repr(body[:400]))
            trail["dialog_text"] = body[:400]

            ok = page.locator('mat-dialog-container button:has-text("Yes"), mat-dialog-container button:has-text("Ok"), mat-dialog-container button:has-text("Confirm"), mat-dialog-container button:has-text("Delete")')
            print("dialog confirm buttons:", ok.count())
            if ok.count():
                ok.first.click(force=True)
            else:
                page.locator("mat-dialog-container button").last.click(force=True)
            page.wait_for_timeout(6000)
            shot(page, "32_after_delete")

            r = Q.api(page, f"/api/materialListLogs?id={PROJECT_ID}")
            remaining = r["json"] if isinstance(r["json"], list) else []
            gone = LOG_ID not in {x["_id"] for x in remaining}
            print("log deleted:", gone, "remaining logs:", len(remaining))
            trail["log_deleted"] = gone

            trail["t3_after_delete"] = devices(page, "t3 AFTER DELETE")

            proj_after = Q.api(page, f"/api/project?id={PROJECT_ID}")["json"] or {}
            ml2 = proj_after.get("materialList") or {}
            print("project.materialList heaters after:", len(ml2.get("heaters") or []),
                  "silos:", len(ml2.get("silos") or []))
            trail["project_materialList_after"] = {
                "heaters": len(ml2.get("heaters") or []), "silos": len(ml2.get("silos") or [])}

            sts = Q.api(page, "/api/storages")["json"] or []
            names = {s["_id"]: s.get("name") for s in sts}
            hs = trail["t3_after_delete"]["heater"]["storage"]
            print("\nVERDICT DATA")
            print("  seeded storage was:", SEEDED_STORAGE, names.get(SEEDED_STORAGE))
            print("  heater storage after delete:", hs, names.get(str(hs)) if hs else "(null - NOT RESTORED)")

            Path("/tmp/silo2245_trail4.json").write_text(json.dumps(trail, default=str, indent=2))
        finally:
            ctx.close()
            browser.close()


main()
