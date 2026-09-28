"""SILO-2237: find the archive control in the Admin Price List / Product Groups UI.

Earlier attempts clicked a table row and got nothing. This maps the page
properly: the nav items, what a row click does, and every control that appears
in each sub-view, so the archive affordance can be located rather than guessed.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2237"
OUT.mkdir(parents=True, exist_ok=True)

SCAN = """() => {
  const btns = [...document.querySelectorAll('button')].map(b => {
    const r = b.getBoundingClientRect();
    return {t: (b.innerText||'').trim().slice(0,22),
            i: ((b.querySelector('mat-icon')||{}).textContent||'').trim(),
            tip: b.getAttribute('ng-reflect-message') || b.getAttribute('mattooltip') || '',
            vis: r.width>0 && r.height>0};
  }).filter(b => b.vis && (b.t || b.i));
  const seen = new Set(); const uniq = [];
  btns.forEach(b => {const k = b.t+'|'+b.i; if(!seen.has(k)){seen.add(k); uniq.push(b);}});
  return {
    buttons: uniq,
    navItems: [...document.querySelectorAll('.mat-list-item, [role=tab], a[href*=navItem]')]
                .map(e => (e.innerText||'').trim().split('\\n')[0]).filter(Boolean),
    checkboxes: [...document.querySelectorAll('mat-checkbox')]
                 .map(c => (c.innerText||'').trim().slice(0,30)).filter(Boolean).slice(0,12),
    slides: [...document.querySelectorAll('mat-slide-toggle')]
             .map(c => (c.innerText||'').trim().slice(0,30)).slice(0,12)
  };
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        page.goto(f"{BASE}/admin/priceList", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(9000)

        s = page.evaluate(SCAN)
        print("=== /admin/priceList ===")
        print("navItems:", [n for n in s["navItems"]][:24])
        print("buttons :", s["buttons"][:20])
        print("checkboxes:", s["checkboxes"])
        print("slides:", s["slides"])
        page.screenshot(path=str(OUT / "ui_01_pricelist.jpeg"), quality=68,
                        type="jpeg", full_page=True)

        # try the price list NAME cell rather than the whole row
        cell = page.locator("td:has-text('Daily Rental Rate')").first
        if cell.count():
            cell.click(force=True)
            page.wait_for_timeout(4000)
            s2 = page.evaluate(SCAN)
            print("\n=== after clicking a price list NAME cell ===")
            print("url:", page.url)
            print("buttons:", s2["buttons"][:22])
            page.screenshot(path=str(OUT / "ui_02_after_cell.jpeg"), quality=68,
                            type="jpeg", full_page=True)

        # product groups page: the ticket's other archive surface
        page.goto(f"{BASE}/admin/productGroups", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(9000)
        s3 = page.evaluate(SCAN)
        print("\n=== /admin/productGroups ===")
        print("url:", page.url)
        print("navItems:", s3["navItems"][:20])
        print("buttons :", s3["buttons"][:22])
        page.screenshot(path=str(OUT / "ui_03_productgroups.jpeg"), quality=68,
                        type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
