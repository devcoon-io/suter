"""SILO-2246: locate the real PDF control on the proposal screen.

The previous run matched nothing with
    button:has-text('PDF'), button[mattooltip*='PDF'], mat-icon:text-is('picture_as_pdf')
so all four tenants captured nothing. Earlier in this project the working route
was an "Upload To OwnCloud" button on navItem=proposal, and the PDF is built by
jsPDF client-side. Inventory the actual controls instead of guessing again.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"

INVENTORY = """() => {
  const out = {buttons: [], icons: []};
  for (const b of document.querySelectorAll('button')) {
    const t = (b.innerText||'').trim().slice(0,30);
    const tip = b.getAttribute('mattooltip') || b.getAttribute('aria-label') || '';
    if (t || tip) out.buttons.push({text: t, tip: tip.slice(0,40)});
  }
  for (const i of document.querySelectorAll('mat-icon')) {
    const t = (i.innerText||'').trim();
    if (t) out.icons.push(t);
  }
  out.icons = [...new Set(out.icons)];
  return out;
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        projects = api(page, "/api/projects?limit=40")["json"] or []
        if isinstance(projects, dict):
            projects = projects.get("data") or projects.get("projects") or []

        for pr in projects[:20]:
            pid = pr.get("_id")
            props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
            if not props:
                continue
            page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                      wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(9000)
            print("url:", page.url)
            if "navItem=proposal" not in page.url:
                continue
            inv = page.evaluate(INVENTORY)
            print(f"\nproject {pid}")
            print("  icons:", inv["icons"][:30])
            print("  buttons:")
            for b in inv["buttons"][:30]:
                print("     ", b)
            page.screenshot(path=str(OUT / "hku_proposal_controls.jpeg"),
                            quality=72, type="jpeg", full_page=True)
            break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
