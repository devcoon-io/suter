"""SILO-2246: capture ONE PDF on HKU, fast, using the known-good project.

The 5-tenant sweep ran 18 minutes without producing a file, so narrow it: one
tenant, one project already confirmed to open on navItem=proposal
(6a7b04f285fd8f0dc2d6448f), and the `print` mat-icon which is the real control.

The ticket's ORIGINAL scope was PDF-only, so the PDF must be German on HKU.
Earlier evidence already showed German in HKU PDFs on the PREVIOUS bundle
(Subtotal Service 1.270,00), so this confirms the new bundle did not regress it.
"""
import base64
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
OUT.mkdir(parents=True, exist_ok=True)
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


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        page.goto(f"{BASE}/projects/kanbanBoard/{PID}?navItem=proposal",
                  wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(9000)
        print("url:", page.url)
        page.evaluate(HOOK)

        icon = page.locator("mat-icon:text-is('print')").first
        print("print icon found:", icon.count() > 0)
        icon.click(force=True)
        page.wait_for_timeout(14000)

        n = page.evaluate("() => (window.__pdfs||[]).length")
        print("blobs captured:", n)
        if n:
            data = page.evaluate("() => window.__pdfs[window.__pdfs.length-1]")
            raw = base64.b64decode(data.split(",", 1)[1])
            f = OUT / "pdf_HKU.pdf"
            f.write_bytes(raw)
            print(f"saved {f} ({len(raw)} bytes)")
        else:
            page.screenshot(path=str(OUT / "pdf_attempt_HKU.jpeg"),
                            quality=70, type="jpeg", full_page=True)
            print("no blob; screenshot saved")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
