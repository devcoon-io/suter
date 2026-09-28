"""SILO-2242: open the Invoicing tab by clicking it and inspect the billing table.

READ ONLY. Reads figures and any pending manual change (billing copy). Never
clicks Complete, so nothing is submitted to Abacus.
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

calls = []


def open_invoicing(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}", wait_until="domcontentloaded",
              timeout=40000)
    page.wait_for_timeout(7000)
    tab = page.locator("a:has-text('Invoicing'), div:has-text('Invoicing')").first
    for sel in ("a[mat-tab-link]:has-text('Invoicing')",
                "a:text-is('Invoicing')",
                "*:text-is('Invoicing')"):
        loc = page.locator(sel).first
        try:
            loc.wait_for(state="visible", timeout=4000)
            loc.click(force=True)
            page.wait_for_timeout(8000)
            return sel
        except Exception:
            continue
    return None


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")
        page.on("request", lambda r: calls.append((r.method, r.url.split("/api/")[-1]))
                if "/api/" in r.url else None)

        pr = api(page, "/api/projects")
        actives = [x for x in (pr["json"] or []) if x.get("state") == "active"]

        for proj in actives[:3]:
            calls.clear()
            print(f"\n===== {proj.get('number')} {str(proj.get('name'))[:40]} "
                  f"{proj['_id']}")
            sel = open_invoicing(page, proj["_id"])
            print("  opened via:", sel)
            print("  url:", page.url)

            seen = set()
            for m, u in calls:
                k = (m, u.split("?")[0])
                if k not in seen and "lang" not in u:
                    seen.add(k)
                    print(f"     {m:5s} {u[:100]}")

            txt = page.evaluate("() => document.body.innerText")
            interesting = [l.strip() for l in txt.split("\n")
                           if any(w in l for w in ("Total", "Equipment", "Work",
                                                   "Energy", "Invoice", "CHF"))]
            print("  screen lines:", interesting[:14])
            page.screenshot(path=str(OUT / f"inv_{proj['_id'][:8]}.jpeg"),
                            quality=60, type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
