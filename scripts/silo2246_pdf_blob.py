"""SILO-2246: capture the PDF by hooking Blob and createObjectURL, not File.

The File-constructor hook worked on the previous bundle but catches nothing now,
so jsPDF has changed how it emits the document. Hook the layer underneath:
every Blob constructed with an application/pdf type, plus URL.createObjectURL,
plus jsPDF's own output() if it is reachable. Then click each print icon.

Read-only.
"""
import base64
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
  const push = (blob, src) => {
    try {
      const fr = new FileReader();
      fr.onload = () => window.__pdfs.push({src, data: fr.result,
                                            size: blob.size, type: blob.type});
      fr.readAsDataURL(blob);
    } catch (e) {}
  };
  const OrigBlob = window.Blob;
  window.Blob = function(parts, opts) {
    const b = new OrigBlob(parts, opts || {});
    if ((opts && /pdf/i.test(opts.type || '')) || b.size > 20000) push(b, 'Blob');
    return b;
  };
  window.Blob.prototype = OrigBlob.prototype;
  const origCOU = URL.createObjectURL.bind(URL);
  URL.createObjectURL = function(obj) {
    try { if (obj instanceof Blob) push(obj, 'createObjectURL'); } catch (e) {}
    return origCOU(obj);
  };
  const OrigFile = window.File;
  window.File = function(parts, name, opts) {
    const f = new OrigFile(parts, name, opts);
    try { push(new OrigBlob(parts, opts || {}), 'File:' + name); } catch (e) {}
    return f;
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
        page.evaluate(HOOK)

        idxs = page.evaluate(
            """() => [...document.querySelectorAll('mat-icon')]
                 .map((el,i) => ({i, t:(el.innerText||'').trim()}))
                 .filter(o => o.t === 'print').map(o => o.i)""")
        print("print icons at:", idxs)

        for i in idxs:
            page.locator("mat-icon").nth(i).click(force=True)
            page.wait_for_timeout(10000)
            got = page.evaluate("() => (window.__pdfs||[]).map(p => "
                                "({src:p.src, size:p.size, type:p.type}))")
            print(f"  icon {i} -> {got}")
            if got:
                data = page.evaluate("() => window.__pdfs[window.__pdfs.length-1].data")
                raw = base64.b64decode(data.split(",", 1)[1])
                if raw[:4] == b"%PDF":
                    f = OUT / f"pdf_HKU_icon{i}.pdf"
                    f.write_bytes(raw)
                    print(f"  SAVED {f.name} ({len(raw)} bytes)")
                    break
                print(f"  not a PDF (starts {raw[:8]!r})")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
