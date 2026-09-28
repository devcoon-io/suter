"""SILO-2250 STEP 4: THE VERIFICATION. Delete a NON-LAST position and see which
row actually disappears.

Fixture, SET project 6a858efc8c7b235cf59a9da7, Billing -> Rental Equipment:
    [0] Mobile warm air heater S 150   15 x 58.00 -> 783.00   <- DELETE THIS
    [1] Silo connection per heater     15 x 14.00 -> 189.00
    [2] Warm air hose, 10-metre piece       2.00  ->   0.00   <- LAST

Dialog: APP-INVOICE-EQUIPMENT-DIALOG "Associating equipments", buttons
[close, Remove, Save]. Remove is the path that had the bug.

    OLD: equipments.splice(equipments.indexOf(copy), 1)
         indexOf -> -1 on a non-identical object, splice(-1,1) kills the LAST row
    NEW: findIndex(e => e._id === invoiceEquipment._id) + `if (index === -1) return`

EXPECTED IF FIXED : "Mobile warm air heater S 150" gone, "Warm air hose" present
EXPECTED IF BROKEN: "Mobile warm air heater S 150" present, "Warm air hose" gone

The state is read back from the API afterwards, because the screen can show a
value that was never persisted.

Writes to staging. The position is re-added afterwards is NOT possible through
this dialog, so the run records the before/after and reports honestly; the
fixture project is a QA project (QA2109E), not customer data.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2250"
VID = OUT / "video"
PID = "6a858efc8c7b235cf59a9da7"


def shot(page, name):
    p = OUT / f"{name}.jpeg"
    page.screenshot(path=str(p), quality=82, type="jpeg", full_page=True)
    print(f"    [shot] {p.name}")


def rows_of(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('table tbody tr')]
             .map(tr => (tr.innerText||'').replace(/\\s+/g,' ').trim().slice(0,80))
             .filter(t => t)""")


def api_equipments(page):
    r = api(page, f"/api/billingByProject?id={PID}")
    data = r["json"]
    items = data if isinstance(data, list) else [data]
    for it in items:
        bt = (it or {}).get("billingTemplate") or {}
        eqs = bt.get("equipments")
        if eqs:
            return [e.get("_id") for e in eqs]
    return []


def open_equipment_tab(page):
    page.goto(f"{BASE}/projects/kanbanBoard/{PID}",
              wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(7000)
    page.locator('a[mat-tab-link]:has-text("Invoicing")').first.click(force=True)
    page.wait_for_timeout(7000)
    page.locator("text='Rental Equipment'").first.click(force=True)
    page.wait_for_timeout(7000)


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=110)
        try:
            login(page)
            switch_tenant(page, "SET")
            open_equipment_tab(page)

            before_rows = rows_of(page)
            before_ids = api_equipments(page)
            print("=== BEFORE ===")
            for i, r in enumerate(before_rows):
                print(f"   [{i}] {r}")
            print("   api equipment ids:", before_ids)
            shot(page, "06_before_delete")

            # open the dialog on position 0 and Remove
            row0 = page.locator("table tbody tr").nth(0)
            target_text = row0.inner_text()[:60].replace("\n", " ")
            print(f"\ndeleting row 0: {target_text}")
            row0.locator("mat-icon:text-is('edit')").first.click(force=True)
            page.wait_for_timeout(5000)
            shot(page, "07_dialog")

            page.locator("mat-dialog-container button:has-text('Remove')").first.click(force=True)
            page.wait_for_timeout(3000)
            # a confirm may appear
            confirm = page.locator("mat-dialog-container button:has-text('Ok'), "
                                   "mat-dialog-container button:has-text('Yes')")
            if confirm.count():
                print("   confirm dialog appeared, accepting")
                confirm.first.click(force=True)
            page.wait_for_timeout(9000)
            shot(page, "08_after_delete")

            after_rows = rows_of(page)
            after_ids = api_equipments(page)
            print("\n=== AFTER ===")
            for i, r in enumerate(after_rows):
                print(f"   [{i}] {r}")
            print("   api equipment ids:", after_ids)

            print("\n=== ANALYSIS ===")
            removed = [i for i in before_ids if i not in after_ids]
            print(f"   ids removed: {removed}")
            print(f"   was index   : "
                  f"{[before_ids.index(i) for i in removed] if removed else 'none'}")
            heater_gone = not any("Mobile warm air heater" in r for r in after_rows)
            hose_present = any("Warm air hose" in r for r in after_rows)
            print(f"   'Mobile warm air heater S 150' gone : {heater_gone}")
            print(f"   'Warm air hose' still present       : {hose_present}")
            if heater_gone and hose_present:
                print("   >>> PASS: the chosen row was deleted, the last row survived")
            elif not heater_gone and not hose_present:
                print("   >>> FAIL: the LAST row was deleted instead (the SUP-520 bug)")
            else:
                print("   >>> INCONCLUSIVE, inspect the screenshots")
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2250_delete.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
