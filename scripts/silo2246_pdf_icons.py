"""SILO-2246: capture the OFFER pdf on HKU.

The `print` mat-icon I clicked is tooltipped "Print Confirmation" and there is a
ROW of icons (document / printer pairs, plus a cloud upload). Enumerate them by
tooltip and click the offer one, capturing via the File hook.
"""
import base64
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
PID = "6a7b04f285fd8f0dc2d6448f"

HOOK = """() => {
  window.__pdfs = [];
  const OrigFile = window.File;
  window.File = function(parts, name, opts) {
    try {
      const blob = new Blob(parts, opts || {});
      const fr = new FileReader();
      fr.onload = () => window.__pdfs.push(fr.result);
      fr.readAsDataURL(blob);
    } catch (e) {}
    return new OrigFile(parts, name, opts);
  };
  window.File.prototype = OrigFile.prototype;
  return true;
}"""

LIST_ICONS = """() => [...document.querySelectorAll('mat-icon')].map((el, i) => {
  const p = el.closest('button') || el.parentElement;
  return {i, text: (el.innerText||'').trim(),
          tip: (p && (p.getAttribute('mattooltip') || p.getAttribute('aria-label'))) || '',
          own: el.getAttribute('mattooltip') || ''};
}).filter(o => /print|picture|description|file|cloud|pdf/i.test(o.text + o.tip + o.own))"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")
        page.goto(f"{BASE}/projects/kanbanBoard/{PID}?navItem=proposal",
                  wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(9000)

        icons = page.evaluate(LIST_ICONS)
        print("candidate icons:")
        for o in icons:
            print("   ", o)

        page.evaluate(HOOK)
        # click every candidate until a blob appears
        for o in icons:
            el = page.locator("mat-icon").nth(o["i"])
            try:
                el.click(force=True)
            except Exception as e:
                print("   click failed", o["i"], e)
                continue
            page.wait_for_timeout(9000)
            n = page.evaluate("() => (window.__pdfs||[]).length")
            print(f"   clicked idx {o['i']} ({o['text']}/{o['tip']}) -> blobs={n}")
            if n:
                data = page.evaluate("() => window.__pdfs[window.__pdfs.length-1]")
                raw = base64.b64decode(data.split(",", 1)[1])
                f = OUT / f"pdf_HKU_{o['i']}.pdf"
                f.write_bytes(raw)
                print(f"   SAVED {f.name} ({len(raw)} bytes)")
                break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
