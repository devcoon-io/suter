"""SILO-2246: reach the SUD Proposal tab by CLICKING, not by URL.

Navigating to ?navItem=proposal gets rewritten to &sideBar=billing, so the
proposal never renders and the regex finds nothing. Click the tab like a user.

Also captures the PDF for SUD, since the PDF is the ticket's original scope and
must still be German.

Writes to staging and reverts.
"""
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
OUT.mkdir(parents=True, exist_ok=True)

SWISS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")


def find_prices(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "price" and isinstance(v, (int, float)):
                yield node, k, v, path
            else:
                yield from find_prices(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from find_prices(v, f"{path}[{i}]")


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SUD")

        projects = api(page, "/api/projects?limit=60")["json"] or []
        if isinstance(projects, dict):
            projects = projects.get("data") or projects.get("projects") or []

        pid = "6a7b090385fd8f0dc2d65da3"
        props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
        prop = props[0]
        holder, key, original, path = list(find_prices(prop))[0]

        print(f"SUD project {pid}: {path}.{key} {original} -> 4321.5")
        holder[key] = 4321.5
        print("PUT ->", api(page, "/api/proposal", "PUT", prop)["status"])

        try:
            page.goto("about:blank", wait_until="domcontentloaded")
            page.wait_for_timeout(1000)
            page.goto(f"{BASE}/projects/kanbanBoard/{pid}",
                      wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(8000)

            tabs = page.evaluate(
                """() => [...document.querySelectorAll('a,button,div[role=tab],span')]
                     .map(e => (e.innerText||'').trim())
                     .filter(t => t && t.length < 26)
                     .slice(0, 40)""")
            print("visible labels:", [t for t in tabs if t][:22])

            for label in ("Proposal", "Angebot"):
                loc = page.locator(f"text='{label}'").first
                if loc.count():
                    loc.click(force=True)
                    page.wait_for_timeout(9000)
                    print(f"clicked {label!r}, url now {page.url}")
                    break

            text = page.evaluate("() => document.body.innerText")
            sw, de = SWISS.findall(text), GERMAN.findall(text)
            print(f"\nSwiss  1'000.00 : {len(sw)} -> {sw[:6]}")
            print(f"German 1.000,00 : {len(de)} -> {de[:6]}")
            page.screenshot(path=str(OUT / "screen_SUD_proposal.jpeg"),
                            quality=72, type="jpeg", full_page=True)
        finally:
            holder[key] = original
            print("restored ->", api(page, "/api/proposal", "PUT", prop)["status"])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
