"""SILO-2245 exercise: does deleting a DELIVERY restore the equipment's source storage?

Ticket comment 48287 (Roman): "deleting a delivery never restores the equipment's
source storage (devices end in no storage and no project)".
Comment 48302 (Andrii): "I have fixed first issue."

Deployed mechanism (origin/staging-new, commit e842bff46,
api/app/models/materialList.js statics.deleteLog):

    if (wasApproved) {
      ...
      restores.push(Heater.updateMany({_id: {$in: heaterIds}}, {storage: materialList.storage}))
      restores.push(Silo.updateMany(...,                       {storage: materialList.storage}))
    }

so the restore target is the material list's TOP-LEVEL storage field. The dialog
only renders that control for returns:

    <div ... *ngIf="isReturnsState">
        <mat-select formControlName="storage" required>

and onSaveClick() strips empty keys, so a delivery is saved with no storage at all.
Recon confirmed it on staging: 4 approved delivery logs, none has a `storage` key.

This script proves the behaviour rather than the reading:
  1. probe DELETE /api/materialList/<fake>/log to prove the route is deployed
  2. create a delivery through the real UI on a fresh record
  3. record the device's storage BEFORE approval
  4. Confirm + Approve  (approveEquipments sets device storage null)
  5. delete it with the new super-admin delete button
  6. read the device back from the API

Everything it creates is removed by step 5, which is the feature under test.
No Abacus submission, no invoicing.
"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils import silo_qa as Q

SHOTS = Path("/tmp/silo2245")
SHOTS.mkdir(exist_ok=True)
PROJECT_ID = "6a859eb273c72c643ad4f754"  # SET, active, 0 material list logs
URL = f"{Q.BASE}/projects/kanbanBoard/{PROJECT_ID}?navItem=materialList"

log = []


def shot(page, name):
    p = SHOTS / f"{name}.jpeg"
    page.screenshot(path=str(p), type="jpeg", quality=60)
    print("SHOT", p)


def dev_state(page, kind, dev_id):
    """Read one device straight from the API."""
    r = Q.api(page, f"/api/{kind}?id={dev_id}")
    j = r["json"] or {}
    if isinstance(j, list):
        j = j[0] if j else {}
    return {"status": r["status"], "storage": j.get("storage"), "project": j.get("project"),
            "serial": j.get("serialNumber"), "name": j.get("description") or j.get("name")}


def logs_for_project(page):
    r = Q.api(page, f"/api/materialListLogs?id={PROJECT_ID}")
    return r["json"] if isinstance(r["json"], list) else []


def main():
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            # ---------- 1. deploy probe on the API route ----------
            probe = Q.api(page, "/api/materialList/000000000000000000000000/log", method="DELETE")
            print("ROUTE PROBE:", probe["status"], json.dumps(probe["json"] or probe["text"])[:200])

            before_logs = logs_for_project(page)
            print("project logs before:", len(before_logs))

            page.goto(URL, wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            shot(page, "01_materiallist_tab")

            # ---------- 2. create a delivery through the UI ----------
            page.locator('mat-icon:has-text("local_shipping")').first.click(force=True)
            page.wait_for_timeout(3000)
            shot(page, "02_delivery_dialog")

            emp = page.locator('mat-select[formcontrolname="employee"]').first
            emp.click()
            page.wait_for_timeout(1200)
            page.locator("mat-option").first.click(force=True)
            page.wait_for_timeout(800)

            # delivery date must be < tomorrow 00:00 for the Approve button to render
            today = datetime.now().strftime("%d.%m.%Y")
            di = page.locator('input[formcontrolname="date"][matinput]').first
            di.click()
            di.fill(today)
            page.wait_for_timeout(600)

            page.locator('mat-icon:has-text("add_circle")').first.click(force=True)
            page.wait_for_timeout(2000)
            shot(page, "03_after_add_circle")

            ac = page.locator('input[matinput][role="combobox"][aria-autocomplete="list"]').first
            ac.click()
            page.wait_for_timeout(1500)
            opts = page.locator("mat-option")
            print("autocomplete options:", opts.count())
            if opts.count():
                print("first option text:", opts.first.inner_text()[:80])
            opts.first.click(force=True)
            page.wait_for_timeout(1200)
            shot(page, "04_device_picked")

            qty = page.locator('input[matinput][type="number"]').first
            if qty.count():
                qty.click()
                qty.fill("1")
                page.wait_for_timeout(500)

            page.locator('button:has-text("save")').first.click(force=True)
            page.wait_for_timeout(4000)
            shot(page, "05_after_save")

            logs = logs_for_project(page)
            print("project logs after create:", len(logs))
            new = [l for l in logs if l["_id"] not in {b["_id"] for b in before_logs}]
            if not new:
                print("NO NEW LOG CREATED, aborting")
                shot(page, "06_no_log")
                return
            ml = new[0]
            print("NEW LOG:", ml["_id"], "state", ml.get("state"), "approval", ml.get("approval"),
                  "topLevelStorage", repr(ml.get("storage")),
                  "has_storage_key", "storage" in ml)

            devices = []
            for key, sub, kind in [("heaters", "heater", "heater"), ("silos", "silo", "silo"),
                                   ("dehumidifications", "dehumidification", "dehumidification"),
                                   ("coolers", "cooler", "cooler")]:
                for item in (ml.get(key) or []):
                    d = item.get(sub)
                    did = d.get("_id") if isinstance(d, dict) else d
                    if did:
                        devices.append((kind, did))
            print("devices on the log:", devices)

            snap_before = {}
            for kind, did in devices:
                snap_before[did] = dev_state(page, kind, did)
                print("BEFORE APPROVE", kind, did, snap_before[did])

            Path("/tmp/silo2245_state.json").write_text(json.dumps(
                {"log_id": ml["_id"], "log_keys": sorted(ml.keys()),
                 "top_level_storage": ml.get("storage"), "devices": devices,
                 "before_approve": snap_before}, default=str, indent=2))
        finally:
            ctx.close()
            browser.close()


main()
