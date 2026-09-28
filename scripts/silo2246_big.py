"""SILO-2246 part B: force a figure above 1000 into an offer and re-read the PDF,
so the THOUSANDS separator is actually exercised, not just the decimal comma.

Staging's EUR offers all sit below 1000 (max observed price 127), so the decimal
comma alone was proven. The ticket's headline example is 1000 -> 1.000,00, which
needs a four-digit figure. This edits ONE equipment price on ONE existing offer,
records the original, regenerates the PDF, then restores the original value.

Read-then-restore, and no OwnCloud write: every owncloud call is aborted.
"""
import base64
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246"
OUT.mkdir(parents=True, exist_ok=True)

BIG = 1234.5   # prints as 1'234.50 (CH) or 1.234,50 (DE/AT)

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


def capture_pdf(page, pid, label):
    # Hard reload so the proposal screen re-fetches the record we just wrote.
    page.goto("about:blank", wait_until="domcontentloaded")
    page.wait_for_timeout(600)
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
              wait_until="domcontentloaded")
    page.wait_for_timeout(9000)
    page.route("**/owncloud**", lambda r: r.abort())
    page.route("**/api/upload**", lambda r: r.abort())
    page.evaluate(HOOK)
    page.wait_for_timeout(300)

    btn = page.locator("button:has-text('Upload To OwnCloud')").first
    try:
        btn.wait_for(state="visible", timeout=8000)
    except Exception:
        print(f"   [{label}] no upload control")
        return None
    btn.click(force=True)
    page.wait_for_timeout(11000)
    pdfs = page.evaluate("() => window.__pdfs || []")
    if not pdfs:
        print(f"   [{label}] no PDF captured")
        return None
    path = OUT / f"{label}.pdf"
    path.write_bytes(base64.b64decode(max(pdfs, key=len)))
    print(f"   [{label}] saved {path.name} ({path.stat().st_size} bytes)")
    return path


def run_tenant(page, tenant, label):
    switch_tenant(page, tenant)
    comp = api(page, "/api/company")
    c = comp["json"]
    c = c[0] if isinstance(c, list) else c
    print(f"\n=== {tenant} stored_currency={c.get('currency')!r}")

    pr = api(page, "/api/projects")
    # Prefer 'offered' projects: the proposal screen only exposes the PDF
    # control while the offer is still live.
    projects = sorted((pr["json"] or []),
                      key=lambda x: 0 if x.get("state") == "offered" else 1)
    for proj in projects:
        d = api(page, f"/api/proposalsByProject?id={proj['_id']}")
        props = d["json"]
        if not isinstance(props, list) or not props:
            continue
        prop = props[0]
        objs = prop.get("objects") or []
        target = None
        for oi, o in enumerate(objs):
            for ei, e in enumerate(o.get("equipments") or []):
                if e.get("price") is not None:
                    target = (oi, ei, e.get("price"))
                    break
            if target:
                break
        if not target:
            continue

        oi, ei, original = target
        print(f"  project {proj.get('number')} state={proj.get('state')} "
              f"prop {prop.get('number')} "
              f"objects[{oi}].equipments[{ei}].price original={original}")

        prop["objects"][oi]["equipments"][ei]["price"] = BIG
        up = api(page, "/api/proposal", "PUT", prop)
        print(f"  set price -> {BIG}: PUT /api/proposal {up['status']}")
        if up["status"] not in (200, 201):
            print("   could not update, skipping:", (up["text"] or "")[:200])
            return

        # The proposal screen caches the record it loaded. Without a hard reload
        # the PDF is generated from the pre-write copy and the new figure never
        # appears, which looks exactly like "the fix does not work".
        verify = api(page, f"/api/proposal?id={prop['_id']}")
        vj = verify["json"]
        vj = vj[0] if isinstance(vj, list) else vj
        print(f"  persisted price now = "
              f"{vj['objects'][oi]['equipments'][ei].get('price') if vj else '?'}")

        try:
            pdf = capture_pdf(page, proj["_id"], label)
        finally:
            prop["objects"][oi]["equipments"][ei]["price"] = original
            back = api(page, "/api/proposal", "PUT", prop)
            print(f"  RESTORED price -> {original}: {back['status']}")
            check = api(page, f"/api/proposal?id={prop['_id']}")
            cj = check["json"]
            cj = cj[0] if isinstance(cj, list) else cj
            if cj:
                now = cj["objects"][oi]["equipments"][ei].get("price")
                print(f"  VERIFY restored value now = {now} "
                      f"({'OK' if now == original else 'MISMATCH'})")
        return pdf
    print("  no editable proposal found")


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        run_tenant(page, "HKU", "HKU_big")
        run_tenant(page, "SET", "SET_big")
        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
