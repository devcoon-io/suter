"""SILO-2246 DECISIVE TEST: does a NON-MONEY value get the German separator?

Requirement after Roman's correction: "it's not money only, it everywhere
should be." So on an EUR tenant every number converts, not just money.

The HKU proposal table is:
    Qty | Unit | Description | Days | EUR / Unit | Discount | Amount
Money is already proven German (1,80 / 55,80 / 102,92 / 110,84 / VAT 7,70%).
The Days column currently reads 31, a 2-digit number, so it CANNOT show a
thousands separator either way. That column is the honest test of "everywhere".

`e.days` is piped through numberSeparator (2 call sites), so the prediction is
that Days over 1000 renders 1.234,00 German on HKU and 1'234.00 Swiss on SET.

Days comes from the equipment's rental period, so widen the date range on the
proposal object to produce a 4-digit day count, read the screen, then restore.

Writes to staging and reverts. Records video and screenshots.
"""
import json
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
VID = OUT / "video"
PID = "6a7b04f285fd8f0dc2d6448f"


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=90)
        try:
            login(page)
            switch_tenant(page, "HKU")
            props = api(page, f"/api/proposalsByProject?id={PID}")["json"] or []
            prop = props[0]

            obj = (prop.get("objects") or [{}])[0]
            print("object keys:", list(obj.keys()))
            print("  startDate:", obj.get("startDate"))
            print("  endDate  :", obj.get("endDate"))

            eqs = obj.get("equipments") or []
            print(f"\n{len(eqs)} equipments; first one:")
            e0 = eqs[0]
            for k, v in e0.items():
                if not isinstance(v, (dict, list)):
                    print(f"    {k}: {v}")
            # look for the day-count field
            for k in ("days", "remainder", "quantity", "amount", "duration"):
                if k in e0:
                    print(f"  >> {k} = {e0[k]}")

            original_end = obj.get("endDate")
            print(f"\nwidening endDate {original_end} -> 2030-01-01 to push Days over 1000")
            obj["endDate"] = "2030-01-01T00:00:00.000Z"
            for e in eqs:
                if "days" in e:
                    print(f"   equipment days was {e['days']}")
            print("PUT ->", api(page, "/api/proposal", "PUT", prop)["status"])

            try:
                page.goto("about:blank", wait_until="domcontentloaded")
                page.wait_for_timeout(900)
                page.goto(f"{BASE}/projects/kanbanBoard/{PID}?navItem=proposal",
                          wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(10000)
                page.evaluate("""() => {
                  const t = document.querySelector('table');
                  if (t) t.scrollIntoView({block:'center'});
                }""")
                page.wait_for_timeout(2000)
                page.screenshot(path=str(OUT / "days_HKU.jpeg"), quality=80,
                                type="jpeg", full_page=True)
                rows = page.evaluate(
                    """() => [...document.querySelectorAll('table tbody tr')]
                         .slice(0,10)
                         .map(tr => [...tr.querySelectorAll('td')]
                            .map(c => (c.innerText||'').trim().slice(0,28)))""")
                for r in rows:
                    print("   ", r)
            finally:
                obj["endDate"] = original_end
                print("restored ->",
                      api(page, "/api/proposal", "PUT", prop)["status"])
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2246_days.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
