"""SILO-2242: open a billing SECTION (Service / Rental Equipment / Energy) where
the manual change is actually made, and inspect its rows and controls.

READ ONLY. Nothing is saved, nothing is completed, nothing reaches Abacus.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)

PID = "6a77941585462a8a490a5044"   # SET active, Service billed 1'000.00

PANE_JS = """() => {
  const main = document.querySelector('app-project-invoice') || document.body;
  const rows = [...main.querySelectorAll('tr')].map(
    tr => [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim())
           .filter(Boolean)).filter(r => r.length);
  const btns = [...main.querySelectorAll('button')]
      .map(b => (b.innerText||'').trim() ||
                (b.querySelector('mat-icon')||{}).textContent || '')
      .map(s => s.trim()).filter(Boolean);
  const inputs = [...main.querySelectorAll('input')].map(i => ({
      fc: i.getAttribute('formcontrolname')||'', type: i.type,
      val: (i.value||'').slice(0,24)}));
  const checks = [...main.querySelectorAll('mat-checkbox')].map(c => ({
      label: (c.innerText||'').trim().slice(0,30),
      checked: (c.className||'').includes('checked')}));
  return {rows, buttons: [...new Set(btns)], inputs: inputs.slice(0,25),
          checks: checks.slice(0,12)};
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        page.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(7000)
        page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
        page.wait_for_timeout(8000)

        for section in ("Service", "Rental Equipment", "Energy"):
            # left sidebar entries under 'Billing'
            link = page.locator(f"*:text-is('{section}')").first
            try:
                link.wait_for(state="visible", timeout=6000)
                link.click(force=True)
                page.wait_for_timeout(6000)
            except Exception as e:
                print(f"\n=== {section}: could not open ({str(e)[:60]})")
                continue

            info = page.evaluate(PANE_JS)
            print(f"\n=== {section} === url={page.url.split('?')[-1]}")
            print("  buttons:", info["buttons"][:14])
            print("  inputs :", info["inputs"][:10])
            print("  checks :", info["checks"][:6])
            for r in info["rows"][:12]:
                print("    ", r)
            page.screenshot(path=str(OUT / f"sec_{section.replace(' ','_')}.jpeg"),
                            quality=62, type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
