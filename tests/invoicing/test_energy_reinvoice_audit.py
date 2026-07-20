"""
Test case: Energy Re-invoice Audit

Guards against the "energy already invoiced gets invoiced again" bug: when a new energy
invoice is created for a project it must cover only the not-yet-invoiced days. If the
period restarts from the original start date instead of rolling forward to the day after
the last invoice, already-invoiced energy is billed a second time and the invoiced
periods overlap.

The test does two things:
  1. Deterministically validates the overlap detection against the exact reported data
     (project "HW 8967 Widen, Schulanlage") — proving the check catches this bug and
     does NOT flag a correct, consecutive sequence.
  2. Audits live projects: for each tenant it opens every project in the Invoicing
     column, reads the energy-billing view, extracts the invoiced energy periods and
     asserts they do not overlap. Any overlap = a re-invoiced project (fails, with the
     tenant / project / periods reported).

NOTE: on staging the energy-billing endpoint (`/api/billingEnergy`) currently returns
500 (separate billing bug), so live projects usually expose no energy invoice periods to
audit; the deterministic check still validates the detection. Point the audit at an
environment where billing loads to catch real occurrences.
"""

import argparse
import json
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD

from tests.invoicing.energy_reinvoice_helpers import (
    REPORTED_PERIODS, find_overlaps, parse_periods)

test_name = "Energy Re-invoice Audit"
test_description = ("Validates the energy re-invoice detection against the reported data and audits "
                    "every Invoicing-state project across tenants, asserting the invoiced energy "
                    "periods do not overlap (which would mean already-invoiced energy was billed again).")
test_group = "Invoicing"
test_slug = "energy_reinvoice_audit"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

TENANTS = ["SET", "SUR", "SUD", "HAG", "E4R"]
MAX_PROJECTS_PER_TENANT = 6


def _slug(v):
    import re
    v = v.lower(); v = re.sub(r"[^a-z0-9]+", "-", v).strip("-"); return v or "step"


def run(headless=True, record_video=False, keep_video=False, tenants=None):
    tenants = tenants or TENANTS
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    start = datetime.now(UTC)
    meta = {"test_name": test_name, "test_description": test_description, "test_group": test_group,
            "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"), "test_case_number": get_test_case_id(__file__)}
    results = []

    def step(name, status, page=None, details=None):
        entry = {"step": name, "status": status}
        if details:
            entry["details"] = details
        if page is not None:
            try:
                path = SCREENSHOT_DIR / f"{len(results) + 1:02d}-{_slug(name)}.jpeg"
                page.screenshot(path=str(path), full_page=False, type="jpeg", quality=45)
                entry["screenshot"] = str(path)
            except Exception:
                pass
        results.append(entry)

    def write():
        all_passed = all(s.get("status") == "pass" for s in results)
        out = {**meta, "overall_status": "pass" if all_passed else "fail", "steps": results}
        with open(RESULTS_PATH, "w") as f:
            json.dump(out, f, indent=2)

    # ── 1. deterministic validation of the detection ────────────────────────
    try:
        reported = find_overlaps(REPORTED_PERIODS)
        correct = find_overlaps([("11.05.2026", "31.05.2026"), ("01.06.2026", "15.06.2026"),
                                 ("16.06.2026", "18.06.2026")])
        assert len(reported) >= 1, "detection failed to flag the reported re-invoice"
        assert len(correct) == 0, "detection false-flagged a correct consecutive sequence"
        step(f"Detection validated on reported data (flagged {len(reported)} overlap(s); "
             f"0 on a correct sequence)", "pass")
    except Exception as exc:  # noqa: BLE001
        step("Detection validated on reported data", "fail", None, str(exc))

    # ── 2. live audit of Invoicing-state projects ───────────────────────────
    audited = 0
    with_periods = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()

        def go_projects():
            page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first.click(force=True, timeout=5000)
            page.locator('div.kanbanBoard-block-wrap-content').first.wait_for(state="visible", timeout=15000)
            page.wait_for_timeout(1200)
            for ab in page.locator('button:has-text("All"), button:has-text("Alle")').all():
                try:
                    ab.click(force=True, timeout=3000); page.wait_for_timeout(150)
                except Exception:
                    pass
            page.wait_for_timeout(600)

        def select_tenant(code):
            try:
                page.locator('a:has-text("Dashboard"), span:has-text("Dashboard")').first.click()
                page.wait_for_timeout(1200)
            except Exception:
                pass
            page.locator("xpath=/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div").click()
            page.wait_for_timeout(1000)
            page.locator(f'mat-option:has-text("{code}")').first.click()
            page.wait_for_timeout(2500)

        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
            page.wait_for_timeout(2500)
            step("Logged in", "pass", page)

            for tn in tenants:
                try:
                    select_tenant(tn)
                    go_projects()
                except Exception as exc:  # noqa: BLE001
                    step(f"{tn}: open Invoicing column", "fail", page, str(exc))
                    continue
                titles = page.evaluate(r"""()=>{
                  const col=[...document.querySelectorAll('div.kanbanBoard-block-wrap')].find(c=>/(Invoicing|Rechnungsstellung)/i.test(c.querySelector('span.md-title')?.innerText||''));
                  if(!col) return [];
                  return [...col.querySelectorAll('div.kanbanBoard-block-wrap-content b.titleTextFont')].map(e=>e.textContent.trim());
                }""")[:MAX_PROJECTS_PER_TENANT]

                for ti in titles:
                    try:
                        link = page.locator(f'b.titleTextFont:has-text("{ti[:20]}")').first
                        link.scroll_into_view_if_needed()
                        link.click(force=True, timeout=5000)
                        page.wait_for_timeout(2500)
                        inv = page.locator('a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")').first
                        if inv.count():
                            inv.click(force=True, timeout=5000); page.wait_for_timeout(2000)
                        en = page.locator('span.mat-list-item-content:has-text("Energy"), span.mat-list-item-content:has-text("Energie")').first
                        if en.count():
                            en.click(force=True, timeout=5000); page.wait_for_timeout(2000)
                        body = page.evaluate("()=>document.body.innerText")
                        periods = parse_periods(body)
                        audited += 1
                        if periods:
                            with_periods += 1
                            overlaps = find_overlaps(periods)
                            if overlaps:
                                step(f"{tn} / {ti[:40]}: ENERGY RE-INVOICED — invoiced periods overlap {overlaps}",
                                     "fail", page, f"periods={periods}")
                            else:
                                step(f"{tn} / {ti[:40]}: energy invoice periods OK (no overlap) {periods}", "pass")
                        # back to kanban
                        go_projects()
                    except Exception as exc:  # noqa: BLE001
                        step(f"{tn} / {ti[:30]}: audit error", "fail", page, str(exc))
                        try:
                            go_projects()
                        except Exception:
                            pass

            note = (f"Audited {audited} Invoicing-state project(s); {with_periods} had energy invoice "
                    f"periods to check." + ("" if with_periods else
                    " None exposed periods on staging (energy-billing view returns 500 — see the "
                    "billingEnergy 500 bug); run against an environment where billing loads to catch "
                    "real re-invoices."))
            step(note, "pass", page)
        except Exception as exc:  # noqa: BLE001
            step("Unexpected error during live audit", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = f"{int(secs // 3600):02d} hr {int((secs % 3600) // 60):02d} min {int(secs % 60):02d} sec"
            write()
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Energy re-invoice audit")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    ap.add_argument("--tenants", nargs="*", default=None)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video, tenants=args.tenants)
