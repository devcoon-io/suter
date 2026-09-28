"""SILO-2246 recon 4: navigate to a project the way a user does and find the
offer PDF control. Discovers the real project detail route."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        page.goto(f"{BASE}/projects/kanbanBoard", wait_until="domcontentloaded")
        page.wait_for_timeout(6000)
        print("kanban url:", page.url)

        hrefs = page.evaluate(
            "() => [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href'))"
            ".filter(h => h && h.length > 8).slice(0, 40)"
        )
        print("project links:", hrefs[:15])

        if hrefs:
            target = next((h for h in hrefs if "project" in h.lower()), hrefs[0])
            print("\nopening:", target)
            page.goto(BASE + (target if target.startswith("/") else "/" + target),
                      wait_until="domcontentloaded")
            page.wait_for_timeout(7000)
            print("landed:", page.url)
            page.screenshot(path=str(OUT / "recon4-project.jpeg"), quality=55,
                            type="jpeg", full_page=True)

            tabs = [t.strip() for t in
                    page.locator(".mat-tab-label-content").all_inner_texts() if t.strip()]
            print("TABS:", tabs)

            ctrls = page.evaluate(
                """() => [...document.querySelectorAll('button, mat-icon[svgicon]')]
                     .map(b => (b.innerText || b.getAttribute('svgicon') || '').trim())
                     .filter(t => t && t.length < 40)"""
            )
            uniq = sorted(set(ctrls))
            print("CONTROLS:", uniq[:70])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
