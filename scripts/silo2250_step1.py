"""SILO-2250 STEP 1: reach the Invoice equipment screen in a real browser.

Fixture: SET project 6a858efc8c7b235cf59a9da7 (active), billingTemplate
6a867bc01709fb7dc9b36069, 3 equipments:
    [0] 6a867bc01709fb7dc9b3606d  qty=1 days=15
    [1] 6a867bc01709fb7dc9b36076  qty=1 days=15
    [2] 6a867bc01709fb7dc9b3607a  qty=0 days=0     <- LAST, the old bug's victim

The component under test is project-invoice-equipment, reached from the project
Invoicing view. Find the rows and the per-row edit control that opens
invoiceEquipmentDialog (the dialog whose Remove path had the indexOf bug).

Recorded with video and screenshots.
"""
import json
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2250"
OUT.mkdir(parents=True, exist_ok=True)
VID = OUT / "video"
PID = "6a858efc8c7b235cf59a9da7"


def shot(page, name):
    p = OUT / f"{name}.jpeg"
    page.screenshot(path=str(p), quality=78, type="jpeg", full_page=True)
    print(f"    [shot] {p.name}")


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=100)
        try:
            login(page)
            switch_tenant(page, "SET")

            page.goto(f"{BASE}/projects/kanbanBoard/{PID}",
                      wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(8000)
            print("url:", page.url)
            shot(page, "01_project")

            tabs = page.evaluate(
                """() => [...document.querySelectorAll('a[mat-tab-link], [role=tab], nav a')]
                     .map(e => (e.innerText||'').trim()).filter(t => t && t.length < 30)""")
            print("tabs:", tabs)

            # the invoicing surface
            for label in ("Invoicing", "Invoice", "Rechnung"):
                loc = page.locator(f'a[mat-tab-link]:has-text("{label}")').first
                if loc.count():
                    loc.click(force=True)
                    page.wait_for_timeout(8000)
                    print(f"clicked tab {label!r} -> {page.url}")
                    break
            shot(page, "02_invoicing")

            # what sections / rows exist
            info = page.evaluate("""() => {
              const comps = [...document.querySelectorAll('*')]
                .map(e => e.tagName)
                .filter(t => t.startsWith('APP-') && /INVOIC|BILL|EQUIP/.test(t));
              const rows = [...document.querySelectorAll('table tbody tr')]
                .slice(0, 15)
                .map(tr => [...tr.querySelectorAll('td')]
                   .map(c => (c.innerText||'').trim().slice(0, 30)));
              const icons = [...new Set([...document.querySelectorAll('mat-icon')]
                .map(e => (e.innerText||'').trim()))];
              return {comps: [...new Set(comps)], rows, icons};
            }""")
            print("\ncomponents:", info["comps"])
            print("icons:", info["icons"])
            print(f"rows: {len(info['rows'])}")
            for r in info["rows"]:
                print("   ", r)
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2250_step1.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
