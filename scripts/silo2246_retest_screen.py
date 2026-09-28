"""SILO-2246 RETEST: prove the €-vs-EUR defect on screen, do not just read code.

Stored currency per tenant (from /api/company):
    SET 'CHF'   SUR 'CHF'   SUD '€'   HAG ''   HKU 'EUR'   E4R '€'   EBR '€'

The deployed screen pipe branches on a strict `"EUR"===currencyService.value`,
so the prediction is:
    HKU              -> German 1.000,00   (works)
    SUD, E4R, EBR    -> Swiss  1'000.00   (silently wrong, should be German)

This renders a real proposal on each EUR tenant and classifies the numbers that
appear on SCREEN, which is now in scope per Simon comment 48290.

A refutation is built in: if SUD/E4R/EBR come back German, the € theory is wrong
and the pipe must normalise somewhere I have not found.

Read-only.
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

SWISS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")     # 1'000.00
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")    # 1.000,00
TENANTS = ["SUD", "E4R", "EBR", "HKU", "SET"]


def main():
    results = {}
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for t in TENANTS:
            switch_tenant(page, t)
            comp = api(page, "/api/company")["json"]
            if isinstance(comp, list):
                comp = comp[0] if comp else {}
            cur = (comp or {}).get("currency")

            # find a project with a proposal carrying a value over 1000
            projects = api(page, "/api/projects?limit=60")["json"] or []
            if isinstance(projects, dict):
                projects = projects.get("data") or projects.get("projects") or []

            found = None
            for pr in projects[:40]:
                pid = pr.get("_id")
                props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
                for pp in props:
                    blob = json.dumps(pp)
                    big = [float(x) for x in
                           re.findall(r'"(?:price|totalPrice|total)":\s*([0-9.]+)', blob)
                           if x.replace(".", "").isdigit() and float(x) >= 1000]
                    if big:
                        found = (pid, pp.get("_id"), max(big))
                        break
                if found:
                    break

            if not found:
                print(f"{t}: no proposal over 1000 found, skipping")
                continue

            pid, prop_id, biggest = found
            page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                      wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(9000)
            text = page.evaluate("() => document.body.innerText")

            sw = SWISS.findall(text)
            de = GERMAN.findall(text)
            results[t] = {"currency": cur, "swiss": sw, "german": de,
                          "biggest_value": biggest, "project": pid}
            page.screenshot(path=str(OUT / f"screen_{t}.jpeg"), quality=70,
                            type="jpeg", full_page=True)

            print(f"\n=== {t} (stored currency {cur!r}, max value {biggest}) ===")
            print(f"   Swiss  1'000.00 style: {len(sw)} -> {sw[:6]}")
            print(f"   German 1.000,00 style: {len(de)} -> {de[:6]}")

        ctx.close()
        browser.close()

    (OUT / "screen_results.json").write_text(json.dumps(results, indent=2))
    print("\n=========== SUMMARY, screen formatting ===========")
    for t, r in results.items():
        exp = "German" if r["currency"] == "EUR" else (
            "German (EUR tenant)" if r["currency"] == "€" else "Swiss")
        got = "German" if r["german"] and not r["swiss"] else (
              "Swiss" if r["swiss"] and not r["german"] else "mixed/none")
        print(f"   {t:5s} stored={r['currency']!r:7s} expected={exp:20s} got={got}")


if __name__ == "__main__":
    main()
