"""Locate the manual-change trigger on a billing section."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

PID = "6a77941585462a8a490a5044"


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")
        page.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(7000)
        page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
        page.wait_for_timeout(7000)
        page.locator("*:text-is('Energy')").first.click(force=True)
        page.wait_for_timeout(6000)

        btns = page.evaluate(
            """() => [...document.querySelectorAll('button')].map((b, i) => {
                 const r = b.getBoundingClientRect();
                 return {i, txt: (b.innerText||'').trim().slice(0,28),
                         icon: (b.querySelector('mat-icon')||{}).textContent||'',
                         cls: (b.className||'').toString().slice(0,50),
                         x: Math.round(r.x), y: Math.round(r.y),
                         vis: r.width>0 && r.height>0};
               }).filter(b => b.vis)"""
        )
        print("VISIBLE BUTTONS:")
        for b in btns:
            print("  ", b)

        icons = page.evaluate(
            """() => [...document.querySelectorAll('mat-icon')].map(m => {
                 const r = m.getBoundingClientRect();
                 return {t: (m.textContent||'').trim(),
                         svg: m.getAttribute('svgicon')||'',
                         x: Math.round(r.x), y: Math.round(r.y),
                         vis: r.width>0 && r.height>0};
               }).filter(m => m.vis && m.t)"""
        )
        print("\nVISIBLE ICONS:")
        for i in icons:
            print("  ", i)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
