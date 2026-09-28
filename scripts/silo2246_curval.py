"""SILO-2246: what does currencyService.value actually hold at runtime?

The €-glyph theory is REFUTED: EBR stores '€' in /api/company yet renders
German 1.741,14 on screen. So currencyService.value is NOT the raw company
field. Something normalises it, and I need to know what, because that decides
whether SUD and E4R (also '€', both skipped for lack of data) are safe.

Reading the minified bundle for the assignment found nothing, so ask the live
running app instead: reach into the Angular injector and print the actual value.

Read-only.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

# Pull the value straight out of the rendered app: the numberSeparator pipe
# branches on it, so feed a known number through the DOM and infer, and also
# try to read any global currency state the app exposes.
PROBE_JS = r"""() => {
  const out = {localStorage: {}, guess: null};
  for (const k of Object.keys(localStorage)) {
    if (/curr/i.test(k)) out.localStorage[k] = localStorage.getItem(k);
  }
  // Angular 14: grab the root component's injector via ng.getComponent
  try {
    const root = document.querySelector('app-root');
    if (window.ng && root) {
      const ctx = window.ng.getComponent(root);
      out.hasNg = true;
      out.ctxKeys = ctx ? Object.keys(ctx).slice(0, 40) : null;
    }
  } catch (e) { out.ngError = String(e); }
  return out;
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for t in ("EBR", "SUD", "E4R", "HKU", "SET", "HAG"):
            switch_tenant(page, t)
            comp = api(page, "/api/company")["json"]
            if isinstance(comp, list):
                comp = comp[0] if comp else {}
            stored = (comp or {}).get("currency")

            page.goto(f"{BASE}/devices/sales", wait_until="domcontentloaded",
                      timeout=40000)
            page.wait_for_timeout(6000)
            probe = page.evaluate(PROBE_JS)
            print(f"\n=== {t} ===")
            print(f"   /api/company currency : {stored!r}")
            print(f"   localStorage currency : {probe.get('localStorage')}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
