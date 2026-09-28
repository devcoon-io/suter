"""SILO-2237: reveal the archive control on a Product Group row.

Clicking a row opens nothing, so the control is likely revealed on hover or is
an icon rendered inside the row that the plain button scan missed. This hovers
the WZ 1300 row and dumps its full HTML.
"""
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2237"


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        page.goto(f"{BASE}/admin/priceList", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(7000)
        page.locator("*:text-is('Product Groups')").first.click(force=True)
        page.wait_for_timeout(6000)
        page.locator("*:text-is('Hot water')").first.click(force=True)
        page.wait_for_timeout(6000)

        # The clickable element is the span.cursor-pointer INSIDE the name cell,
        # not the row or the td. Clicking the row does nothing at all.
        span = page.locator("span.cursor-pointer:text-is('WZ 1300')").first
        if not span.count():
            span = page.locator("tr:has(td:text-is('WZ 1300')) span.cursor-pointer").first
        print("clickable span found:", span.count() > 0)
        span.click(force=True)
        page.wait_for_timeout(5000)

        info = page.evaluate(
            """() => {
              const vis = el => {const r = el.getBoundingClientRect();
                                 return r.width>0 && r.height>0;};
              const ds = [...document.querySelectorAll('mat-dialog-container')]
                          .filter(vis);
              return {url: location.href, dialogs: ds.map(d => ({
                component: d.firstElementChild?.tagName || '',
                buttons: [...d.querySelectorAll('button')].map(b => ({
                  t:(b.innerText||'').trim().slice(0,20),
                  i:((b.querySelector('mat-icon')||{}).textContent||'').trim()})),
                checks: [...d.querySelectorAll('mat-checkbox')].map(c => ({
                  label:(c.innerText||'').trim().slice(0,30),
                  checked:(c.className||'').includes('checked')})),
                text: (d.innerText||'').slice(0,600)}))};
            }"""
        )
        print("url:", info["url"])
        print("dialogs:", len(info["dialogs"]))
        for d in info["dialogs"]:
            print("  component:", d["component"])
            print("  buttons  :", d["buttons"][:14])
            print("  checks   :", d["checks"][:8])
            print("  text     :", d["text"][:350].replace("\n", " | "))
        page.screenshot(path=str(OUT / "pg_dialog.jpeg"), quality=75, type="jpeg")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
