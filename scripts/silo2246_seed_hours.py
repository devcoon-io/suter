"""SILO-2246 "Money only": seed a >1000 non-money value and read it on screen.

The EUR tenants have no 4-digit hours/kWh anywhere, so the thousands separator
never appears and the defect cannot be seen on existing data. That is a data
gap, not a pass (soul.md section 4).

Create the condition: raise an equipment operating-hours reading above 1000 on
an EUR tenant, then read the rendered value. Prediction from the deployed pipe:
    1234.5 hours renders 1.234,50 on EUR   (German, WRONG per "Money only")
                          1'234.50 on CHF   (Swiss)

Writes to staging and reverts.
"""
import json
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
        switch_tenant(page, "HKU")

        # heaters carry operating hours; find one and inspect its shape
        heaters = api(page, "/api/heaters?limit=20")["json"] or []
        if isinstance(heaters, dict):
            heaters = heaters.get("data") or heaters.get("heaters") or []
        print(f"HKU heaters: {len(heaters)}")
        if not heaters:
            print("no heaters on HKU")
            ctx.close(); browser.close(); return

        h = heaters[0]
        print("keys:", [k for k in h.keys()][:24])
        for k in ("hours", "hoursRefresh", "initialLog", "finalLog",
                  "duractionHours", "serialNumber", "_id"):
            if k in h:
                v = h[k]
                print(f"   {k}: {json.dumps(v)[:120] if isinstance(v,(dict,list)) else v}")

        # the equipment list screen renders hours through numberSeparator
        page.goto(f"{BASE}/devices/heaters", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(8000)
        txt = page.evaluate("() => document.body.innerText")
        print("\nheater list, sample numbers:",
              re.findall(r"\d[\d'.,]{2,12}", txt)[:20])
        page.screenshot(path=str(OUT / "hku_heaters.jpeg"), quality=70,
                        type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
