"""SILO-2242: identify WHICH dialog component the manual-change trigger opens.

The deployed build's initManualChangeDialog() opens
app-manual-invoice-warning-dialog (buttons Cancel / Accept, closes true on
Accept) and only then the change dialog, gated by filter(Boolean).

On staging the trigger instead produces a dialog titled 'Are you sure?' with
Cancel / Ok. This identifies the component so the difference is a fact rather
than a guess.

READ ONLY: cancels out, saves nothing, completes nothing.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
PID = "6a77941585462a8a490a5044"

IDENT_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  return [...document.querySelectorAll('mat-dialog-container')].filter(vis).map(d => {
    const kids = [...d.children].map(c => c.tagName);
    const deep = [...d.querySelectorAll('*')]
      .map(e => e.tagName).filter(t => t.startsWith('APP-'));
    return {
      directChildren: kids,
      appComponents: [...new Set(deep)],
      buttons: [...d.querySelectorAll('button')].map(b => ({
        txt: (b.innerText||'').trim(),
        color: b.getAttribute('color') || '',
        cls: (b.className||'').toString().slice(0,60)})),
      text: (d.innerText||'').slice(0,300)
    };
  });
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
        page.wait_for_timeout(4000)

        for i, d in enumerate(page.evaluate(IDENT_JS)):
            print(f"=== dialog {i} ===")
            print("  direct children :", d["directChildren"])
            print("  app-* components:", d["appComponents"])
            print("  buttons:")
            for b in d["buttons"]:
                print("     ", b)
            print("  text:", d["text"][:200].replace("\n", " | "))

        page.screenshot(path=str(OUT / "which_dialog.jpeg"), quality=70, type="jpeg")

        cancel = page.locator("mat-dialog-container button:has-text('Cancel')").first
        if cancel.count():
            cancel.click(force=True)
        page.wait_for_timeout(1500)
        print("\ncancelled out; dialogs:", len(page.evaluate(IDENT_JS)))

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
