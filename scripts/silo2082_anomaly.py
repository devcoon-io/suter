"""SILO-2082: explain the control-case anomaly precisely.

The REAL mat-select works: 2 rows -> 1 (QA-SP-1), and the dropdown offers only
master groups that some spare part group actually references.

But driving the same filter via the URL with an UNATTACHED master (S 50) also
returned 1 row. I only printed the COUNT, not WHICH row, so I cannot tell
whether that was a leak or a different row. Both spare parts sit in different
groups, so "1 row" could be either.

This prints the row NAMES for each case, which distinguishes:
  · leak      -> S 50 returns QA-SP-1 (a part it must not match)
  · no-master -> S 50 returns QA-SP-2 (whose group has NO masters at all)

The second would mean: a spare part whose group declares no master devices is
treated as matching EVERY master filter. That is a real usability question
worth raising, but not the same defect as a broken filter.

Reverts everything.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

ROWS_JS = """() => {
  const t = document.querySelector('table');
  if (!t) return [];
  return [...t.querySelectorAll('tbody tr')].map(
    tr => (tr.querySelector('td')?.innerText || '').trim());
}"""


def rows_for(page, mid):
    page.goto(f"{BASE}/devices/spareParts?searchInput=&pageSize=10&pageIndex=0&"
              f"sortValue=-group&manufacturer=&sparePartGroup=&"
              f"masterDevice={mid}&storage=&minimumStock=",
              wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(7000)
    return page.evaluate(ROWS_JS)


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        groups = api(page, "/api/equipmentGroups")["json"] or []
        sp = api(page, "/api/spareParts")["json"] or []
        target = sp[0].get("equipmentGroup") or {}
        original = target.get("sparePartMasterDevices") or []
        masters = [g for g in groups
                   if g.get("class") in ("water", "air") and not g.get("archived")]
        m1 = masters[0]
        other = masters[2]
        n1 = (m1.get("name") or {}).get("en")
        no = (other.get("name") or {}).get("en")

        api(page, "/api/equipmentGroup", "PUT",
            {**target, "sparePartMasterDevices": [m1["_id"]]})
        print(f"attached ONLY '{n1}' to '{(target.get('name') or {}).get('en')}'")
        print("QA-SP-1 is in that group. QA-SP-2 is in 'G 200 - Miscellaneous',")
        print("which has NO sparePartMasterDevices.\n")

        try:
            print(f"filter by ATTACHED '{n1}'   -> {rows_for(page, m1['_id'])}")
            print(f"filter by UNATTACHED '{no}' -> {rows_for(page, other['_id'])}")
        finally:
            api(page, "/api/equipmentGroup", "PUT",
                {**target, "sparePartMasterDevices": original})
            print("\nreverted.")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
