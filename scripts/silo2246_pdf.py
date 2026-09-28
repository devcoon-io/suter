"""SILO-2246 verification: offer PDF number format per tenant currency.

Supposed to be (SUP-516): PDFs print 1'000.00 for CH tenants and 1.000,00 for
DE/AT tenants. Only the PDFs change; the on-screen UI keeps Swiss format.

Method. jsPDF is bundled (not on window), and the app turns the document into a
Blob via .output("blob") before wrapping it in a File. So instead of hooking
jsPDF we hook the File constructor and URL.createObjectURL, which every PDF path
passes through, and read the bytes back as base64. The proposal screen also has
a "print proposal" control, so we prefer that over the OwnCloud upload; every
network call to owncloud is aborted regardless, so nothing is ever written.

Gotchas encoded here:
  - Project detail route is /projects/kanbanBoard/<id>?navItem=proposal.
  - Tenant currency is stored inconsistently: 'EUR' on HKU but the '€' glyph on
    SUD/EBR/E4R. Both must normalise to the EUR branch. That is the risk point,
    so this script reports the raw stored value next to the observed format.
  - jsPDF is not reachable as window.jsPDF in this build.
"""
import base64
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246"
OUT.mkdir(parents=True, exist_ok=True)

HOOK = """() => {
  window.__pdfs = [];
  const toB64 = async (blob) => {
    const buf = await blob.arrayBuffer();
    let s = ''; const b = new Uint8Array(buf);
    for (let i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
    return btoa(s);
  };
  const OrigFile = window.File;
  window.File = new Proxy(OrigFile, {
    construct(t, args) {
      try {
        const parts = args[0] || [];
        for (const part of parts) {
          if (part instanceof Blob) {
            toB64(part).then(x => window.__pdfs.push({src: 'File', b64: x}));
          }
        }
      } catch (e) {}
      return new t(...args);
    }
  });
  const origCOU = URL.createObjectURL.bind(URL);
  URL.createObjectURL = (obj) => {
    try {
      if (obj instanceof Blob && (obj.type === 'application/pdf' || obj.size > 1000)) {
        toB64(obj).then(x => window.__pdfs.push({src: 'ObjectURL', b64: x}));
      }
    } catch (e) {}
    return origCOU(obj);
  };
  return true;
}"""


def capture(page, pid, label):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
              wait_until="domcontentloaded")
    page.wait_for_timeout(7000)

    # Nothing may reach OwnCloud.
    page.route("**/owncloud**", lambda r: r.abort())
    page.route("**/api/upload**", lambda r: r.abort())

    page.evaluate(HOOK)
    page.wait_for_timeout(400)

    clicked = None
    for sel in ("[mattooltip*='rint'], [ng-reflect-message*='rint']",
                "button:has-text('Upload To OwnCloud')"):
        loc = page.locator(sel).first
        try:
            loc.wait_for(state="visible", timeout=4000)
            loc.click(force=True)
            clicked = sel
            break
        except Exception:
            continue

    if not clicked:
        print(f"  [{label}] no PDF control found")
        return None
    print(f"  [{label}] clicked via {clicked[:40]}")
    page.wait_for_timeout(12000)

    pdfs = page.evaluate("() => (window.__pdfs || []).map(x => x.b64)")
    print(f"  [{label}] blobs captured: {len(pdfs)}")
    if not pdfs:
        return None
    biggest = max(pdfs, key=len)
    path = OUT / f"{label}.pdf"
    path.write_bytes(base64.b64decode(biggest))
    print(f"  [{label}] saved {path.name} ({path.stat().st_size} bytes)")
    return path


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("HKU", "SET"):
            switch_tenant(page, tenant)
            comp = api(page, "/api/company")
            c = comp["json"]
            c = c[0] if isinstance(c, list) else c
            pr = api(page, "/api/projects")
            projects = pr["json"] or []
            print(f"\n=== {tenant} stored_currency={c.get('currency')!r} "
                  f"projects={len(projects)}")
            if not projects:
                continue
            proj = projects[0]
            print("  using:", proj.get("number"), str(proj.get("name"))[:45])
            capture(page, proj["_id"], f"{tenant}_offer")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
