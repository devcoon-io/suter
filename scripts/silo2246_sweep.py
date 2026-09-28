"""SILO-2246 part C: generate offer PDFs across EUR-tenant projects (read-only)
and look for a figure above 1000, to prove the German THOUSANDS separator.

Purely read-only: no proposal is edited, and every OwnCloud call is aborted so
nothing is written. The CHF side is already proven by SET, whose offers exceed
1000 naturally (1'618.20 / 2'064.60).
"""
import base64
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246" / "sweep"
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
        for (const part of (args[0] || [])) {
          if (part instanceof Blob) toB64(part).then(x => window.__pdfs.push(x));
        }
      } catch (e) {}
      return new t(...args);
    }
  });
  return true;
}"""


def try_project(page, pid, label):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
              wait_until="domcontentloaded")
    page.wait_for_timeout(7000)
    page.route("**/owncloud**", lambda r: r.abort())
    page.route("**/api/upload**", lambda r: r.abort())
    page.evaluate(HOOK)

    btn = page.locator("button:has-text('Upload To OwnCloud')").first
    try:
        btn.wait_for(state="visible", timeout=6000)
    except Exception:
        return None
    btn.click(force=True)
    page.wait_for_timeout(10000)
    pdfs = page.evaluate("() => window.__pdfs || []")
    if not pdfs:
        return None
    path = OUT / f"{label}.pdf"
    path.write_bytes(base64.b64decode(max(pdfs, key=len)))
    return path


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("EBR", "E4R", "SUD", "HKU"):
            switch_tenant(page, tenant)
            pr = api(page, "/api/projects")
            projects = sorted((pr["json"] or []),
                              key=lambda x: 0 if x.get("state") == "offered" else 1)
            print(f"\n=== {tenant}: {len(projects)} projects")
            for i, proj in enumerate(projects[:4]):
                label = f"{tenant}_{i}_{proj.get('number')}"
                path = try_project(page, proj["_id"], label)
                if path:
                    print(f"   {label}: saved ({path.stat().st_size} b)")
                else:
                    print(f"   {label}: no PDF")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
