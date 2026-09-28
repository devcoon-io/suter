"""SILO-2246 RETEST: close the two tenants that were skipped, and check the
hardcoded GER_ids list found in the PDF service.

Resolved so far:
  · the €-glyph theory is REFUTED. The bundle normalises:
        const QH=["CHF","EUR"], hue={"€":"EUR"};
        function ly(t){ const o=(t||"").trim(), e=hue[o]||o.toUpperCase();
                        return QH.includes(e) ? e : "CHF" }
    so '€' -> EUR, and anything unknown (HAG's '') -> CHF. Correct by design.
  · EBR '€' renders German on screen, HKU 'EUR' German, SET 'CHF' Swiss.

Still open:
  1. SUD and E4R were SKIPPED, no proposal over 1000 existed. They are the two
     remaining '€' tenants and must be shown to work, not assumed.
  2. The PDF service carries a HARDCODED tenant list:
        this.GER_ids=[companiesId.sud, companiesId.hku, companiesId.efr,
                      companiesId.ebr]
     That is a second, independent switch beside the currency check. If a new
     EUR tenant is added it will be missing from this list. Worth reporting.
  3. Simon said "Money only" (48289): non-money numbers must NOT be converted.
     Need a screen with both money and a plain quantity/hours count.

Rather than hunt for existing big values, this creates a proposal position over
1000 on SUD and E4R, reads the screen, then restores the original price.

Writes to staging and reverts.
"""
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


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for t in ("SUD", "E4R"):
            switch_tenant(page, t)
            projects = api(page, "/api/projects?limit=60")["json"] or []
            if isinstance(projects, dict):
                projects = projects.get("data") or projects.get("projects") or []

            target = None
            for pr in projects[:40]:
                pid = pr.get("_id")
                props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
                for pp in props:
                    for key in ("equipments", "positions", "services"):
                        arr = pp.get(key) or []
                        if isinstance(arr, list) and arr:
                            target = (pid, pp, key, arr)
                            break
                    if target:
                        break
                if target:
                    break

            if not target:
                print(f"{t}: no proposal with positions, skipping")
                continue

            pid, prop, key, arr = target
            first = arr[0]
            original = first.get("price")
            print(f"\n=== {t}: project {pid}, proposal {prop.get('_id')}, "
                  f"{key}[0].price {original} -> 1234.5")

            first["price"] = 1234.5
            up = api(page, "/api/proposal", "PUT", prop)
            print(f"   PUT /api/proposal -> {up['status']}")

            try:
                # force a fresh load, the proposal screen caches its record
                page.goto("about:blank", wait_until="domcontentloaded")
                page.wait_for_timeout(1200)
                page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                          wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(9000)
                text = page.evaluate("() => document.body.innerText")
                sw, de = SWISS.findall(text), GERMAN.findall(text)
                print(f"   Swiss  : {len(sw)} -> {sw[:5]}")
                print(f"   German : {len(de)} -> {de[:5]}")
                page.screenshot(path=str(OUT / f"screen_{t}.jpeg"), quality=70,
                                type="jpeg", full_page=True)
            finally:
                first["price"] = original
                rev = api(page, "/api/proposal", "PUT", prop)
                print(f"   restored price -> {rev['status']}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
