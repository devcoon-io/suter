"""SILO-2237 part 4: prove that the missing energy config on WZ 2000 actually
blocks offer creation, by comparing it against the fixed WZ 1300 on HKU.

The client warns on exactly this condition:
    console.warn("templateEquipments: missing/archived group or price list for", ...)
and the ticket adds a user-facing message (errors.missingPriceInformationErrorMessage,
"Pricing information is missing for one or more items on this device.").

Method: open the proposal creation form on HKU, pick each WZ device in turn, and
record any console warning or on-screen error. Nothing is saved.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2237"
OUT.mkdir(parents=True, exist_ok=True)

DEVICES = ["WZ 1300", "WZ 2000"]


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        logs = []
        page.on("console", lambda m: logs.append((m.type, m.text[:220])))

        login(page)
        switch_tenant(page, "HKU")

        for dev in DEVICES:
            logs.clear()
            print(f"\n================ {dev} ================")

            page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])'
                         ).first.click(force=True)
            page.wait_for_timeout(2500)
            page.locator('ul.nav.navbar-nav li a:has-text("Proposal")'
                         ).first.click(force=True)
            page.wait_for_timeout(4000)

            dlg = page.locator(
                'h2.mat-dialog-title:has-text("An unfinished proposal version")')
            if dlg.count():
                page.locator("mat-dialog-container button:has-text('No')"
                             ).first.click(force=True)
                page.wait_for_timeout(2000)

            # Application: Hot Water
            sel = page.locator('mat-select[formcontrolname="costUnitAbacus"]').first
            sel.click(force=True)
            page.wait_for_timeout(1800)
            opt = page.locator('mat-option:has-text("Hot Water")').first
            if opt.count():
                opt.click(force=True)
            page.wait_for_timeout(2000)

            # device sub-template
            name_in = page.locator('input[formcontrolname="name"][type="text"]').first
            if name_in.count():
                name_in.fill(dev)
                page.wait_for_timeout(700)
            sub = page.locator('mat-select[formcontrolname="subTemplate"]').first
            if sub.count():
                sub.click(force=True)
                page.wait_for_timeout(1800)
                o = page.locator(f'mat-option:has-text("{dev}")').first
                print("   option present:", o.count() > 0)
                if o.count():
                    o.click(force=True)
                    page.wait_for_timeout(3500)

            warns = [t for lvl, t in logs
                     if "templateEquipments" in t or "missing" in t.lower()]
            print("   console warnings:", warns[:3] if warns else "none")

            body = page.evaluate("() => document.body.innerText")
            for marker in ("Pricing information is missing",
                           "Preisinformation", "missing"):
                if marker.lower() in body.lower():
                    line = [l.strip() for l in body.split("\n")
                            if marker.lower() in l.lower()]
                    print(f"   on-screen '{marker}':", line[:2])
                    break
            else:
                print("   no on-screen pricing error")

            page.screenshot(path=str(OUT / f"{dev.replace(' ', '_')}.jpeg"),
                            quality=65, type="jpeg")
            page.keyboard.press("Escape")
            page.wait_for_timeout(1500)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
