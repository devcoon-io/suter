"""SILO-2246 CORRECTED scope: prove non-money numbers convert too.

Requirement (Roman, verbal from Simon): German format EVERYWHERE on EUR tenants,
not money only. So hours / kWh / days MUST render German.

The Time Sheet tab carries hours. Click it (URL navigation gets rewritten) on an
EUR tenant and on the CHF control, and compare.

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

SWISS_THOUS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")
GERMAN_THOUS = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")
COMMA_DEC = re.compile(r"\b\d+,\d{2}\b")
DOT_DEC = re.compile(r"\b\d+\.\d{2}\b")


def read_timesheet(page, tenant, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}",
              wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(8000)
    tab = page.locator("text='Time Sheet'").first
    if not tab.count():
        return None
    tab.click(force=True)
    page.wait_for_timeout(9000)
    txt = page.evaluate("() => document.body.innerText")
    page.screenshot(path=str(OUT / f"timesheet_{tenant}.jpeg"), quality=72,
                    type="jpeg", full_page=True)
    return {
        "url": page.url,
        "swiss_thousands": SWISS_THOUS.findall(txt)[:6],
        "german_thousands": GERMAN_THOUS.findall(txt)[:6],
        "comma_dec": COMMA_DEC.findall(txt)[:14],
        "dot_dec": DOT_DEC.findall(txt)[:14],
    }


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("HKU", "EBR", "SET"):
            switch_tenant(page, tenant)
            projects = api(page, "/api/projects?limit=40")["json"] or []
            if isinstance(projects, dict):
                projects = projects.get("data") or projects.get("projects") or []
            print(f"\n########## {tenant} ##########")
            found = False
            for pr in projects[:8]:
                r = read_timesheet(page, tenant, pr.get("_id"))
                if not r:
                    continue
                if r["comma_dec"] or r["dot_dec"]:
                    print(f"   project {pr.get('_id')}")
                    print(f"      comma decimals (German): {r['comma_dec']}")
                    print(f"      dot decimals   (Swiss) : {r['dot_dec']}")
                    print(f"      german thousands       : {r['german_thousands']}")
                    print(f"      swiss thousands        : {r['swiss_thousands']}")
                    found = True
                    break
            if not found:
                print("   no decimal values on any Time Sheet")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
