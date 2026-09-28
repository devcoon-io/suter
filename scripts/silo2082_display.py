"""SILO-2082 checks 3 and 4: multi-supplier display, and the master-equipment
product-group filter.

Comment 48275 items 2 and 4:
  · spare parts / tools / peripherals can hold MULTIPLE suppliers
  · filtering by master equipment product group in two places:
      Equipment -> Spare Parts, and Admin -> Product Groups -> Spare parts

Bundle analysis raised a concern to check on screen: three equipment list
columns render the supplier via the new `joinNames` pipe, but three others
still read `e.manufacturer.name`. Reading `.name` on an ARRAY yields undefined,
so those columns would render EMPTY even though the record has a supplier.
The scalar readers sit near the /devices/sales/ list.

Read-only.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2082"
OUT.mkdir(parents=True, exist_ok=True)

TABLE_JS = """() => {
  const t = document.querySelector('table');
  if (!t) return {error: 'no table'};
  const heads = [...t.querySelectorAll('th')].map(h => (h.innerText||'').trim());
  const rows = [...t.querySelectorAll('tbody tr')].slice(0, 8).map(
    tr => [...tr.querySelectorAll('td')].map(c => (c.innerText||'').trim()));
  return {error: null, heads, rows};
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        # what the API says each record holds
        sp = api(page, "/api/spareParts")["json"] or []
        print("=== spare parts from API ===")
        for s in sp[:4]:
            mans = s.get("manufacturer") or []
            names = [m.get("name") for m in mans if isinstance(m, dict)]
            print(f"   {str(s.get('description'))[:34]:34s} suppliers={names} "
                  f"equipmentGroup={s.get('equipmentGroup')}")

        for route, label in (("/devices/sales", "Sales devices list"),
                             ("/devices/spareParts", "Spare parts list")):
            page.goto(BASE + route, wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(8000)
            t = page.evaluate(TABLE_JS)
            print(f"\n=== {label} ({route}) ===")
            print("   url:", page.url)
            if t.get("error"):
                print("   ", t["error"])
                continue
            print("   headers:", t["heads"])
            for r in t["rows"][:5]:
                print("     ", r)
            page.screenshot(path=str(OUT / f"{label.split()[0].lower()}.jpeg"),
                            quality=68, type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
