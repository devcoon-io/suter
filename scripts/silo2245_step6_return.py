"""SILO-2245 step 6: the RETURN half of the new delete button.

Step 5 already left an approved DELIVERY on project 6a859eb273c72c643ad4f754
with the heater at storage null (correct, that is what approveEquipments does).

Now: create a RETURN, approve it (heater should go back into the chosen storage),
then delete the return with the new button and confirm deleteLog's return branch
reverses exactly that.

The return control is `mat-icon reply` (aria-label="add"), NOT keyboard_return,
which is what broke step 5.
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
HEATER = "6a76599185462a8a490a4d0f"


def shot(page, n):
    p = SHOTS / f"{n}.jpeg"
    page.screenshot(path=str(p), type="jpeg", quality=60)
    print("SHOT", p)


def sid(v):
    return v.get("_id") if isinstance(v, dict) else v


def heater(page, tag):
    h = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
    st, pr = sid(h.get("storage")), sid(h.get("project"))
    print(f"[{tag}] heater storage={st} project={pr} state={h.get('state')}")
    return {"storage": st, "project": pr, "state": h.get("state")}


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
            from utils.overlay_helper import confirm_abacus_prompt

            out["t0"] = heater(page, "t0 before return")
            before = {l["_id"] for l in logs(page)}
            print("existing logs:", len(before))

            page.goto(URL, wait_until="domcontentloaded")
            page.wait_for_timeout(6000)

            # ---- create the return: the `reply` icon ----
            page.locator('mat-icon:text-is("reply")').first.click(force=True)
            page.wait_for_timeout(4000)
            shot(page, "50_return_dialog")

            page.locator('mat-select[formcontrolname="employee"]').first.click()
            page.wait_for_timeout(1200)
            page.locator("mat-option").first.click(force=True)
            page.wait_for_timeout(800)

            di = page.locator('input[formcontrolname="date"][matinput]').first
            di.click()
            di.fill(datetime.now().strftime("%d.%m.%Y"))
            page.wait_for_timeout(600)

            sel = page.locator('mat-select[formcontrolname="storage"]')
            print("RETURN dialog top-level storage select present:", sel.count())
            out["return_has_storage_select"] = sel.count()
            chosen = None
            if sel.count():
                sel.first.click()
                page.wait_for_timeout(1500)
                o = page.locator("mat-option").first
                chosen = o.inner_text().strip()
                print("chose storage:", chosen)
                o.click(force=True)
                page.wait_for_timeout(800)
            out["chosen_storage_name"] = chosen
            shot(page, "51_return_filled")

            page.locator('button:has-text("save")').first.click(force=True)
            page.wait_for_timeout(5000)
            shot(page, "52_after_save")

            new = [l for l in logs(page) if l["_id"] not in before]
            rets = [l for l in new if l.get("state") == "returns"]
            print("new logs:", len(new), "returns:", len(rets))
            if not rets:
                print("ABORT: no return created")
                return
            rl = rets[0]
            print("RETURN LOG", rl["_id"], "storage", rl.get("storage"),
                  "heaters", len(rl.get("heaters") or []))
            out["return_log"] = {"id": rl["_id"], "storage": rl.get("storage")}

            # ---- confirm + approve ----
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            cb = page.locator('button:has-text("Confirm")')
            print("confirm buttons:", cb.count())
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
            print("approve buttons:", ab.count())
            if ab.count():
                ab.first.click(force=True)
                page.wait_for_timeout(4000)
                confirm_abacus_prompt(page)
                page.wait_for_timeout(4000)
            shot(page, "53_after_approve")

            cur = [l for l in logs(page) if l["_id"] == rl["_id"]]
            print("return approval:", cur[0].get("approval") if cur else "GONE")
            out["return_approval"] = cur[0].get("approval") if cur else None
            out["t1_after_return_approved"] = heater(page, "t1 after return approved")

            # ---- delete the RETURN with the new button ----
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            rows = page.locator("table tr")
            btns = page.locator('button[aria-label="delete delivery or return"]')
            print("delete buttons:", btns.count())
            shot(page, "54_rows_before_delete")

            # the return is the newest row; pick the LAST delete button
            if btns.count():
                btns.last.click(force=True)
                page.wait_for_timeout(2500)
                txt = page.locator("mat-dialog-container").inner_text()
                print("dialog:", repr(txt[:160]))
                page.locator('mat-dialog-container button:has-text("Ok")').first.click(force=True)
                page.wait_for_timeout(6000)
            shot(page, "55_after_delete_return")

            after = logs(page)
            still = [l for l in after if l["_id"] == rl["_id"]]
            print("return log still present:", bool(still), "logs now:", len(after))
            out["return_deleted"] = not still
            out["t2_after_delete_return"] = heater(page, "t2 AFTER DELETE RETURN")

            print("\nEXPECTED for a deleted approved return: heater storage -> null")
            print("OBSERVED:", out["t2_after_delete_return"])
            Path("/tmp/silo2245_step6.json").write_text(json.dumps(out, default=str, indent=2))
        finally:
            ctx.close()
            browser.close()


main()
