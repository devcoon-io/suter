"""SILO-2242: open the Energy manual-change dialog and inspect it properly.

The earlier attempt read the DOM too early and concluded the dialog never
opened. This waits for the dialog component itself rather than a fixed delay.

READ ONLY: closes without saving, completes no invoice, nothing to Abacus.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
PID = "6a77941585462a8a490a5044"

STATE_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const ds = [...document.querySelectorAll('mat-dialog-container')].filter(vis);
  return ds.map(d => ({
    child: d.firstElementChild ? d.firstElementChild.tagName : '',
    title: ((d.querySelector('h1,h2,h3')||{}).innerText||'').trim().slice(0,60),
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
             .filter(Boolean),
    inputs: [...d.querySelectorAll('input')].map(i => ({
      fc: i.getAttribute('formcontrolname')||'', type: i.type,
      val: (i.value||'').slice(0,18)})),
    rows: [...d.querySelectorAll('tr')].map(
      tr => [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim())
             .filter(Boolean)).filter(r => r.length),
    text: (d.innerText||'').slice(0,500)
  }));
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        page.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(6000)
        page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
        page.wait_for_timeout(6000)
        page.locator("*:text-is('Energy')").first.click(force=True)
        page.wait_for_timeout(5000)

        page.locator(
            "button:has(mat-icon:text-is('switch_access_shortcut_add'))"
        ).first.click(force=True)
        page.wait_for_timeout(3000)
        print("after trigger:", [d["title"] or d["child"] for d in page.evaluate(STATE_JS)])

        # The manual-change warning dialog (app-manual-invoice-warning-dialog)
        # closes with TRUE only via its 'Accept' button. 'Ok' belongs to a
        # different, generic confirm and closes with FALSE, which the
        # filter(Boolean) in initManualChangeDialog() then silently drops -
        # so clicking Ok looks exactly like "the change dialog never opens".
        accept = page.locator(
            "mat-dialog-container button:has-text('Accept'), "
            "mat-dialog-container button:has-text('Akzeptieren')").first
        if accept.count():
            print("confirming via Accept")
            accept.click(force=True)
        else:
            ok = page.locator("mat-dialog-container button:has-text('Ok')").first
            if ok.count():
                print("no Accept button; falling back to Ok")
                ok.click(force=True)

        # wait for the CHANGE dialog specifically (a different component)
        try:
            page.wait_for_function(
                """() => [...document.querySelectorAll('mat-dialog-container')]
                     .some(d => (d.innerText||'').length > 60
                             && !(d.innerText||'').includes('Are you sure'))""",
                timeout=25000)
            print("change dialog appeared")
        except Exception:
            print("change dialog did NOT appear within 25s")

        for i, d in enumerate(page.evaluate(STATE_JS)):
            print(f"\n--- dialog {i}: {d['child']} ---")
            print("title  :", d["title"])
            print("buttons:", d["buttons"][:10])
            print("inputs :", d["inputs"][:12])
            for r in d["rows"][:10]:
                print("   ", r)
            print("text:", d["text"][:350].replace("\n", " | "))

        page.screenshot(path=str(OUT / "energy_change_dialog.jpeg"), quality=68,
                        type="jpeg")

        for _ in range(3):
            page.keyboard.press("Escape")
            page.wait_for_timeout(1200)
        print("\nclosed. dialogs now:", len(page.evaluate(STATE_JS)))

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
