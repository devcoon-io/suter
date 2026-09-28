"""SILO-2246: SUD proposal screen, and the "Money only" constraint.

Two things left.

1. SUD screen. The previous run landed on the Invoicing tab (SILO-2215 was in
   postProcessing so the app redirected). Every figure there read 0,00 with a
   GERMAN comma decimal, which is good evidence but not a 4-digit case. Pick a
   project whose proposal tab actually opens.

2. Simon comment 48289: "Money only". Non-money numbers must NOT be converted.
   The risk is a blanket pipe swapping separators on quantities, hours, serial
   numbers or years. Scan a converted screen for 4-digit integers that are NOT
   money (e.g. a year 2026 must not render 2.026) and for hour counts.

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

SWISS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")
# a bare 4-digit integer that got a thousands separator, e.g. a year 2.026
DOTTED_INT = re.compile(r"\b\d{1,3}\.\d{3}\b(?!,)")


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

        for pr in projects[:30]:
            pid = pr.get("_id")
            state = pr.get("state")
            props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
            if not props:
                continue
            prop = props[0]
            holders = list(find_prices(prop))
            if not holders:
                continue

            holder, key, original, path = holders[0]
            print(f"\n=== SUD project {pid} (state {state})")
            print(f"    {path}.{key}: {original} -> 4321.5")
            holder[key] = 4321.5
            print("    PUT ->", api(page, "/api/proposal", "PUT", prop)["status"])
            try:
                page.goto("about:blank", wait_until="domcontentloaded")
                page.wait_for_timeout(1200)
                page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                          wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(10000)
                url = page.url
                text = page.evaluate("() => document.body.innerText")
                sw, de = SWISS.findall(text), GERMAN.findall(text)
                print(f"    landed on: {url}")
                print(f"    Swiss  : {len(sw)} -> {sw[:5]}")
                print(f"    German : {len(de)} -> {de[:5]}")

                print("\n    --- 'Money only' check ---")
                dotted = DOTTED_INT.findall(text)
                print(f"    bare N.NNN integers (years/quantities?): {dotted[:10]}")
                for label in ("2026", "2.026", "2025", "2.025"):
                    print(f"      contains {label!r}: {label in text}")
                page.screenshot(path=str(OUT / "screen_SUD_proposal.jpeg"),
                                quality=72, type="jpeg", full_page=True)
            finally:
                holder[key] = original
                print("    restored ->",
                      api(page, "/api/proposal", "PUT", prop)["status"])
            break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
