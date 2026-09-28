"""SILO-2082 REFUTATION: is the Master Devices filter actually filtering?

Alarming control result: with the spare part group attached to WZ 40 + HZ105,
filtering by an UNATTACHED master group (S 50) still returned 1 row. If the
filter worked, that must be 0.

Two competing explanations:
  (a) the filter is broken and ignores masterDevice entirely, or
  (b) the URL query param is not what drives the control; the component reads
      its own state and my URL-driven runs were never filtering at all, so
      "2 rows -> 1" earlier was caused by something else (e.g. pageSize,
      sortValue, or a stale row count).

(b) would mean my earlier PASS was evidence of nothing. Either way my verdict
was unsafe. This distinguishes them: drive the REAL mat-select control in the
UI rather than the URL, and compare row counts.

Reverts everything.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2082"

ROWS_JS = """() => {
  const t = document.querySelector('table');
  if (!t) return [];
  return [...t.querySelectorAll('tbody tr')].map(
    tr => [...tr.querySelectorAll('td')].map(c => (c.innerText||'').trim()));
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        groups = api(page, "/api/equipmentGroups")["json"] or []
        sp = api(page, "/api/spareParts")["json"] or []
        target = (sp[0].get("equipmentGroup") or {})
        original = target.get("sparePartMasterDevices") or []
        masters = [g for g in groups
                   if g.get("class") in ("water", "air") and not g.get("archived")]
        m1 = masters[0]
        n1 = (m1.get("name") or {}).get("en")

        print("spare parts on SET:")
        for s in sp:
            eg = s.get("equipmentGroup") or {}
            print(f"   {s.get('description')} -> group "
                  f"{(eg.get('name') or {}).get('en')} ({eg.get('_id')})")

        api(page, "/api/equipmentGroup", "PUT",
            {**target, "sparePartMasterDevices": [m1["_id"]]})
        print(f"\nattached only '{n1}' to '{(target.get('name') or {}).get('en')}'")

        try:
            page.goto(f"{BASE}/devices/spareParts", wait_until="domcontentloaded",
                      timeout=40000)
            page.wait_for_timeout(8000)
            base = page.evaluate(ROWS_JS)
            print(f"\nUNFILTERED rows: {len(base)} -> {[r[0] for r in base]}")

            sel = page.locator("mat-select[formcontrolname='masterDevice']")
            sel.click(force=True)
            page.wait_for_timeout(2500)
            opts = page.evaluate(
                """() => [...document.querySelectorAll('mat-option')]
                     .map(o => (o.innerText||'').trim())""")
            print(f"\nMaster Devices dropdown: {len(opts)} option(s)")
            print("   first 8:", opts[:8])

            # pick the attached one from the real dropdown
            if n1 in opts:
                page.locator("mat-option", has_text=n1).first.click(force=True)
                page.wait_for_timeout(7000)
                after = page.evaluate(ROWS_JS)
                print(f"\nafter selecting '{n1}' in the REAL control: "
                      f"{len(after)} row(s) -> {[r[0] for r in after]}")
                print("   url:", page.url)
                page.screenshot(path=str(OUT / "real_control_filter.jpeg"),
                                quality=70, type="jpeg", full_page=True)
            else:
                print(f"\n'{n1}' NOT in the dropdown. Options are the master "
                      f"equipment groups that some spare part group references.")
        finally:
            api(page, "/api/equipmentGroup", "PUT",
                {**target, "sparePartMasterDevices": original})
            print("\nreverted.")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
