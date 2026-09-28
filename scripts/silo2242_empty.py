"""Inspect the empty Energy manual-change dialog: how does a user add a position?"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
PID = "6a779cfa1d83bfb565d5c0b9"


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")
        page.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(6000)
        page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
        page.wait_for_timeout(6000)
        page.locator("*:text-is('Energy')").first.click(force=True)
        page.wait_for_timeout(5000)
        page.locator("button:has(mat-icon:text-is('pan_tool'))").first.click(force=True)
        page.wait_for_timeout(5000)

        info = page.evaluate(
            """() => {
              const vis = el => {const r = el.getBoundingClientRect();
                                 return r.width>0 && r.height>0;};
              const d = [...document.querySelectorAll('mat-dialog-container')]
                          .filter(vis).pop();
              if (!d) return {open:false};
              return {open:true,
                allButtons: [...d.querySelectorAll('button')].map(b => ({
                  txt: (b.innerText||'').trim().slice(0,20),
                  icon: ((b.querySelector('mat-icon')||{}).textContent||'').trim(),
                  cls: (b.className||'').toString().slice(0,45)})),
                icons: [...d.querySelectorAll('mat-icon')].map(
                  m => (m.textContent||'').trim()),
                html: d.innerHTML.slice(0, 1500),
                text: (d.innerText||'')};
            }"""
        )
        print("open:", info.get("open"))
        print("\nbuttons:")
        for b in info.get("allButtons") or []:
            print("   ", b)
        print("\nicons:", info.get("icons"))
        print("\ntext:\n", info.get("text"))
        page.screenshot(path=str(OUT / "empty_dialog.jpeg"), quality=75, type="jpeg")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
