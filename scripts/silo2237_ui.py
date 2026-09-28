"""SILO-2237 part 7: the archiving guard in the real UI.

Roman comment 48234 asks for two things:
  1. A Price List / Product Group cannot be archived while a sub-template still
     uses it.
  2. When the attempt is blocked, the system SHOWS where it is still used.

The API half is already proven (409 + usages). This drives the Admin UI so the
user-facing half is verified too: the dialog must appear and list the templates,
not just fail silently or show a raw JSON error.

Nothing is archived: the attempt is expected to be refused.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2237"
OUT.mkdir(parents=True, exist_ok=True)

DIALOG_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open:false};
  return {open:true, component: d.firstElementChild?.tagName || '',
    listItems: [...d.querySelectorAll('li')].map(li => (li.innerText||'').trim())
                .filter(Boolean),
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
              .filter(Boolean),
    text: (d.innerText||'').slice(0,700)};
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        page.goto(f"{BASE}/admin/priceList", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(9000)
        print("url:", page.url)

        rows = page.evaluate(
            """() => [...document.querySelectorAll('tr')].slice(0,12).map(
                 tr => [...tr.querySelectorAll('td,th')]
                        .map(c => (c.innerText||'').trim()).filter(Boolean))
                 .filter(r => r.length)"""
        )
        print("table rows:")
        for r in rows[:8]:
            print("   ", r[:6])

        icons = page.evaluate(
            """() => [...new Set([...document.querySelectorAll('mat-icon')]
                 .map(m => (m.textContent||'').trim()).filter(Boolean))]"""
        )
        print("icons on page:", icons[:20])

        arch = page.locator(
            "button:has(mat-icon:text-is('archive')), "
            "button:has(mat-icon:text-is('inventory_2')), "
            "button:has(mat-icon:text-is('inventory'))").first
        print("archive control found:", arch.count() > 0)

        if arch.count():
            arch.click(force=True)
            page.wait_for_timeout(2500)
            d = page.evaluate(DIALOG_JS)
            print("\nconfirm dialog:", d.get("component"), d.get("buttons"))
            ok = page.locator("mat-dialog-container button:has-text('Ok')").last
            if ok.count():
                ok.click(force=True)
                page.wait_for_timeout(4000)
            d2 = page.evaluate(DIALOG_JS)
            print("\nresult dialog:", d2.get("component"))
            print("buttons:", d2.get("buttons"))
            print("list items:", (d2.get("listItems") or [])[:8])
            print("text:", (d2.get("text") or "")[:400].replace("\n", " | "))
            page.screenshot(path=str(OUT / "archive_guard_ui.jpeg"), quality=72,
                            type="jpeg")
            page.keyboard.press("Escape")

        page.screenshot(path=str(OUT / "pricelist_admin.jpeg"), quality=65,
                        type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
