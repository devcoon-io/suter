"""SILO-2242: does Approve advance to the reason/Save step when the manual
change is a FULL DELETE (zero rows left)?

Observed asymmetry on staging, SET 6a779cfa1d83bfb565d5c0b9, Energy section:
  · one row left  -> Approve advances to close/Back/Save, Save persists.
  · zero rows     -> Approve leaves the dialog on close/delete/Approve.

If that is a hard block, a user CANNOT commit a manual full delete through the
Energy dialog, which is Roman's comment 48268 verbatim. Before reporting that,
this script checks the obvious innocent explanations:
  a) a validation error is being shown,
  b) the Approve button is disabled,
  c) the step simply needs longer to render.

Writes only a billing copy on staging; never completes an invoice.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
PID = "6a779cfa1d83bfb565d5c0b9"

STATE_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open:false};
  return {open:true,
    inputs: d.querySelectorAll('input').length,
    buttons: [...d.querySelectorAll('button')].map(b => ({
      txt: (b.innerText||'').trim().slice(0,14),
      icon: ((b.querySelector('mat-icon')||{}).textContent||'').trim(),
      disabled: b.disabled || b.getAttribute('aria-disabled') === 'true'})),
    errors: [...d.querySelectorAll('mat-error,.mat-error,.error')]
             .map(e => (e.innerText||'').trim()).filter(Boolean),
    invalid: d.querySelectorAll('.ng-invalid').length,
    text: (d.innerText||'').slice(0,400)};
}"""


def open_energy_dialog(page):
    page.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded",
              timeout=40000)
    page.wait_for_timeout(6000)
    page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
    page.wait_for_timeout(6000)
    page.locator("*:text-is('Energy')").first.click(force=True)
    page.wait_for_timeout(5000)
    page.locator("button:has(mat-icon:text-is('pan_tool'))").first.click(force=True)
    page.wait_for_timeout(5000)


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")
        open_energy_dialog(page)

        print("initial:", page.evaluate(STATE_JS)["inputs"], "inputs")

        page.locator(
            "mat-dialog-container button:has(mat-icon:text-is('delete'))"
        ).first.click(force=True)
        page.wait_for_timeout(2500)
        s = page.evaluate(STATE_JS)
        print("after delete -> inputs:", s["inputs"])
        print("   buttons:", s["buttons"])

        # Deleting a row raises its own Cancel/Ok confirm ON TOP of the change
        # dialog. Leaving it unanswered means the next click lands on that
        # confirm's backdrop, the row is restored, and it looks exactly like
        # "Approve does nothing on a full delete".
        labels = [b["txt"] for b in s["buttons"]]
        if "Ok" in labels and "Cancel" in labels:
            print("   row-delete confirm detected -> pressing Ok")
            page.locator("mat-dialog-container button:has-text('Ok')").last.click(
                force=True)
            page.wait_for_timeout(2500)
            s = page.evaluate(STATE_JS)
            print("   after confirming delete -> inputs:", s["inputs"],
                  "buttons:", [b["txt"] for b in s["buttons"]])

        print("   errors :", s["errors"], "ng-invalid count:", s["invalid"])

        approve = page.locator(
            "mat-dialog-container button:has-text('Approve')").first
        print("   Approve disabled?:",
              approve.get_attribute("disabled") is not None
              or approve.get_attribute("aria-disabled") == "true")

        approve.click(force=True)
        # give it a generous window before concluding it is stuck
        for i in range(8):
            page.wait_for_timeout(2500)
            st = page.evaluate(STATE_JS)
            labels = [b["txt"] for b in st["buttons"]]
            if "Save" in labels or "Back" in labels:
                print(f"   advanced to reason step after {(i+1)*2.5:.0f}s: {labels}")
                break
        else:
            st = page.evaluate(STATE_JS)
            print("   DID NOT advance after 20s")
            print("   buttons:", st["buttons"])
            print("   errors :", st["errors"], "ng-invalid:", st["invalid"])
            print("   text   :", st["text"][:260].replace("\n", " | "))

        page.screenshot(path=str(OUT / "fulldelete_approve.jpeg"), quality=72,
                        type="jpeg")

        snack = page.evaluate(
            "() => [...document.querySelectorAll('simple-snack-bar,"
            ".mat-snack-bar-container')].map(e => (e.innerText||'').trim())")
        print("   snackbars:", snack)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
