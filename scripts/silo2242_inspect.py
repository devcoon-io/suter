"""SILO-2242 verification: does a manual invoice change take effect, and does a
manual FULL DELETE take effect?

Supposed to be (SUP-512 + Roman's comment 48268): a manual change made on the
invoice must apply, including removing every position ("manual full delete").

READ ONLY on Abacus. This opens the manual change dialog and reads what the
screen offers, and reads the stored billing copy. It never presses Complete, so
nothing is submitted to Abacus.

The mechanism, from the deployed build:
  isSectionReplaced(s) = !!s?.records && !s.applied
  getReplacedAmount(r, billed) = r === null ? null : r + billed
Before the fix these were `records?.length` and `if (!replaced) return null`, so
an EMPTY records array (delete everything) and a manual value of 0 were both
treated as "no change" and silently dropped.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)


def open_invoicing(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}", wait_until="domcontentloaded",
              timeout=40000)
    page.wait_for_timeout(7000)
    page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
    page.wait_for_timeout(8000)


def read_table(page):
    return page.evaluate(
        """() => {
          const host = document.querySelector('app-project-invoice-billing')
                    || document.querySelector('[class*=billing]');
          if (!host) return {error: 'no billing host'};
          const rows = [...host.querySelectorAll('tr')].map(
            tr => [...tr.querySelectorAll('th,td')]
                    .map(c => (c.innerText||'').trim()).filter(Boolean));
          const btns = [...host.querySelectorAll('button')]
            .map(b => (b.innerText||'').trim()).filter(Boolean);
          return {error: null, rows: rows.filter(r => r.length), buttons: [...new Set(btns)]};
        }"""
    )


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        pr = api(page, "/api/projects")
        actives = [x for x in (pr["json"] or []) if x.get("state") == "active"]

        for proj in actives[:4]:
            pid = proj["_id"]
            print(f"\n===== {proj.get('number')} {str(proj.get('name'))[:38]} {pid}")

            bill = api(page, f"/api/billingByProject?id={pid}&date=2026-09-01")
            b = bill["json"]
            if isinstance(b, dict):
                print("  billing keys:", sorted(b.keys())[:14])
                for sect in ("equipments", "energy", "work"):
                    v = b.get(sect)
                    if isinstance(v, list):
                        print(f"    {sect:11s} {len(v)} rows")

            # the stored manual change record
            for route in (f"/api/billingCopyByProject?id={pid}",
                          f"/api/billingCopy?id={pid}",
                          f"/api/manualBillingCopy?id={pid}"):
                r = api(page, route)
                if r["status"] == 200 and r["json"]:
                    print(f"  {route.split('?')[0]} -> "
                          f"{json.dumps(r['json'])[:300]}")

            open_invoicing(page, pid)
            t = read_table(page)
            if t.get("error"):
                print("  table:", t["error"])
            else:
                print("  buttons:", t["buttons"][:12])
                for row in t["rows"][:10]:
                    print("    ", row)
            page.screenshot(path=str(OUT / f"tab_{pid[:8]}.jpeg"),
                            quality=60, type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
