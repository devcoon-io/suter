"""SILO-2250 STEP 2: open Billing -> Rental Equipment and inventory the rows.

The Invoicing tab shows section SUMMARIES (Rental Equipment 972.00, Service
10'981.48, ...). The individual positions live behind the left sidebar links
under "Billing": Rental Equipment / Service / Energy / Additional Services.

That list is app-project-invoice-equipment, the component whose delete path had
the indexOf bug. Click into it, list the rows, and find the per-row control that
opens invoiceEquipmentDialog.

Recorded with video and screenshots.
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


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=100)
        try:
            login(page)
            switch_tenant(page, "SET")
            page.goto(f"{BASE}/projects/kanbanBoard/{PID}",
                      wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(7000)
            page.locator('a[mat-tab-link]:has-text("Invoicing")').first.click(force=True)
            page.wait_for_timeout(8000)

            # sidebar links under Billing
            links = page.evaluate(
                """() => [...document.querySelectorAll('a, li, span')]
                     .map(e => (e.innerText||'').trim())
                     .filter(t => t === 'Rental Equipment' || t === 'Service'
                               || t === 'Energy' || t === 'Additional Services')""")
            print("sidebar candidates:", links)

            # click the FIRST 'Rental Equipment' in the left sidebar
            side = page.locator("text='Rental Equipment'")
            print("matches for 'Rental Equipment':", side.count())
            side.first.click(force=True)
            page.wait_for_timeout(8000)
            print("url:", page.url)
            shot(page, "03_rental_equipment")

            info = page.evaluate("""() => {
              const comps = [...new Set([...document.querySelectorAll('*')]
                .map(e => e.tagName).filter(t => t.startsWith('APP-')))];
              const rows = [...document.querySelectorAll('table tbody tr')]
                .slice(0, 20)
                .map(tr => [...tr.querySelectorAll('td')]
                   .map(c => (c.innerText||'').trim().slice(0, 34)));
              const icons = [...new Set([...document.querySelectorAll('mat-icon')]
                .map(e => (e.innerText||'').trim()))];
              return {comps, rows, icons};
            }""")
            print("\ncomponents:", [c for c in info["comps"] if "INVOI" in c or "EQUIP" in c])
            print("icons:", info["icons"])
            print(f"\nrows: {len(info['rows'])}")
            for i, r in enumerate(info["rows"]):
                print(f"   [{i}]", r)
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2250_step2.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
