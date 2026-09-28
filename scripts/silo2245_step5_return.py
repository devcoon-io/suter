"""SILO-2245 step 5: the RETURN half of the same button, plus proof of why the
delivery half cannot work.

Two questions:
  A. What keys does a saved delivery's heaters[] / silos[] entry actually carry?
     If there is no per-row `storage`, the source storage is not recorded
     anywhere on the record and deleteLog has nothing to restore from.
  B. Does deleting an approved RETURN behave? A return DOES persist a top-level
     `storage` (the dialog shows the select only for returns), so its
     restore has a real value to write.

Flow for B: seed devices into storage, deliver, approve (devices -> storage null),
return, approve (devices -> storage set), then delete the return and check the
devices go back to null + sold/inUse, which is what deleteLog's return branch
claims to do.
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
PROJECT_ID = "6a859eb273c72c643ad4f754"
URL = f"{Q.BASE}/projects/kanbanBoard/{PROJECT_ID}?navItem=materialList"
STORAGE = "6177f698206677654158f94f"
HEATER = "6a76599185462a8a490a4d0f"


def shot(page, n):
    p = SHOTS / f"{n}.jpeg"
    page.screenshot(path=str(p), type="jpeg", quality=60)
    print("SHOT", p)


def sid(v):
    return v.get("_id") if isinstance(v, dict) else v


def logs(page):
    r = Q.api(page, f"/api/materialListLogs?id={PROJECT_ID}")
    return r["json"] if isinstance(r["json"], list) else []


def main():
    out = {}
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            # ---------- A. sub-entry schema, read from a real live record ----------
            print("=== A: what a delivery's heaters[] entry carries ===")
            found = False
            for pid in ["6a95781d4a7b4d1f705fa5e2", "6a9581ae268a7f20871ca06c",
                        "6a8ed7e097f328ceb9073660"]:
                r = Q.api(page, f"/api/materialListLogs?id={pid}")
                for l in (r["json"] or []):
                    for key, sub in [("heaters", "heater"), ("silos", "silo")]:
                        for entry in (l.get(key) or []):
                            print(f"  {l.get('state'):10s} {key:8s} entry keys:",
                                  sorted(entry.keys()))
                            print("     per-row storage present:", "storage" in entry)
                            out.setdefault("entry_keys", {})[f"{l.get('state')}.{key}"] = sorted(entry.keys())
                            found = True
                            break
                    if found:
                        break
                if found:
                    break

            # ---------- B. the return path ----------
            print("\n=== B: delete an approved RETURN ===")
            # reseed
            h = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
            h["storage"] = STORAGE
            Q.api(page, "/api/heater", method="PUT", body=h)
            hb = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
            print("seeded heater storage:", sid(hb.get("storage")), "state", hb.get("state"))

            before = {l["_id"] for l in logs(page)}
            page.goto(URL, wait_until="domcontentloaded")
            page.wait_for_timeout(6000)

            from utils.overlay_helper import confirm_abacus_prompt

            def make_and_approve(icon, label):
                page.locator(f'mat-icon:has-text("{icon}")').first.click(force=True)
                page.wait_for_timeout(3500)
                page.locator('mat-select[formcontrolname="employee"]').first.click()
                page.wait_for_timeout(1200)
                page.locator("mat-option").first.click(force=True)
                page.wait_for_timeout(800)
                di = page.locator('input[formcontrolname="date"][matinput]').first
                di.click()
                di.fill(datetime.now().strftime("%d.%m.%Y"))
                page.wait_for_timeout(600)
                # returns require the top-level Storage select
                sel = page.locator('mat-select[formcontrolname="storage"]')
                print(f"  [{label}] top-level storage select present:", sel.count())
                if sel.count():
                    sel.first.click()
                    page.wait_for_timeout(1200)
                    page.locator("mat-option").first.click(force=True)
                    page.wait_for_timeout(800)
                shot(page, f"40_{label}_dialog")
                page.locator('button:has-text("save")').first.click(force=True)
                page.wait_for_timeout(5000)

                page.reload(wait_until="domcontentloaded")
                page.wait_for_timeout(6000)
                cb = page.locator('button:has-text("Confirm")')
                if cb.count():
                    cb.first.click(force=True)
                    page.wait_for_timeout(3000)
                    sv = page.locator('button:has-text("Save")')
                    if sv.count():
                        sv.first.click(force=True)
                        page.wait_for_timeout(4000)
                    confirm_abacus_prompt(page)
                    page.wait_for_timeout(2500)
                page.reload(wait_until="domcontentloaded")
                page.wait_for_timeout(6000)
                ab = page.locator('button:has-text("Approve")')
                if ab.count():
                    ab.first.click(force=True)
                    page.wait_for_timeout(4000)
                    confirm_abacus_prompt(page)
                    page.wait_for_timeout(4000)
                page.reload(wait_until="domcontentloaded")
                page.wait_for_timeout(5000)

            make_and_approve("local_shipping", "delivery")
            hd = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
            print("after delivery approved: heater storage =", sid(hd.get("storage")))
            out["after_delivery"] = sid(hd.get("storage"))

            make_and_approve("keyboard_return", "return")
            hr = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
            print("after return approved: heater storage =", sid(hr.get("storage")))
            out["after_return"] = sid(hr.get("storage"))

            cur = logs(page)
            rets = [l for l in cur if l.get("state") == "returns" and l["_id"] not in before]
            print("new return logs:", len(rets))
            if rets:
                rl = rets[0]
                print("return log", rl["_id"], "approval", rl.get("approval"),
                      "storage", rl.get("storage"))
                out["return_log_storage"] = rl.get("storage")

            btns = page.locator('button[aria-label="delete delivery or return"]')
            print("delete buttons on page:", btns.count())
            shot(page, "41_rows")
            Path("/tmp/silo2245_step5.json").write_text(json.dumps(out, default=str, indent=2))
            print(json.dumps(out, indent=2, default=str))
        finally:
            ctx.close()
            browser.close()


main()
