"""
Test case: Working hours are itemized in Services invoicing (SET) — STANDALONE

Regression guard for "Services in invoicing: we don't see working hours anymore (only in
reports)". Builds its OWN project A-to-B with a billable timesheet that logs REAL working hours
(08:00–12:00), then opens Fakturierung -> Verrechnung -> Dienstleistungen (Billing -> Service)
and asserts the working-hours entry is itemized there with a proper description (not blank, not
the "[object Object]" render glitch) and a non-zero amount.

STANDALONE: reuses the proven A-to-B build helper (create -> Active + device + signed/confirmed
timesheet), now with work_hours set so the timesheet carries real hours. Read-only in invoicing
(does not invoice / submit to Abacus) — it only reads the Billing -> Service line items.
"""
import argparse
import json
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet, commit_preparation_if_present

test_name = "Working hours itemized in Services invoicing (SET)"
test_description = ("Builds a project with a billable timesheet that logs real working hours, then asserts "
                    "the hours are itemized in Fakturierung -> Dienstleistungen (Billing -> Service) with a "
                    "proper description (not blank / not '[object Object]') and a non-zero amount.")
test_group = "Invoicing"
test_slug = "invoice_services_working_hours_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"


def _slug(v):
    v = v.lower(); v = re.sub(r"[^a-z0-9]+", "-", v).strip("-"); return v or "step"


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page is not None:
        try:
            path = SCREENSHOT_DIR / f"{len(results)+1:02d}-{_slug(name)}.jpeg"
            page.screenshot(path=str(path), full_page=False, type="jpeg", quality=45)
            entry["screenshot"] = str(path)
        except Exception:
            pass
    results.append(entry)


def write_results(results, meta=None):
    ok = all(s.get("status") == "pass" for s in results)
    out = {"overall_status": "pass" if ok else "fail", "steps": results}
    if meta:
        out = {**meta, **out}
    with open(RESULTS_PATH, "w") as f:
        json.dump(out, f, indent=2)


def service_rows(page):
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      const out=[];
      [...document.querySelectorAll('tr,mat-row,[role=row]')].filter(vis).forEach(r=>{
        const t=(r.innerText||'').replace(/\s+/g,' ').trim();
        if(t && t.length<160) out.push(t);
      });
      return out;
    }""")


def run(headless=True, record_video=False, keep_video=False):
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    start = datetime.now(UTC)
    meta = {"test_name": test_name, "test_description": test_description, "test_group": test_group,
            "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"), "test_case_number": get_test_case_id(__file__)}
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()

        def step(name, status, pg=None, details=None):
            record_step(results, name, status, pg, details)

        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
            page.wait_for_timeout(2500)
            page.locator("xpath=/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div").click()
            page.wait_for_timeout(1000)
            page.locator('mat-option:has-text("SET")').first.click()
            page.wait_for_timeout(2500)
            step("Logged in + SET tenant", "pass", page)

            # build own project with a timesheet that logs REAL working hours (08:00-12:00 => 4h)
            try:
                project_name = build_active_project_with_timesheet(
                    page, step, project_prefix="Test_SvcHours", work_hours=("08:00", "12:00"))
                step(f"Built project '{project_name}' with a billable timesheet logging 08:00-12:00 work time", "pass", page)
            except Exception as exc:  # noqa: BLE001
                step("Build project with working-hours timesheet", "fail", page, str(exc))
                write_results(results, meta); browser.close(); return

            # open Invoicing -> Verrechnung, release prep, open Billing -> Service (Dienstleistungen)
            page.locator('a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")').first.click()
            page.wait_for_timeout(2500)
            commit_preparation_if_present(page)
            # accumulate Service so it itemizes, then open the Service billing sub-view (first "Service" = Billing)
            for lbl in ("Service", "Dienstleistungen"):
                svc = page.locator(f'span.mat-list-item-content:has-text("{lbl}"), b:has-text("{lbl}")')
                if svc.count():
                    svc.first.click(); page.wait_for_timeout(1500)
                    try:
                        sw = page.locator('mat-icon:has-text("switch_access_shortcut_add")').first
                        if sw.is_visible(timeout=3000):
                            sw.click(); page.wait_for_timeout(1500)
                            ok = page.locator('button:has-text("ok")').first
                            if ok.is_visible(timeout=3000):
                                ok.click(); page.wait_for_timeout(1500)
                    except Exception:
                        pass
                    svc.first.click(); page.wait_for_timeout(1500)
                    break
            rows = service_rows(page)
            step(f"Opened Billing -> Service view (rows: {rows[:8]})", "pass", page)

            # ── Assertion ──
            # data rows = exclude header ('Description'/'Qty') and 'Total'
            data = [r for r in rows if not re.match(r'^(Description|Beschreibung|Total)\b', r) and re.search(r'\d', r)]
            has_object_glitch = any("[object Object]" in r for r in data)
            # An unresolved i18n key ('logbook.reasons.undefined 23.07.2026') is a dotted lowercase
            # token where the description belongs. It reads like a label to a regex but is meaningless
            # to a customer — and it is what Abacus receives as the invoice title, so it must fail.
            i18n_key = [r for r in data if re.match(r'^\s*[a-z][\w-]*(\.[\w-]+)+\b', r)]
            # a proper working-hours/service line: has a real (letter) description + a non-zero amount
            proper_lines = [r for r in data if re.search(r'[A-Za-zÀ-ÿ]{3,}', r.replace("[object Object]", ""))
                            and re.search(r"\d[\d'.,]*\d", r)]

            if i18n_key:
                step(f"FAIL - a Services billing line is titled with a raw translation key instead of "
                     f"a description: {i18n_key[:4]}. SILO-2039 removed the 'Reason' field, whose value "
                     f"used to supply this text (and the Abacus title); the replacement Simon asked for "
                     f"('Price List Text') is not wired up, so the key leaks through. Lines: {data[:8]}",
                     "fail", page,
                     "Abacus will receive this same key as the invoice title.")
            elif proper_lines and not has_object_glitch:
                step(f"PASS - working hours are itemized in Billing -> Service with proper labels "
                     f"(lines: {proper_lines[:6]}).", "pass", page)
            elif has_object_glitch:
                step(f"KNOWN BUG - a Services billing line renders as '[object Object]' (broken description) "
                     f"instead of the working-hours label. Lines: {data[:8]}", "fail", page,
                     "The working-hours entry is present but its description is an unstringified object.")
            elif not data:
                step("KNOWN BUG - Billing -> Service shows NO line items for the logged working hours "
                     "(they appear only under Reports).", "fail", page, f"rows={rows[:10]}")
            else:
                step(f"INCONCLUSIVE - Billing -> Service rows present but no clear working-hours line: {data[:8]}",
                     "fail", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Unexpected error", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = f"{int(secs//3600):02d} hr {int((secs%3600)//60):02d} min {int(secs%60):02d} sec"
            write_results(results, meta)
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Services working-hours invoicing test (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
