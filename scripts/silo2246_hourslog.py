"""SILO-2246 "Money only": the heaterHoursLog screen is where non-money values
render through numberSeparator.

Translate keys around the piped `finalLog.hours` call site:
    heaterHoursLog.initialHours  .finalHours  .totalHours
    heaterHoursLog.kWh  .totalKWh  .totalDays  .oH  .hoursBDay

None of those are money. All go through the same pipe that now swaps separators
for EUR tenants. Find that screen and read it on an EUR tenant vs SET.

Read-only.
"""
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
OUT.mkdir(parents=True, exist_ok=True)

SWISS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")

ROUTES = [
    "/statistics/heaterHoursLog",
    "/statistics/heaterHours",
    "/reports/heaterHoursLog",
    "/statistics",
]


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("HKU", "SET"):
            switch_tenant(page, tenant)
            print(f"\n########## {tenant} ##########")
            for route in ROUTES:
                page.goto(BASE + route, wait_until="domcontentloaded",
                          timeout=40000)
                page.wait_for_timeout(7000)
                txt = page.evaluate("() => document.body.innerText")
                has_marker = any(w in txt for w in
                                 ("Total Hours", "Betriebsstunden", "kWh",
                                  "Total Days", "oH"))
                sw, de = SWISS.findall(txt), GERMAN.findall(txt)
                print(f"  {route} -> {page.url}")
                print(f"     hours/kWh markers: {has_marker}  "
                      f"Swiss={len(sw)} German={len(de)}")
                if sw or de:
                    print(f"     Swiss : {sw[:6]}")
                    print(f"     German: {de[:6]}")
                    page.screenshot(
                        path=str(OUT / f"hourslog_{tenant}.jpeg"),
                        quality=72, type="jpeg", full_page=True)
                    break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
