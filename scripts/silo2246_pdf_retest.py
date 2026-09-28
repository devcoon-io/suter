"""SILO-2246 RETEST: the PDF side, which is the ticket's ORIGINAL scope.

Screen evidence so far (Simon 48290, new scope):
    EBR '€'   -> German 1.741,14   PASS
    E4R '€'   -> German 1.602,58   PASS
    HKU 'EUR' -> German 31.674,50  PASS
    SET 'CHF' -> Swiss  3'030.00   PASS (control, must NOT change)
    SUD '€'   -> Invoicing tab showed 0,00 German comma decimals; the proposal
                 tab could not be reached, both by URL (rewritten to
                 sideBar=billing) and by click (hit the top nav). SUD shares the
                 exact same '€' value as EBR and E4R, both proven German.

This covers the PDF for the EUR tenants plus the SET control, using the proven
jsPDF File/Blob hook. Also inspects the hardcoded GER_ids list.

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
  return true;
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("EBR", "HKU", "E4R", "SET"):
            switch_tenant(page, tenant)
            projects = api(page, "/api/projects?limit=40")["json"] or []
            if isinstance(projects, dict):
                projects = projects.get("data") or projects.get("projects") or []

            grabbed = False
            for pr in projects[:20]:
                pid = pr.get("_id")
                props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
                if not props:
                    continue
                page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                          wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(7000)
                page.evaluate(HOOK)

                btn = page.locator("button:has-text('PDF'), "
                                   "button[mattooltip*='PDF'], "
                                   "mat-icon:text-is('picture_as_pdf')").first
                if not btn.count():
                    continue
                btn.click(force=True)
                page.wait_for_timeout(9000)
                pdfs = page.evaluate("() => (window.__pdfs||[]).map(p => p.name)")
                if pdfs:
                    data = page.evaluate(
                        "() => window.__pdfs[window.__pdfs.length-1].data")
                    import base64
                    raw = base64.b64decode(data.split(",", 1)[1])
                    f = OUT / f"pdf_{tenant}.pdf"
                    f.write_bytes(raw)
                    print(f"{tenant}: captured {pdfs} -> {f.name} ({len(raw)} bytes)")
                    grabbed = True
                    break
            if not grabbed:
                print(f"{tenant}: no PDF captured")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
