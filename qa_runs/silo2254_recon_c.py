"""SILO-2254 recon C: which devices are REACHABLE in the UI, per cost unit and usage.

The API shows 33 devices under Warm Air / Building but the UI offers 18, and
Facade / Event render no device select at all. The step-one template gates it on
    *ngIf="getSubTemplates(i)?.length > 0"
so the component filters sub-templates (by profit centre / office) before
showing them. Analysing raw /api/costUnits therefore over-reports what a user
can actually pick, and picking an unreachable device reads as a broken control.

This walks every cost unit x usage on HKU and records the real option list, so
the verification can choose a genuinely reachable discriminating pair.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant

OUT = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2254")
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://st.sutertechnologies.com"


def dump_options(page):
    return page.evaluate("""() => [...document.querySelectorAll('mat-option')]
        .map((o,i) => ({i, text:(o.innerText||'').trim(),
                        disabled:o.classList.contains('mat-option-disabled')}))""")


def clear_backdrops(page):
    for _ in range(4):
        if not page.locator("div.cdk-overlay-backdrop").count():
            return
        page.keyboard.press("Escape")
        page.wait_for_timeout(350)


def pick(page, label):
    for o in dump_options(page):
        if o["text"].strip() == label and not o["disabled"]:
            page.locator("mat-option").nth(o["i"]).click(force=True)
            return True
    return False


def main():
    found = {}
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True)
        try:
            login(page, "super_user")
            switch_tenant(page, "HKU")

            page.goto(f"{BASE}/projects/offerRequest", wait_until="domcontentloaded")
            page.wait_for_timeout(7000)
            clear_backdrops(page)
            page.locator("mat-select[formcontrolname='costUnitAbacus']").click(force=True)
            page.wait_for_timeout(1300)
            cost_units = [o["text"] for o in dump_options(page) if not o["disabled"]]
            page.keyboard.press("Escape")
            print("cost units:", cost_units)

            for cu in cost_units:
                found[cu] = {}
                page.goto(f"{BASE}/projects/offerRequest",
                          wait_until="domcontentloaded")
                page.wait_for_timeout(6500)
                clear_backdrops(page)
                page.locator("mat-select[formcontrolname='costUnitAbacus']").click(force=True)
                page.wait_for_timeout(1200)
                if not pick(page, cu):
                    print(f"  !! could not pick cost unit {cu}")
                    continue
                page.wait_for_timeout(2500)

                if not page.locator("mat-select[formcontrolname='mainTemplate']").count():
                    print(f"\n{cu}: no usage select (dehum-style cost unit)")
                    found[cu]["_no_usage_select"] = True
                    continue

                clear_backdrops(page)
                page.locator("mat-select[formcontrolname='mainTemplate']").first.click(force=True)
                page.wait_for_timeout(1200)
                usages = [o["text"] for o in dump_options(page) if not o["disabled"]]
                page.keyboard.press("Escape")
                page.wait_for_timeout(500)
                print(f"\n{cu}: usages {usages}")

                for usage in usages:
                    page.goto(f"{BASE}/projects/offerRequest",
                              wait_until="domcontentloaded")
                    page.wait_for_timeout(6500)
                    clear_backdrops(page)
                    page.locator("mat-select[formcontrolname='costUnitAbacus']").click(force=True)
                    page.wait_for_timeout(1200)
                    pick(page, cu)
                    page.wait_for_timeout(2300)
                    clear_backdrops(page)
                    page.locator("mat-select[formcontrolname='mainTemplate']").first.click(force=True)
                    page.wait_for_timeout(1200)
                    pick(page, usage)
                    page.wait_for_timeout(3200)

                    n = page.locator("mat-select[formcontrolname='subTemplate']").count()
                    if not n:
                        found[cu][usage] = []
                        print(f"    {usage:<28} -> NO device select")
                        continue
                    clear_backdrops(page)
                    page.locator("mat-select[formcontrolname='subTemplate']").first.click(force=True)
                    page.wait_for_timeout(1400)
                    devs = [(o["text"], o["disabled"]) for o in dump_options(page)]
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(400)
                    found[cu][usage] = devs
                    print(f"    {usage:<28} -> {len(devs)} devices: "
                          f"{[d[0] for d in devs][:12]}")

            (OUT / "reachable_devices.json").write_text(
                json.dumps(found, indent=2, ensure_ascii=False))
            print("\nwrote reachable_devices.json")
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
