"""SILO-2246 recon 5: enumerate project navItems and locate the offer PDF control."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246"
PID = "6a7b04f285fd8f0dc2d6448f"


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        page.goto(f"{BASE}/projects/kanbanBoard/{PID}?navItem=overview",
                  wait_until="domcontentloaded")
        page.wait_for_timeout(6000)

        # The project's own left/inner nav
        nav = page.evaluate(
            """() => [...document.querySelectorAll('a[href*="navItem="], [class*="nav"] a, li')]
                 .map(a => ({t: (a.innerText||'').trim().slice(0,30),
                             h: a.getAttribute && a.getAttribute('href')}))
                 .filter(x => x.t)"""
        )
        seen, items = set(), []
        for x in nav:
            k = (x["t"], x["h"])
            if k not in seen:
                seen.add(k)
                items.append(x)
        print("NAV ITEMS:")
        for x in items[:40]:
            print("   ", x)

        for navitem in ("offer", "proposal", "offerRequest", "documents", "invoicing"):
            page.goto(f"{BASE}/projects/kanbanBoard/{PID}?navItem={navitem}",
                      wait_until="domcontentloaded")
            page.wait_for_timeout(4500)
            ctrls = page.evaluate(
                """() => [...document.querySelectorAll('button, mat-icon[svgicon]')]
                     .map(b => (b.innerText || b.getAttribute('svgicon') || '').trim())
                     .filter(t => t && t.length < 45)"""
            )
            uniq = sorted(set(ctrls))
            pdfish = [c for c in uniq if any(k in c.lower() for k in
                      ("pdf", "print", "download", "generate", "preview", "picture_as_pdf"))]
            print(f"\nnavItem={navitem:14s} -> pdfish={pdfish}")
            print("    all:", uniq[:28])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
