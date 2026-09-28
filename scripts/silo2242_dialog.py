"""SILO-2242 exercise: open the manual change dialog and see what it offers.

READ ONLY so far: opens the edit dialog, records its fields and buttons, then
closes it with Cancel/Escape. Nothing is saved and nothing is completed, so
nothing reaches Abacus.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)

PID = "6a77941585462a8a490a5044"   # SET, active, Service billed 1'000.00

DIALOG_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open: false};
  return {
    open: true,
    title: (d.querySelector('h1,h2,h3')||{}).innerText || '',
    inputs: [...d.querySelectorAll('input')].map(i => ({
      name: i.getAttribute('formcontrolname') || i.getAttribute('name') || '',
      type: i.type, value: i.value, aria: i.getAttribute('aria-label') || ''})),
    rows: [...d.querySelectorAll('tr')].map(
      tr => [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim())
             .filter(Boolean)).filter(r => r.length),
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
             .filter(Boolean),
    text: (d.innerText || '').slice(0, 700)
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

        # the 'edit' button on the billing table opens the manual change dialog
        edit = page.locator("button:has-text('edit')").first
        edit.wait_for(state="visible", timeout=10000)
        edit.click(force=True)
        page.wait_for_timeout(6000)

        info = page.evaluate(DIALOG_JS)
        print("DIALOG OPEN:", info.get("open"))
        if info.get("open"):
            print("title  :", info["title"][:90])
            print("buttons:", info["buttons"][:12])
            print("inputs :")
            for i in info["inputs"][:20]:
                print("    ", i)
            print("rows   :")
            for r in info["rows"][:14]:
                print("    ", r)
            print("\ntext:", info["text"][:500].replace("\n", " | "))

        page.screenshot(path=str(OUT / "manual_dialog.jpeg"), quality=65, type="jpeg")

        # close without saving
        page.keyboard.press("Escape")
        page.wait_for_timeout(1500)
        print("\nclosed without saving; dialog open now:",
              page.evaluate(DIALOG_JS).get("open"))

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
