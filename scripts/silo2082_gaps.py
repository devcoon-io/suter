"""SILO-2082 gap closure: the two things I did not actually verify.

Gap 1 - comment 48275 item 4 says the filter is in TWO places:
          Equipment -> Spare Parts        (verified earlier: 2 rows -> 1)
          Admin -> Product Groups -> Spare Parts   (NOT verified)

Gap 2 - the ticket BODY says "It can be applicable for several Equipment, so all
        the Equipment shall be choosable". Earlier I attached exactly ONE master
        group. Plural was never tested: can a spare part group hold several
        master equipment groups, and does the filter honour EACH of them?

This attaches TWO master groups to one spare part group, checks the filter
matches on both independently, and inspects the admin product-group surface.
Reverts everything at the end.
"""
import json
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
  if (!t) return {rows: []};
  return {rows: [...t.querySelectorAll('tbody tr')].map(
    tr => [...tr.querySelectorAll('td')].map(c => (c.innerText||'').trim()))};
}"""

FILTER_JS = """() => [...document.querySelectorAll('mat-select')].map(s => ({
  fc: s.getAttribute('formcontrolname') || '',
  text: (s.innerText||'').trim().slice(0,26)}))"""


def rows_for(page, master_id):
    page.goto(f"{BASE}/devices/spareParts?searchInput=&pageSize=10&pageIndex=0&"
              f"sortValue=-group&manufacturer=&sparePartGroup=&"
              f"masterDevice={master_id}&storage=&minimumStock=",
              wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(7000)
    return page.evaluate(ROWS_JS)["rows"]


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        groups = api(page, "/api/equipmentGroups")["json"] or []
        sp = api(page, "/api/spareParts")["json"] or []
        target = (sp[0].get("equipmentGroup") or {}) if sp else {}
        gid = target.get("_id")
        gname = (target.get("name") or {}).get("en")

        masters = [g for g in groups
                   if g.get("class") in ("water", "air") and not g.get("archived")]
        m1, m2 = masters[0], masters[1]
        n1 = (m1.get("name") or {}).get("en")
        n2 = (m2.get("name") or {}).get("en")
        original = target.get("sparePartMasterDevices") or []

        print("=== GAP 2: several master equipment groups on one spare part group ===")
        print(f"spare part group : {gname} ({gid})")
        print(f"attaching TWO   : '{n1}' + '{n2}'")

        up = api(page, "/api/equipmentGroup", "PUT",
                 {**target, "sparePartMasterDevices": [m1["_id"], m2["_id"]]})
        print("PUT ->", up["status"])

        try:
            r1 = rows_for(page, m1["_id"])
            r2 = rows_for(page, m2["_id"])
            print(f"   filter by '{n1}': {len(r1)} row(s) -> "
                  f"{[r[0] for r in r1][:3]}")
            print(f"   filter by '{n2}': {len(r2)} row(s) -> "
                  f"{[r[0] for r in r2][:3]}")

            # a master group NOT attached must not match
            other = next(g for g in masters
                         if g["_id"] not in (m1["_id"], m2["_id"]))
            r3 = rows_for(page, other["_id"])
            print(f"   control, unattached '{(other.get('name') or {}).get('en')}'"
                  f": {len(r3)} row(s)")

            print("\n=== GAP 1: the SECOND filter location, Admin -> Product Groups ===")
            for route in ("/admin/equipments?navItem=sparePart",
                          "/admin/equipments?navItem=spareParts"):
                page.goto(BASE + route, wait_until="domcontentloaded", timeout=40000)
                page.wait_for_timeout(7000)
                filters = page.evaluate(FILTER_JS)
                rows = page.evaluate(ROWS_JS)["rows"]
                print(f"   {route}")
                print(f"      url now : {page.url}")
                print(f"      filters : {filters}")
                print(f"      rows    : {len(rows)}")
                if rows:
                    page.screenshot(path=str(OUT / "admin_sparepart_groups.jpeg"),
                                    quality=70, type="jpeg", full_page=True)
                    break
        finally:
            rev = api(page, "/api/equipmentGroup", "PUT",
                      {**target, "sparePartMasterDevices": original})
            print("\nreverted ->", rev["status"])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
