"""SILO-2242 FINAL: manual FULL DELETE through the UI, saved and verified.

Supposed to be (SUP-512 + Roman comment 48268): a manual invoice change takes
effect, including a manual full delete that removes every position.

Full UI flow on the deployed build (learned the hard way, each step matters):
  1. Project must be in state postProcessing AND the user must own it or hold
     the manualInvoicingChange permission, else the control does not exist.
  2. The control is the 'pan_tool' icon (tooltip billing.manualInvoiceChange).
     'switch_access_shortcut_add' is initTemplate() and opens an unrelated
     "Are you sure?" confirm.
  3. Clicking a row's 'delete' raises its OWN Cancel/Ok confirm stacked on top
     of the change dialog. It MUST be answered with Ok. Leaving it open makes
     the next click land on its backdrop, restores the row, and looks exactly
     like "Approve does nothing on a full delete".
  4. Approve then advances the same dialog to a reason step (close/Back/Save).
     Save is what persists. Stopping at Approve saves nothing.

Verification: re-read the stored billing copy from the API and assert the
section's records array is stored EMPTY, which is the shape the pre-fix build
discarded (`records?.length` is 0 -> falsy -> "no change").

Never completes an invoice, so nothing is submitted to Abacus.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)

PID = "6a779cfa1d83bfb565d5c0b9"
DATE = "2026-09-01"

STATE_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open:false};
  return {open:true,
    inputs: d.querySelectorAll('input').length,
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
             .filter(Boolean)};
}"""


def copy_of(page, section):
    r = api(page, f"/api/billingByProject?id={PID}&date={DATE}")
    bt = (r["json"] or {}).get("billingTemplate") or {}
    return (bt.get("billingCopy") or {}).get(section) or {}


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        before = copy_of(page, "energy")
        print("=== energy billing copy BEFORE ===")
        print("   records:", before.get("records"))
        print("   applied:", before.get("applied"),
              "total:", before.get("total"), "totalDiff:", before.get("totalDiff"))

        page.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(6000)
        page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
        page.wait_for_timeout(6000)
        page.locator("*:text-is('Energy')").first.click(force=True)
        page.wait_for_timeout(5000)
        page.locator("button:has(mat-icon:text-is('pan_tool'))").first.click(force=True)
        page.wait_for_timeout(5000)
        print("\ndialog inputs at open:", page.evaluate(STATE_JS)["inputs"])
        page.screenshot(path=str(OUT / "fd_1_open.jpeg"), quality=70, type="jpeg")

        # 1. delete the row
        page.locator(
            "mat-dialog-container button:has(mat-icon:text-is('delete'))"
        ).first.click(force=True)
        page.wait_for_timeout(2500)

        # 2. answer the row-delete confirm
        st = page.evaluate(STATE_JS)
        if "Ok" in st["buttons"]:
            page.locator("mat-dialog-container button:has-text('Ok')").last.click(
                force=True)
            page.wait_for_timeout(2500)
        st = page.evaluate(STATE_JS)
        print("after confirmed delete -> inputs:", st["inputs"],
              "buttons:", st["buttons"])
        page.screenshot(path=str(OUT / "fd_2_emptied.jpeg"), quality=70, type="jpeg")

        if st["inputs"] != 0:
            print("ABORT: rows were not removed")
            ctx.close(); browser.close(); return

        # 3. Approve -> reason step
        page.locator("mat-dialog-container button:has-text('Approve')").first.click(
            force=True)
        page.wait_for_timeout(4000)
        st = page.evaluate(STATE_JS)
        print("after Approve -> buttons:", st["buttons"])
        page.screenshot(path=str(OUT / "fd_3_reason.jpeg"), quality=70, type="jpeg")

        reason = page.locator(
            "mat-dialog-container textarea, "
            "mat-dialog-container input[formcontrolname='reason']").first
        if reason.count():
            reason.fill("QA SILO-2242 verification: manual full delete")
            page.wait_for_timeout(800)

        # 4. Save persists it
        save = page.locator("mat-dialog-container button:has-text('Save')").first
        if not save.count():
            print("ABORT: no Save button on the reason step")
            ctx.close(); browser.close(); return
        save.click(force=True)
        page.wait_for_timeout(8000)
        page.screenshot(path=str(OUT / "fd_4_saved.jpeg"), quality=70, type="jpeg")

        after = copy_of(page, "energy")
        print("\n=== energy billing copy AFTER ===")
        print("   records:", after.get("records"))
        print("   applied:", after.get("applied"),
              "total:", after.get("total"), "totalDiff:", after.get("totalDiff"))

        recs = after.get("records")
        empty_array = isinstance(recs, list) and len(recs) == 0
        print("\n=== VERDICT ===")
        print(f"   stored as EMPTY ARRAY: {empty_array}")
        print(f"   OLD code `records?.length` -> "
              f"{len(recs) if isinstance(recs, list) else 'n/a'} (falsy = change DROPPED)")
        print(f"   NEW code `Array.isArray(records)` -> "
              f"{isinstance(recs, list)} (change KEPT)")
        if empty_array:
            print("   => manual FULL DELETE is stored correctly on the fixed build.")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
