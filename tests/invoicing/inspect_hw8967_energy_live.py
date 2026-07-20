"""
READ-ONLY live verification of the "energy re-invoiced" bug on the project the user
flagged: **HW 8967 Widen, Schulanlage**.

This does NOT create or mutate anything. It logs in with the harness credentials,
opens the flagged project, navigates to Invoicing -> Energy, reads the invoiced
energy periods straight off the page, and runs `find_overlaps` on them. Overlapping
invoiced periods == already-invoiced energy re-billed == the bug is present.

If the card can't be located it prints every kanban column title and a sample of card
names so the selector can be corrected without guessing.

Usage: python tests/invoicing/inspect_hw8967_energy_live.py [--headless] [--search 8967]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import argparse
from datetime import datetime
from playwright.sync_api import sync_playwright

from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.invoicing.energy_reinvoice_helpers import parse_periods, find_overlaps

SHOT_DIR = Path(__file__).resolve().parents[2] / "docs" / "artifacts" / "hw8967_energy_live"
SHOT_DIR.mkdir(parents=True, exist_ok=True)


def shot(page, name):
    try:
        page.screenshot(path=str(SHOT_DIR / f"{name}.jpeg"), type="jpeg", quality=55, full_page=False)
        print(f"  [shot] {name}")
    except Exception as e:
        print(f"  [shot-fail] {name}: {e}")


def run(headless=True, search="8967"):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = context.new_page()

        # ── Login ──
        print("[1] Login")
        page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
        page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
        page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
        page.locator('button[type="submit"]:has-text("login")').first.click()
        page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
        print("    logged in ->", page.url)
        shot(page, "01-logged-in")

        # ── SET tenant ──
        print("[2] Select SET tenant")
        try:
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(800)
            page.locator('mat-option:has-text("SET")').first.click()
            page.wait_for_timeout(1200)
            print("    SET selected")
        except Exception as e:
            print("    tenant select skipped:", e)
        shot(page, "02-tenant")

        # ── Projects kanban ──
        print("[3] Open Projects")
        page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first.click()
        page.locator('div.kanbanBoard-block-wrap-content').first.wait_for(state="visible", timeout=25000)
        page.wait_for_timeout(1500)
        # Expand every column so all cards render.
        for ab in page.locator('button:has-text("All"), button:has-text("all")').all():
            try:
                ab.click(); page.wait_for_timeout(150)
            except Exception:
                pass
        page.wait_for_timeout(1000)
        shot(page, "03-board")

        # ── Find the flagged project card ──
        print(f"[4] Locate card matching '{search}'")
        card = page.locator(f'b.titleTextFont:has-text("{search}")').first
        if card.count() == 0:
            # Diagnostics: dump column titles + card names so we can retarget.
            print("    !! card not found. Dumping board contents:")
            titles = page.locator('span.md-title').all_inner_texts()
            print("    columns:", titles)
            names = page.locator('b.titleTextFont').all_inner_texts()
            print(f"    {len(names)} cards on board. First 60:")
            for n in names[:60]:
                print("      -", n)
            # Also try a text search anywhere on the page for the number.
            body = page.evaluate("()=>document.body.innerText")
            hit = search in body
            print(f"    '{search}' present anywhere in page text: {hit}")
            shot(page, "04-card-not-found")
            browser.close()
            return
        print("    found:", card.inner_text())
        card.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        card.click()
        page.wait_for_timeout(3000)
        shot(page, "05-project-open")
        # Capture the project header for confirmation.
        try:
            header = page.locator("h1, .project-title, mat-card-title").first.inner_text(timeout=3000)
        except Exception:
            header = page.evaluate("()=>document.body.innerText").splitlines()[0] if page else ""
        print("    project header:", header[:200])

        # ── Invoicing -> Energy ──
        print("[5] Open Invoicing -> Energy")
        inv = page.locator('a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")').first
        inv.wait_for(state="visible", timeout=15000)
        inv.click()
        page.wait_for_timeout(2500)
        shot(page, "06-invoicing")
        en = page.locator('span.mat-list-item-content:has-text("Energy"), span.mat-list-item-content:has-text("Energie"), a:has-text("Energy"), a:has-text("Energie")').first
        if en.count():
            try:
                en.click()
                page.wait_for_timeout(2500)
            except Exception as e:
                print("    energy sub-view click failed:", e)
        shot(page, "07-invoicing-energy")

        # ── Read invoiced periods ──
        print("[6] Read invoiced energy periods")
        body = page.evaluate("()=>document.body.innerText")
        periods = parse_periods(body)
        print("    periods found on page:", periods)
        overlaps = find_overlaps(periods)

        print("\n================ VERDICT ================")
        if not periods:
            print("INCONCLUSIVE: no 'dd.mm.yyyy - dd.mm.yyyy' invoiced periods were found on the")
            print("Invoicing/Energy view. The page may render invoices differently; see 07 screenshot.")
        elif overlaps:
            print("BUG PRESENT: invoiced energy periods OVERLAP (already-invoiced energy re-billed).")
            for a, b in overlaps:
                print(f"   overlap: {a[0]}–{a[1]}  ⨯  {b[0]}–{b[1]}")
        else:
            print("NO OVERLAP: invoiced energy periods are consecutive/non-overlapping (bug not observed here).")
        print("=========================================\n")

        # Dump lines that contain dates for the record.
        print("[7] Date-bearing lines from the page:")
        for line in body.splitlines():
            if any(tok in line for tok in (".2026", ".2025", "kWh", "Abacus")):
                s = line.strip()
                if s:
                    print("   |", s[:160])

        shot(page, "08-final")
        browser.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--search", default="8967", help="text to match the project card (default: 8967)")
    args = ap.parse_args()
    print(f"=== HW 8967 live energy inspection @ {datetime.now():%Y-%m-%d %H:%M:%S} ===")
    run(headless=args.headless, search=args.search)
    print("=== done ===")
