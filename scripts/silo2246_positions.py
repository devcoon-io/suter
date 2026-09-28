"""SILO-2246 CORRECTED SCOPE: browser proof, scrolled to the positions table.

The previous run loaded the HKU proposal correctly but screenshotted only the
delivery-address header. The positions table sits further down inside an inner
scroll container, so full_page did not reach it and the regex saw nothing. That
is a capture bug, not an app finding.

This scrolls the positions table into view, screenshots it, and reads the
rendered numbers on HKU (EUR) against SET (CHF).

Requirement after Roman's correction: EVERYTHING converts on EUR tenants, money
and non-money alike, so the Days / Qty columns must be German too.

Writes to staging and reverts. Records video.
"""
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
VID = OUT / "video"

SWISS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")
COMMA_DEC = re.compile(r"\b\d+,\d{2}\b")
DOT_DEC = re.compile(r"\b\d+\.\d{2}\b")

TARGETS = [("HKU", "6a7b04f285fd8f0dc2d6448f"),
           ("SET", "6a77941585462a8a490a5044")]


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


def run(page, tenant, pid):
    switch_tenant(page, tenant)
    props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
    prop = props[0]
    holder, key, original, path = list(find_prices(prop))[0]
    print(f"\n=== {tenant}: {path}.{key} {original} -> 4321.5")
    holder[key] = 4321.5
    print("    PUT ->", api(page, "/api/proposal", "PUT", prop)["status"])

    try:
        page.goto("about:blank", wait_until="domcontentloaded")
        page.wait_for_timeout(900)
        page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                  wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(10000)

        # bring the positions table into view: scroll the inner container
        page.evaluate("""() => {
          const tbl = document.querySelector('table');
          if (tbl) tbl.scrollIntoView({block: 'center'});
          for (const el of document.querySelectorAll('*')) {
            if (el.scrollHeight > el.clientHeight + 80 && el.clientHeight > 200)
              el.scrollTop = el.scrollHeight;
          }
        }""")
        page.wait_for_timeout(2500)
        page.screenshot(path=str(OUT / f"positions_{tenant}.jpeg"),
                        quality=80, type="jpeg", full_page=True)

        # read the table cells directly rather than body text
        cells = page.evaluate(
            """() => [...document.querySelectorAll('table tbody tr')]
                 .slice(0, 12)
                 .map(tr => [...tr.querySelectorAll('td')]
                    .map(c => (c.innerText||'').trim()).filter(Boolean))""")
        txt = page.evaluate("() => document.body.innerText")
        print(f"    table rows: {len(cells)}")
        for row in cells[:8]:
            print("      ", row)
        print(f"    german thousands : {GERMAN.findall(txt)[:8]}")
        print(f"    swiss  thousands : {SWISS.findall(txt)[:8]}")
        print(f"    comma decimals   : {len(COMMA_DEC.findall(txt))}")
        print(f"    dot decimals     : {len(DOT_DEC.findall(txt))}")
    finally:
        holder[key] = original
        print("    restored ->", api(page, "/api/proposal", "PUT", prop)["status"])


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=90)
        try:
            login(page)
            for tenant, pid in TARGETS:
                run(page, tenant, pid)
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2246_positions.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
