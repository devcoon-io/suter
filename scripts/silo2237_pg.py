"""SILO-2237: reach Product Groups via the real top-nav tab and find the archive
control, so Roman's "show me where it is still used" dialog can be seen.

The price list rows sit under product-group headings and carry no per-row
control; the archive affordance belongs to the Product Groups tab. Navigating
by URL to /admin/productGroups 404s, so the tab must be clicked.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2237"

SCAN = """() => {
  const btns = [...document.querySelectorAll('button')].map(b => {
    const r = b.getBoundingClientRect();
    return {t:(b.innerText||'').trim().slice(0,22),
            i:((b.querySelector('mat-icon')||{}).textContent||'').trim(),
            x:Math.round(r.x), y:Math.round(r.y),
            vis:r.width>0 && r.height>0};
  }).filter(b => b.vis && (b.t||b.i));
  const seen=new Set(); const uniq=[];
  btns.forEach(b=>{const k=b.t+'|'+b.i; if(!seen.has(k)){seen.add(k);uniq.push(b);}});
  return {url: location.href, buttons: uniq,
          icons: [...new Set([...document.querySelectorAll('mat-icon')]
                   .map(m=>(m.textContent||'').trim()).filter(Boolean))]};
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        page.goto(f"{BASE}/admin/priceList", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(8000)

        tab = page.locator("*:text-is('Product Groups')").first
        print("Product Groups tab present:", tab.count() > 0)
        tab.click(force=True)
        page.wait_for_timeout(8000)

        s = page.evaluate(SCAN)
        print("url:", s["url"])
        print("icons:", s["icons"][:24])
        print("buttons:")
        for b in s["buttons"][:26]:
            print("   ", b)
        page.screenshot(path=str(OUT / "pg_01.jpeg"), quality=70, type="jpeg",
                        full_page=True)

        # sub-tabs mirror the price list ones (Silos/Tanks, Warm air, Hot water...)
        subs = page.evaluate(
            """() => [...document.querySelectorAll('a,div,span')]
                 .map(e => (e.innerText||'').trim())
                 .filter(t => t && t.length < 22 &&
                   ['Silos/Tanks','Warm air','Hot water','Cooler','Peripherals',
                    'Tools','Spare parts','Dehumidification','Work'].includes(t))"""
        )
        print("\nsub-tabs:", sorted(set(subs)))

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
