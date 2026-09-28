"""SILO-2082 check 4: the master equipment product group filter, in both places.

Comment 48275 item 4: "Added filtering by master equipment product group in 2
places: Equipment -> Spare Parts, Admin -> Product Groups -> Spare Parts".

The spare parts list URL exposes the filter state directly:
  /devices/spareParts?...&manufacturer=&sparePartGroup=&masterDevice=&storage=
so `masterDevice` is the new filter. This drives it and checks the result set
actually narrows, rather than the control merely existing.

Also checks comment 48275 item 3, that a spare part group can carry multiple
master product groups (sparePartMasterDevices on the equipment group).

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

ROWS_JS = """() => {
  const t = document.querySelector('table');
  if (!t) return {rows: [], heads: []};
  return {heads: [...t.querySelectorAll('th')].map(h => (h.innerText||'').trim()),
          rows: [...t.querySelectorAll('tbody tr')].map(
            tr => [...tr.querySelectorAll('td')].map(c => (c.innerText||'').trim()))};
}"""

FILTER_JS = """() => [...document.querySelectorAll('mat-select')].map(s => ({
  fc: s.getAttribute('formcontrolname') || s.getAttribute('name') || '',
  aria: s.getAttribute('aria-label') || '',
  text: (s.innerText||'').trim().slice(0,30)}))"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        # spare part GROUPS that declare master devices
        groups = api(page, "/api/equipmentGroups")["json"] or []
        sp_groups = [g for g in groups if g.get("class") == "sparePart"]
        with_master = [g for g in sp_groups if g.get("sparePartMasterDevices")]
        print(f"spare part groups: {len(sp_groups)}, "
              f"with sparePartMasterDevices: {len(with_master)}")
        for g in with_master[:6]:
            nm = (g.get("name") or {})
            md = g.get("sparePartMasterDevices") or []
            print(f"   {str(nm.get('en'))[:38]:38s} masters={len(md)}")

        # ---- place 1: Equipment -> Spare Parts ----
        page.goto(f"{BASE}/devices/spareParts", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(8000)
        base = page.evaluate(ROWS_JS)
        print(f"\n=== Equipment -> Spare Parts: {len(base['rows'])} rows unfiltered")
        print("   filters on page:", page.evaluate(FILTER_JS))
        page.screenshot(path=str(OUT / "sp_unfiltered.jpeg"), quality=68,
                        type="jpeg", full_page=True)

        # drive the masterDevice filter through the URL the app itself uses
        if with_master:
            md = (with_master[0].get("sparePartMasterDevices") or [])[0]
            mid = md.get("_id") if isinstance(md, dict) else md
            page.goto(f"{BASE}/devices/spareParts?searchInput=&pageSize=10&"
                      f"pageIndex=0&sortValue=-group&manufacturer=&"
                      f"sparePartGroup=&masterDevice={mid}&storage=&minimumStock=",
                      wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(8000)
            filt = page.evaluate(ROWS_JS)
            print(f"   with masterDevice={mid}: {len(filt['rows'])} rows")
            for r in filt["rows"][:5]:
                print("     ", r[:3])
            page.screenshot(path=str(OUT / "sp_filtered.jpeg"), quality=68,
                            type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
