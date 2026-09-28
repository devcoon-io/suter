"""SILO-2246: the "Money only" constraint (Simon comment 48289).

The screen pipe `numberSeparator` has 275 call sites, and they are NOT all money.
Static analysis of what gets piped through it:

    22  e.price                 money
     9  e.totalNet              money
     7  e.totalPrice            money
     6  finalLog.hours          NOT money
     6  intermediateLog.hours   NOT money
     4  e.duractionHours        NOT money
     3  e.hours                 NOT money
     3  finalLog.energyWH       NOT money
     2  e.totalDuractionKWh     NOT money
     2  e.days                  NOT money
     1  energySourceLog.liters  NOT money

Simon said "Money only". The pipe now converts to German for EUR tenants at
EVERY call site, so hours, kWh, litres and days change format too. On an EUR
tenant a 1234.5 hour reading becomes 1.234,50 instead of 1'234.50.

This proves it on screen with a real hours value over 1000, which is the
distinguishing case (below 1000 there is no thousands separator to see).

Read-only: reads existing logbook / energy screens rather than writing.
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


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("EBR", "HKU"):
            switch_tenant(page, tenant)
            print(f"\n########## {tenant} ##########")

            # equipment list carries operating hours and kWh
            for route, label in (("/devices/heaters", "Heaters (hours / kWh)"),
                                 ("/statistics/energy", "Energy statistics")):
                page.goto(BASE + route, wait_until="domcontentloaded",
                          timeout=40000)
                page.wait_for_timeout(8000)
                text = page.evaluate("() => document.body.innerText")
                sw, de = SWISS.findall(text), GERMAN.findall(text)
                print(f"\n  {label} ({route}) -> {page.url}")
                print(f"     Swiss  : {len(sw)} -> {sw[:6]}")
                print(f"     German : {len(de)} -> {de[:6]}")
                if de or sw:
                    page.screenshot(
                        path=str(OUT / f"nonmoney_{tenant}_{label.split()[0]}.jpeg"),
                        quality=70, type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
