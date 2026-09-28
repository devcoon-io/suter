"""SILO-2250 STEP 3: open the edit dialog on a NON-LAST position.

Screen: Billing -> Rental Equipment (?sideBar=equipment), component
APP-PROJECT-INVOICE-EQUIPMENT. Three positions:
    [0] Mobile warm air heater S 150     15 x 58.00  ->   783.00
    [1] Silo connection per heater       15 x 14.00  ->   189.00
    [2] Warm air hose, 10-metre piece         2.00   ->     0.00   <- LAST

Simon's report: deleting a middle position removed the LOWEST line instead.
Old code did splice(indexOf(copy), 1); indexOf on a non-identical object gives
-1, and splice(-1,1) removes the LAST element.

So deleting position [0] is the decisive test:
    FIXED  -> "Mobile warm air heater S 150" disappears, "Warm air hose" stays
    BROKEN -> "Mobile warm air heater S 150" stays, "Warm air hose" disappears

This step only OPENS the dialog on position [0] and inventories its controls,
so the actual Remove is a deliberate, separate action.

Recorded. Read-only (no delete performed).
"""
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
    page.screenshot(path=str(p), quality=80, type="jpeg", full_page=True)
    print(f"    [shot] {p.name}")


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
            shot(page, "04_before_open")

            # the edit control inside the FIRST position row
            row0 = page.locator("table tbody tr").nth(0)
            print("row0 text:", row0.inner_text()[:90].replace("\n", " | "))
            edit = row0.locator("mat-icon:text-is('edit')").first
            print("edit icon in row0:", edit.count())
            edit.click(force=True)
            page.wait_for_timeout(6000)

            dlg = page.evaluate("""() => {
              const d = document.querySelector('mat-dialog-container');
              if (!d) return {open: false};
              const comp = [...d.querySelectorAll('*')]
                .map(e => e.tagName).find(t => t.startsWith('APP-'));
              return {open: true, component: comp,
                      title: (d.querySelector('h1,h2,.mat-dialog-title')||{}).innerText || '',
                      buttons: [...d.querySelectorAll('button')]
                        .map(b => (b.innerText||'').trim()).filter(Boolean),
                      text: (d.innerText||'').slice(0, 400)};
            }""")
            print("\ndialog:", {k: v for k, v in dlg.items() if k != "text"})
            print("dialog text:\n", dlg.get("text", "")[:400])
            shot(page, "05_dialog_open")
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2250_step3.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
