"""SILO-2242 verification: exercise a manual invoice change end to end.

Supposed to be (SUP-512 + comment 48268): a manual change on the invoice must
take effect, INCLUDING a manual full delete (removing every position).

What this does, on a SET project in state 'active':
  1. Reads the section's current total.
  2. Opens the section's manual change ('edit') dialog.
  3. Records what the dialog offers, then closes it WITHOUT saving.

Deliberately stops short of saving until the dialog shape is understood, because
the surface writes billing records. Nothing is completed, so nothing is
submitted to Abacus.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)

PID = "6a77941585462a8a490a5044"

DIALOG_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open: false};
  return {
    open: true,
    tag: d.firstElementChild ? d.firstElementChild.tagName : '',
    title: ((d.querySelector('h1,h2,h3')||{}).innerText||'').trim(),
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
             .filter(Boolean),
    inputs: [...d.querySelectorAll('input')].map(i => ({
      fc: i.getAttribute('formcontrolname')||'', type: i.type,
      val: (i.value||'').slice(0,20)})),
    rows: [...d.querySelectorAll('tr')].map(
      tr => [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim())
             .filter(Boolean)).filter(r => r.length),
    text: (d.innerText||'').slice(0, 600)
  };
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

        for section in ("Energy", "Rental Equipment"):
            page.locator(f"*:text-is('{section}')").first.click(force=True)
            page.wait_for_timeout(6000)

            edit = page.locator("button:has(mat-icon:text-is('edit'))").first
            if not edit.count():
                edit = page.locator("button:has-text('edit')").first
            try:
                edit.wait_for(state="visible", timeout=8000)
            except Exception:
                print(f"\n=== {section}: no edit button")
                continue

            edit.click(force=True)
            page.wait_for_timeout(6000)
            info = page.evaluate(DIALOG_JS)
            print(f"\n=== {section}: dialog open={info.get('open')}")
            if info.get("open"):
                print("   component:", info["tag"])
                print("   title    :", info["title"][:80])
                print("   buttons  :", info["buttons"][:10])
                print("   inputs   :", info["inputs"][:12])
                for r in info["rows"][:10]:
                    print("     ", r)
                print("   text:", info["text"][:300].replace("\n", " | "))
                page.screenshot(
                    path=str(OUT / f"dlg_{section.replace(' ', '_')}.jpeg"),
                    quality=65, type="jpeg")
            page.keyboard.press("Escape")
            page.wait_for_timeout(2000)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
