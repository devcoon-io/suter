"""SILO-2237: locate the archive control in the Price List admin UI and drive it."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2237"

DLG = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const ds = [...document.querySelectorAll('mat-dialog-container')].filter(vis);
  return ds.map(d => ({component: d.firstElementChild?.tagName || '',
    buttons: [...d.querySelectorAll('button')].map(b => ({
      t: (b.innerText||'').trim().slice(0,18),
      i: ((b.querySelector('mat-icon')||{}).textContent||'').trim()})),
    checks: [...d.querySelectorAll('mat-checkbox')].map(
      c => ({label: (c.innerText||'').trim().slice(0,26),
             checked: (c.className||'').includes('checked')})),
    listItems: [...d.querySelectorAll('li')].map(li => (li.innerText||'').trim())
                .filter(Boolean),
    text: (d.innerText||'').slice(0,600)}));
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")
        page.goto(f"{BASE}/admin/priceList", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(9000)

        # open the first price list row for editing
        row = page.locator("tr:has-text('Daily Rental Rate')").first
        print("row found:", row.count() > 0)
        if row.count():
            row.click(force=True)
            page.wait_for_timeout(4000)
            print("after row click, url:", page.url)
            ds = page.evaluate(DLG)
            for d in ds:
                print("\ndialog:", d["component"])
                print("  buttons:", d["buttons"][:12])
                print("  checks :", d["checks"][:6])
                print("  text   :", d["text"][:260].replace("\n", " | "))
            page.screenshot(path=str(OUT / "pl_edit.jpeg"), quality=70, type="jpeg")

            if not ds:
                # maybe an inline edit icon
                btns = page.evaluate(
                    """() => [...document.querySelectorAll('button')].map(b => ({
                         t:(b.innerText||'').trim().slice(0,18),
                         i:((b.querySelector('mat-icon')||{}).textContent||'').trim()}))
                       .filter(b => b.t || b.i)"""
                )
                seen, uniq = set(), []
                for b in btns:
                    k = (b["t"], b["i"])
                    if k not in seen:
                        seen.add(k); uniq.append(b)
                print("page buttons:", uniq[:25])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
