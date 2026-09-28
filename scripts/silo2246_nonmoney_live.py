"""SILO-2246 "Money only": find a REAL non-money 4-digit value on an EUR tenant.

The ported pipe shows hours/kWh/litres get German separators on EUR tenants,
but that is my reproduction, not the app. Per soul.md a screenshot outranks a
selector, and a live screen outranks a port.

The strongest live surface is the project Energy consumption / Time Sheet tab,
where hours and kWh render through the same pipe. Find an EUR-tenant project
whose logs carry a value over 1000 and read the rendered text.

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


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("EBR", "HKU", "SUD", "E4R"):
            switch_tenant(page, tenant)
            projects = api(page, "/api/projects?limit=60")["json"] or []
            if isinstance(projects, dict):
                projects = projects.get("data") or projects.get("projects") or []
            print(f"\n########## {tenant}: {len(projects)} projects ##########")

            hit = False
            for pr in projects[:12]:
                pid = pr.get("_id")
                for nav, label in (("energyConsumption", "Energy consumption"),
                                   ("timeSheet", "Time Sheet")):
                    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem={nav}",
                              wait_until="domcontentloaded", timeout=40000)
                    page.wait_for_timeout(6500)
                    text = page.evaluate("() => document.body.innerText")
                    sw, de = SWISS.findall(text), GERMAN.findall(text)
                    if sw or de:
                        print(f"   project {pid} / {label}")
                        print(f"      Swiss  : {len(sw)} -> {sw[:6]}")
                        print(f"      German : {len(de)} -> {de[:6]}")
                        page.screenshot(
                            path=str(OUT / f"nonmoney_{tenant}_{nav}.jpeg"),
                            quality=72, type="jpeg", full_page=True)
                        hit = True
                        break
                if hit:
                    break
            if not hit:
                print("   no 4-digit values found on energy/timesheet screens")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
