"""
Test case: EN (Dehumidification) project appears in the Billing Dashboard (SET) — STANDALONE

Regression guard for "Billing Dashboard: projects are missing, EN projects mainly". Builds its
OWN EN project from the ground up (application = Dehumidification, which is what makes an EN-prefix
project — there is NO "Energy" application), drives it to Active with a billable timesheet, then
opens the Billing Dashboard and asserts the freshly-built EN project appears there. If EN projects
are dropped from the dashboard, it won't show.

STANDALONE: reuses the parametrized A-to-B build helper with application="Dehumidification" and
assign_device=False (the Dehumidification create form has no S 150 sub-template, so no device is
assigned — billing comes from the timesheet).

⚠️ NEEDS A DAYTIME RUN. Two staging caveats block it at night:
  1) the nightly CRM cron fails Offered→Ordered transfers (every A-to-B build dies at "did not move
     to Ordered"); and
  2) the Dehumidification device-less lifecycle (does it reach Active without a device?) is
     UNVALIDATED — it must be confirmed on a live daytime walk-through and this build adjusted if
     Dehumidification requires a device or extra step. Until then this is a scaffold.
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
from utils import auth_helper
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet, commit_preparation_if_present

test_name = "EN (Dehumidification) project appears in Billing Dashboard (SET)"
test_description = ("Builds an EN (Dehumidification) project from scratch to Active with a billable "
                    "timesheet, then asserts it appears in the Billing Dashboard (regression for EN "
                    "projects missing from the dashboard).")
test_group = "Invoicing"
test_slug = "billing_dashboard_en_project_set"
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
    dash_responses = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()
        page.on("response", lambda r: dash_responses.append(r)
                if "billingDashboard" in r.url and r.request.method == "GET" else None)

        def step(name, status, pg=None, details=None):
            record_step(results, name, status, pg, details)

        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
            page.wait_for_timeout(2500)
            auth_helper.select_tenant(page, "SET")
            step("Logged in + SET tenant", "pass", page)

            # Build an EN (Dehumidification, no device) project AND a WL (Warm Air) CONTROL, both to
            # the SAME state (Active + billable timesheet). Comparing them isolates a type-specific
            # bug from a mere state requirement: if WL shows in the dashboard but EN doesn't, EN is
            # being dropped (the bug); if neither shows, the dashboard just needs a further state.
            try:
                en_name = build_active_project_with_timesheet(
                    page, step, project_prefix="Test_ENDash",
                    application="Dehumidification", assign_device=False)
                step(f"Built EN (Dehumidification) project '{en_name}' (Active + billable timesheet)", "pass", page)
            except Exception as exc:  # noqa: BLE001
                step("Build EN (Dehumidification) project A-to-B", "fail", page, str(exc))
                write_results(results, meta); browser.close(); return
            # reset navigation before the 2nd build — building two projects back-to-back in one
            # session otherwise leaves us on the 1st project's page and the create form isn't found.
            try:
                page.reload(wait_until="domcontentloaded"); page.wait_for_timeout(3500)
            except Exception:
                pass
            try:
                wl_name = build_active_project_with_timesheet(
                    page, step, project_prefix="Test_WLctrl",
                    application="Warm Air", assign_device=True)
                step(f"Built WL (Warm Air) CONTROL project '{wl_name}' (Active + billable timesheet)", "pass", page)
            except Exception as exc:  # noqa: BLE001
                step("Build WL control project A-to-B", "fail", page, str(exc))
                wl_name = None

            # open the Billing Dashboard and look for both projects
            page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
            page.wait_for_timeout(1500)
            bd = page.locator('ul.nav.navbar-nav li a:has-text("Billing Dashboard"), '
                              'a:has-text("Billing Dashboard"), a:has-text("Abrechnungs-Dashboard")').first
            bd.wait_for(state="visible", timeout=10000)
            dash_responses.clear()
            bd.click(); page.wait_for_timeout(4000)
            step("Opened Billing Dashboard", "pass", page)

            def present(name):
                """Search the dashboard for the project and read the API answer.

                The dashboard is paginated (10 rows of ~140 on SET), so a new project is
                usually not on page 1; reading the page body missed it. The search box is
                wired to (keyup), so fill() + End fires exactly one query for the name.
                """
                if not name:
                    return None
                from urllib.parse import unquote
                box = page.locator('app-billing-dashboard .filter-block input[type="text"]').first
                box.wait_for(state="visible", timeout=15000)
                box.fill(name)
                with page.expect_response(
                        lambda r: "billingDashboardByQuery" in r.url and r.request.method == "GET"
                        and name in unquote(r.url), timeout=60000) as resp_info:
                    box.press("End")
                if not resp_info.value.ok:
                    raise AssertionError(f"billingDashboardByQuery returned HTTP {resp_info.value.status}")
                found = name in resp_info.value.text()
                if found:
                    page.locator(f'text={name}').first.wait_for(state="visible", timeout=15000)
                return found

            en_in = present(en_name)
            wl_in = present(wl_name)
            step(f"Dashboard presence — EN '{en_name}': {en_in} | WL '{wl_name}': {wl_in}", "pass", page)

            if en_in:
                step("PASS - the EN project appears in the Billing Dashboard; EN projects are not dropped.",
                     "pass", page)
            elif wl_in and not en_in:
                step("BUG CONFIRMED - the WL control appears in the Billing Dashboard but the EN "
                     "(Dehumidification) project does NOT — EN projects are dropped from the dashboard.",
                     "fail", page)
            elif wl_name and not wl_in and not en_in:
                step("INCONCLUSIVE - neither the EN nor the WL control appears; the dashboard needs the "
                     "project in a further billing state (Rechnungsstellung), not just Active. Advance both "
                     "to invoicing state and re-check.", "fail", page)
            else:
                step(f"INCONCLUSIVE - EN absent and WL control unavailable (EN={en_in}, WL={wl_in}).", "fail", page)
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
    ap = argparse.ArgumentParser(description="Billing Dashboard EN-project test (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
