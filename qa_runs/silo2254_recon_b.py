"""SILO-2254 recon B: why does the device (subTemplate) select not render for Facade?

The verification run picks Warm Air then a usage, and the device select appears
for 'Building' but times out for 'Facade'. Before calling anything missing, rule
out harness error: dump, for each usage, the mat-selects present, the step-one
text, and whether any offerRequest state survived in storage.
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

STATE_JS = r"""
(() => ({
  selects: [...document.querySelectorAll('mat-select')].map(s => ({
    name: s.getAttribute('formcontrolname'),
    value: (s.innerText||'').trim().slice(0,40),
    visible: !!(s.offsetParent || s.getClientRects().length),
  })),
  stepOneText: (document.querySelector('app-step-one')?.innerText || '')
      .replace(/\s+/g,' ').slice(0, 1200),
  localKeys: Object.keys(localStorage),
  sessionKeys: Object.keys(sessionStorage),
}))()
"""


def dump_options(page):
    return page.evaluate("""() => [...document.querySelectorAll('mat-option')]
        .map((o,i) => ({i, text:(o.innerText||'').trim(),
                        disabled:o.classList.contains('mat-option-disabled')}))""")


def clear_backdrops(page):
    for _ in range(3):
        if not page.locator("div.cdk-overlay-backdrop").count():
            return
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)


def pick(page, label):
    opts = dump_options(page)
    for o in opts:
        if o["text"].strip() == label and not o["disabled"]:
            page.locator("mat-option").nth(o["i"]).click(force=True)
            return True, opts
    return False, opts


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True)
        try:
            login(page, "super_user")
            switch_tenant(page, "HKU")

            for usage in ["Building", "Facade", "Event"]:
                print("=" * 84)
                print("USAGE:", usage)
                print("=" * 84)
                page.goto(f"{BASE}/projects/offerRequest",
                          wait_until="domcontentloaded")
                page.wait_for_timeout(7000)

                clear_backdrops(page)
                page.locator("mat-select[formcontrolname='costUnitAbacus']").click(force=True)
                page.wait_for_timeout(1300)
                ok, _ = pick(page, "Warm Air")
                print("  costUnit picked:", ok)
                page.wait_for_timeout(2500)

                clear_backdrops(page)
                page.locator("mat-select[formcontrolname='mainTemplate']").first.click(force=True)
                page.wait_for_timeout(1300)
                ok, opts = pick(page, usage)
                print("  usage picked:", ok, "| options were:",
                      [o["text"] for o in opts])
                page.wait_for_timeout(3500)

                st = page.evaluate(STATE_JS)
                print("  mat-selects now:")
                for s in st["selects"]:
                    print(f"      {str(s['name']):<20} vis={s['visible']!s:<5} "
                          f"value={s['value']!r}")
                sub_count = page.locator(
                    "mat-select[formcontrolname='subTemplate']").count()
                print("  subTemplate select count:", sub_count)
                if sub_count:
                    clear_backdrops(page)
                    page.locator("mat-select[formcontrolname='subTemplate']").first.click(force=True)
                    page.wait_for_timeout(1500)
                    opts = dump_options(page)
                    print("  device options:",
                          [(o["text"], "disabled" if o["disabled"] else "ok")
                           for o in opts])
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(500)
                print("  stepOne text:", st["stepOneText"][:420])
                page.screenshot(path=str(OUT / f"recon_usage_{usage}.jpeg"),
                                type="jpeg", quality=70, full_page=True)
                print("  localStorage keys:", st["localKeys"])
                print()
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
