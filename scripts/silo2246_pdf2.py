"""SILO-2246 RETEST, PDF side: capture real PDFs across EUR tenants + SET control.

The PDF control is the `print` mat-icon, not a button labelled PDF. That is why
the earlier selector matched nothing on all four tenants.

The PDF is built client-side by jsPDF and wrapped in a File, so hook the File
constructor and read the blob back out.

The ticket's ORIGINAL scope was PDF-only, so the PDF must still be German for
EUR tenants and Swiss for SET.

Read-only.
"""
import base64
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
OUT.mkdir(parents=True, exist_ok=True)

HOOK = """() => {
  window.__pdfs = [];
  const OrigFile = window.File;
  window.File = function(parts, name, opts) {
    try {
      const blob = new Blob(parts, opts || {});
      const fr = new FileReader();
      fr.onload = () => window.__pdfs.push({name: name, data: fr.result});
      fr.readAsDataURL(blob);
    } catch (e) {}
    return new OrigFile(parts, name, opts);
  };
  window.File.prototype = OrigFile.prototype;
  const OrigBlob = window.Blob;
  return true;
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("HKU", "EBR", "E4R", "SUD", "SET"):
            switch_tenant(page, tenant)
            projects = api(page, "/api/projects?limit=40")["json"] or []
            if isinstance(projects, dict):
                projects = projects.get("data") or projects.get("projects") or []

            got = False
            for pr in projects[:14]:
                pid = pr.get("_id")
                props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
                if not props:
                    continue
                page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                          wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(8000)
                if "navItem=proposal" not in page.url:
                    continue
                page.evaluate(HOOK)

                icon = page.locator("mat-icon:text-is('print')").first
                if not icon.count():
                    continue
                icon.click(force=True)
                page.wait_for_timeout(11000)
                n = page.evaluate("() => (window.__pdfs||[]).length")
                if not n:
                    continue
                data = page.evaluate(
                    "() => window.__pdfs[window.__pdfs.length-1].data")
                raw = base64.b64decode(data.split(",", 1)[1])
                f = OUT / f"pdf_{tenant}.pdf"
                f.write_bytes(raw)
                print(f"{tenant}: captured {len(raw)} bytes -> {f.name} "
                      f"(project {pid})")
                got = True
                break
            if not got:
                print(f"{tenant}: no PDF captured")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
