"""SILO-2242 verification: manual invoice change, including full delete.

Supposed to be (SUP-512 + Roman comment 48268): a manual change on the invoice
takes effect, and a manual FULL DELETE (removing every position) takes effect
too.

Flow in the deployed build (project-invoice-* components):
  click 'switch_access_shortcut_add'
    -> manualInvoiceWarningDialog()      (only when no billing copy exists yet)
    -> manualInvoice<Section>ChangeDialog({records, isEdit, initial...})
  On save the records are stored as a BILLING COPY. The copy is applied to the
  invoice, and marked applied, by applyBillingCopy() in api/controllers/billing.js.

The bug: before the fix, `records?.length` and `if (!replaced) return null` meant
an EMPTY records array (full delete) and a manual value of 0 were both treated as
"nothing changed", so the copy stayed pending forever and every later invoice was
re-zeroed by it.

READ ONLY with respect to Abacus: no invoice is completed. The dialog is opened
and closed without saving unless --write is passed.
"""
import argparse
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)

PID = "6a77941585462a8a490a5044"

DIALOG_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open: false};
  return {
    open: true,
    title: ((d.querySelector('h1,h2,h3')||{}).innerText||'').trim(),
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
             .filter(Boolean),
    inputs: [...d.querySelectorAll('input')].map(i => ({
      fc: i.getAttribute('formcontrolname')||'', type: i.type,
      val: (i.value||'').slice(0,20)})),
    rowCount: d.querySelectorAll('tr').length,
    text: (d.innerText||'').slice(0, 400)
  };
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--section", default="Energy")
    args = ap.parse_args()

    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        page.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(7000)
        page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
        page.wait_for_timeout(7000)
        page.locator(f"*:text-is('{args.section}')").first.click(force=True)
        page.wait_for_timeout(6000)

        trigger = page.locator(
            "button:has(mat-icon:text-is('switch_access_shortcut_add'))").first
        trigger.wait_for(state="visible", timeout=10000)
        print("manual-change trigger found; clicking")
        trigger.click(force=True)
        page.wait_for_timeout(4000)

        first = page.evaluate(DIALOG_JS)
        print("\n--- dialog 1 ---")
        print("open:", first.get("open"), "| title:", first.get("title", "")[:70])
        print("buttons:", first.get("buttons"))
        print("text:", (first.get("text") or "")[:260].replace("\n", " | "))
        page.screenshot(path=str(OUT / "warn_dialog.jpeg"), quality=65, type="jpeg")

        # the warning gate: confirm to reach the real change dialog
        for label in ("Ok", "OK", "Yes", "Continue", "Confirm"):
            b = page.locator(f"mat-dialog-container button:has-text('{label}')").first
            if b.count():
                print(f"confirming warning via '{label}'")
                b.click(force=True)
                page.wait_for_timeout(5000)
                break

        second = page.evaluate(DIALOG_JS)
        if not second.get("open"):
            # the change dialog can take a moment to build its table
            for _ in range(6):
                page.wait_for_timeout(2500)
                second = page.evaluate(DIALOG_JS)
                if second.get("open"):
                    break
        print("\n--- dialog 2 (manual change) ---")
        print("open:", second.get("open"), "| title:", (second.get("title") or "")[:70])
        print("buttons:", second.get("buttons"))
        print("rowCount:", second.get("rowCount"))
        print("inputs:", (second.get("inputs") or [])[:14])
        print("text:", (second.get("text") or "")[:400].replace("\n", " | "))
        if not second.get("open"):
            errs = page.evaluate(
                "() => [...document.querySelectorAll('simple-snack-bar,"
                ".mat-snack-bar-container')].map(e => (e.innerText||'').trim())")
            print("snackbars:", errs)
        page.screenshot(path=str(OUT / "change_dialog.jpeg"), quality=65, type="jpeg")

        page.keyboard.press("Escape")
        page.wait_for_timeout(1500)
        page.keyboard.press("Escape")
        page.wait_for_timeout(1500)
        print("\nclosed without saving. dialog open:",
              page.evaluate(DIALOG_JS).get("open"))

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
