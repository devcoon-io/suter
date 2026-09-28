"""SILO-2246 RETEST: SUD and E4R, the two remaining '€' tenants.

Prices live at proposal.objects[].templates[]... , not at the top level.
This walks the nested structure, raises the first price it finds above 1000,
reads the SCREEN, then restores the original value.

Screen formatting is in scope now per Simon comment 48290
("If possible everywhere not just in PDF").

Writes to staging and reverts.
"""
import copy
import json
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


def find_price_holder(node, path=""):
    """Yield (dict, key, value) for every numeric 'price' field, depth first."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "price" and isinstance(v, (int, float)):
                yield node, k, v, path
            else:
                yield from find_price_holder(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from find_price_holder(v, f"{path}[{i}]")


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for t in ("SUD", "E4R"):
            switch_tenant(page, t)
            projects = api(page, "/api/projects?limit=60")["json"] or []
            if isinstance(projects, dict):
                projects = projects.get("data") or projects.get("projects") or []

            done = False
            for pr in projects[:30]:
                if done:
                    break
                pid = pr.get("_id")
                props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
                for prop in props:
                    holders = list(find_price_holder(prop))
                    if not holders:
                        continue
                    holder, key, original, path = holders[0]
                    print(f"\n=== {t}: project {pid}")
                    print(f"    price at {path}.{key} = {original} -> 4321.5")
                    holder[key] = 4321.5
                    up = api(page, "/api/proposal", "PUT", prop)
                    print(f"    PUT -> {up['status']}")
                    try:
                        page.goto("about:blank", wait_until="domcontentloaded")
                        page.wait_for_timeout(1200)
                        page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                                  wait_until="domcontentloaded", timeout=45000)
                        page.wait_for_timeout(9000)
                        text = page.evaluate("() => document.body.innerText")
                        sw, de = SWISS.findall(text), GERMAN.findall(text)
                        print(f"    Swiss  1'000.00 : {len(sw)} -> {sw[:5]}")
                        print(f"    German 1.000,00 : {len(de)} -> {de[:5]}")
                        page.screenshot(path=str(OUT / f"screen_{t}.jpeg"),
                                        quality=70, type="jpeg", full_page=True)
                    finally:
                        holder[key] = original
                        rev = api(page, "/api/proposal", "PUT", prop)
                        print(f"    restored -> {rev['status']}")
                    done = True
                    break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
