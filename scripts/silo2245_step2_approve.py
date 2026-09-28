"""SILO-2245 step 2: create a delivery in the UI, approve it, delete it with the
new super-admin button, then read the devices back from the API.

Recon established:
  - DELETE /api/materialList/:id/log is live on staging (404 "Delivery or return
    not found." for a bogus id, which is deleteLog's own message).
  - deleteLog restores devices to materialList.storage.
  - The dialog only shows the top-level Storage select when isReturnsState, so a
    delivery is saved with no storage key at all. Confirmed on 4 live SET logs.

Devices seeded into storage 6177f698206677654158f94f (M1 - ZH 567 508 Capstar)
by step1b so the restore has something real to restore to.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils import silo_qa as Q

SHOTS = Path("/tmp/silo2245")
SHOTS.mkdir(exist_ok=True)
PROJECT_ID = "6a859eb273c72c643ad4f754"
URL = f"{Q.BASE}/projects/kanbanBoard/{PROJECT_ID}?navItem=materialList"
STORAGE = "6177f698206677654158f94f"
HEATER = "6a76599185462a8a490a4d0f"
SILO = "6a76574d85462a8a490a437a"


def shot(page, name):
    p = SHOTS / f"{name}.jpeg"
    page.screenshot(path=str(p), type="jpeg", quality=60)
    print("SHOT", p)


def sid(v):
    if isinstance(v, dict):
        return v.get("_id")
    return v


def devices(page, tag):
    h = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
    s = Q.api(page, f"/api/silo?id={SILO}")["json"] or {}
    out = {
        "heater": {"storage": sid(h.get("storage")), "project": sid(h.get("project")), "state": h.get("state")},
        "silo": {"storage": sid(s.get("storage")), "project": sid(s.get("project")), "state": s.get("state")},
    }
    print(f"[{tag}] heater storage={out['heater']['storage']} project={out['heater']['project']}")
    print(f"[{tag}] silo   storage={out['silo']['storage']} project={out['silo']['project']}")
    return out


def logs(page):
    r = Q.api(page, f"/api/materialListLogs?id={PROJECT_ID}")
    return r["json"] if isinstance(r["json"], list) else []


def main():
    trail = {}
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            trail["t0_seeded"] = devices(page, "t0 seeded")
            before = {l["_id"] for l in logs(page)}
            print("logs before:", len(before))

            page.goto(URL, wait_until="domcontentloaded")
            page.wait_for_timeout(6000)

            page.locator('mat-icon:has-text("local_shipping")').first.click(force=True)
            page.wait_for_timeout(3500)

            page.locator('mat-select[formcontrolname="employee"]').first.click()
            page.wait_for_timeout(1200)
            page.locator("mat-option").first.click(force=True)
            page.wait_for_timeout(800)

            today = datetime.now().strftime("%d.%m.%Y")
            di = page.locator('input[formcontrolname="date"][matinput]').first
            di.click()
            di.fill(today)
            page.wait_for_timeout(600)
            shot(page, "10_dialog_prefilled")

            # The dialog opens with the project's proposal equipment already listed
            # (QA-SILO-1 row, QA-WL-1 row). No add_circle needed; that button adds a
            # peripheral row and leaves an empty autocomplete, which is what broke
            # the first attempt.
            save = page.locator('button:has-text("save")').first
            print("save enabled:", save.is_enabled())
            save.click(force=True)
            page.wait_for_timeout(5000)
            shot(page, "11_after_save")

            after = logs(page)
            new = [l for l in after if l["_id"] not in before]
            print("logs after create:", len(after), "new:", len(new))
            if not new:
                print("ABORT: no delivery created")
                return
            ml = new[0]
            print("NEW LOG", ml["_id"], "state", ml.get("state"), "approval", ml.get("approval"),
                  "storage_key_present", "storage" in ml, "storage_value", repr(ml.get("storage")))
            trail["log"] = {"id": ml["_id"], "state": ml.get("state"),
                            "storage_key_present": "storage" in ml,
                            "storage_value": ml.get("storage"),
                            "heaters": len(ml.get("heaters") or []),
                            "silos": len(ml.get("silos") or [])}

            trail["t1_after_create"] = devices(page, "t1 after create")

            # ---- Confirm then Approve, straight through the UI ----
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            shot(page, "12_list_with_row")

            confirm = page.locator('button:has-text("Confirm")')
            print("confirm buttons:", confirm.count())
            if confirm.count():
                confirm.first.click(force=True)
                page.wait_for_timeout(4000)
            from utils.overlay_helper import confirm_abacus_prompt
            confirm_abacus_prompt(page)
            page.wait_for_timeout(2000)
            shot(page, "13_after_confirm")

            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            approve = page.locator('button:has-text("Approve")')
            print("approve buttons:", approve.count())
            if approve.count():
                approve.first.click(force=True)
                page.wait_for_timeout(5000)
            confirm_abacus_prompt(page)
            page.wait_for_timeout(3000)
            shot(page, "14_after_approve")

            cur = [l for l in logs(page) if l["_id"] == ml["_id"]]
            print("approval now:", cur[0].get("approval") if cur else "GONE")
            trail["approval_after"] = cur[0].get("approval") if cur else None
            trail["t2_after_approve"] = devices(page, "t2 after approve")

            Path("/tmp/silo2245_trail.json").write_text(json.dumps(trail, default=str, indent=2))
            print("TRAIL WRITTEN, log id:", ml["_id"])
        finally:
            ctx.close()
            browser.close()


main()
