"""Verify Billing Dashboard project lists on staging.

The 2026-07-03 meeting refers to Projects > Billing Dashboard, not the main
Dashboard's unrelated "Ongoing projects" tile.  This read-only test checks
the three invoice workflows used in that meeting: Initial (including
prepayment), Recurring/follow-up, and Closing/final invoices.

For several tenants it confirms that each workflow renders its paginated
project list, reports a valid total, and exposes the expected first-page
project links.  Empty workflows are accepted when the UI correctly reports
zero projects.
"""

import argparse
import json
import re
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.sync_api import Page, sync_playwright

from config.credentials import EMAIL, PASSWORD
from utils.test_case_id import get_test_case_id

BASE_URL = "https://st.sutertechnologies.com"
BILLING_DASHBOARD_URL = f"{BASE_URL}/projects/billingDashboard"
TENANTS = ("SET", "HAG", "E4R", "HKU")
INVOICE_PHASES = ("Initial Invoice", "Recurring Invoice", "Closing Invoice")

test_name = "Billing Dashboard — Invoice Workflow Project Lists"
test_description = (
    "On staging, verifies for SET, HAG, E4R, and HKU that Billing Dashboard "
    "loads valid Initial, Recurring, and Closing Invoice project lists."
)
test_group = "Dashboard Functionality"
test_slug = "billing_dashboard_project_count"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _record(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page:
        try:
            screenshot = SCREENSHOT_DIR / f"{len(results) + 1:02d}-{_slugify(name)}.jpeg"
            page.screenshot(path=str(screenshot), full_page=False, type="jpeg", quality=50)
            entry["screenshot"] = str(screenshot)
        except Exception:
            pass
    results.append(entry)


def _write_results(results, metadata):
    metadata["duration"] = _duration(metadata.pop("_started"))
    overall = "pass" if all(item["status"] == "pass" for item in results) else "fail"
    RESULTS_PATH.write_text(json.dumps({**metadata, "overall_status": overall, "steps": results}, indent=2))


def _duration(started):
    seconds = int((datetime.now(UTC) - started).total_seconds())
    return f"{seconds // 3600:02d} hr {(seconds % 3600) // 60:02d} min {seconds % 60:02d} sec"


def _select_tenant(page: Page, tenant: str):
    tenant_select = page.locator("app-side-nav-bar mat-select").first
    tenant_select.wait_for(state="visible", timeout=15_000)
    tenant_select.click()
    option = page.get_by_role("option", name=tenant, exact=True)
    option.wait_for(state="visible", timeout=10_000)
    option.click()
    page.wait_for_timeout(1_000)


def _wait_for_billing_list(page: Page):
    paginator = page.locator("app-billing-dashboard mat-paginator").first
    paginator.wait_for(state="visible", timeout=30_000)
    loader = page.locator("app-billing-dashboard mat-progress-bar").first
    if loader.count():
        loader.wait_for(state="hidden", timeout=30_000)
    page.wait_for_function(
        """() => /(?:\\d+\\s*-\\s*\\d+|0)\\s+of\\s+\\d+/.test(
            document.querySelector('app-billing-dashboard mat-paginator')?.textContent || ''
        )""",
        timeout=30_000,
    )
    return paginator


def _select_billing_phase(page: Page, phase: str):
    phase_select = page.locator("app-billing-dashboard mat-toolbar mat-select").first
    phase_select.wait_for(state="visible", timeout=15_000)
    if phase_select.inner_text().strip() != phase:
        phase_select.click()
        option = page.get_by_role("option", name=phase, exact=True)
        option.wait_for(state="visible", timeout=10_000)
        option.click()
    return _wait_for_billing_list(page)


def _billing_phase_observation(page: Page, phase: str):
    paginator = _select_billing_phase(page, phase)
    paginator_text = paginator.inner_text().replace("\n", " ")
    match = re.search(r"(?:\d+\s*-\s*\d+|0)\s+of\s+(\d+)", paginator_text)
    if not match:
        raise RuntimeError(f"{phase} paginator has no project total: {paginator_text!r}")
    total = int(match.group(1))

    project_links = page.locator(
        'app-billing-dashboard tr.mat-row a[href^="/projects/kanbanBoard/"]'
    )
    visible_project_ids = project_links.evaluate_all(
        "links => links.map(link => link.getAttribute('href').split('/').pop().split('?')[0])"
    )
    if total == 0:
        if visible_project_ids:
            raise RuntimeError(f"{phase} reports zero projects but renders project rows")
    else:
        if not visible_project_ids:
            raise RuntimeError(f"{phase} reports {total} projects but renders no project rows")
        if len(visible_project_ids) != len(set(visible_project_ids)):
            raise RuntimeError(f"{phase} first page contains duplicate project links")

    return {"total": total, "visible_rows": len(visible_project_ids)}


def _verify_tenant(page: Page, tenant: str):
    # Tenant switching can return the app to the main Dashboard. Select the
    # tenant there first, then open the Billing Dashboard just as the UI flow
    # in the meeting screenshot does.
    page.goto(f"{BASE_URL}/dashboard", wait_until="domcontentloaded", timeout=20_000)
    _select_tenant(page, tenant)
    page.goto(BILLING_DASHBOARD_URL, wait_until="domcontentloaded", timeout=20_000)
    _wait_for_billing_list(page)
    return {phase: _billing_phase_observation(page, phase) for phase in INVOICE_PHASES}


def run(headless=True, record_video=False, keep_video=False):
    del record_video, keep_video
    if ARTIFACT_DIR.exists():
        shutil.rmtree(ARTIFACT_DIR)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    started = datetime.now(UTC)
    results = []
    metadata = {
        "test_name": test_name,
        "test_description": test_description,
        "test_group": test_group,
        "started_at": started.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "test_case_number": get_test_case_id(__file__),
        "_started": started,
    }

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless, args=["--start-maximized"])
        context = browser.new_context(viewport={"width": 1920, "height": 1080} if headless else None)
        page = context.new_page()
        try:
            page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded", timeout=20_000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]').first.click()
            page.wait_for_url(lambda url: "/login" not in url.lower(), timeout=20_000)
            _record(results, "Logged in to staging", "pass", page)

            for tenant in TENANTS:
                try:
                    observed = _verify_tenant(page, tenant)
                    details = (
                        f"initial={observed['Initial Invoice']['total']} "
                        f"({observed['Initial Invoice']['visible_rows']} rows visible); "
                        f"recurring={observed['Recurring Invoice']['total']} "
                        f"({observed['Recurring Invoice']['visible_rows']} rows visible); "
                        f"closing={observed['Closing Invoice']['total']} "
                        f"({observed['Closing Invoice']['visible_rows']} rows visible)"
                    )
                    _record(
                        results,
                        f"{tenant}: Billing Dashboard invoice workflows load",
                        "pass",
                        page,
                        details,
                    )
                except Exception as exc:  # Keep checking other tenants for a useful report.
                    _record(results, f"{tenant}: verify billing dashboard project count", "fail", page, str(exc))
        except Exception as exc:
            _record(results, "Staging login", "fail", page, str(exc))
        finally:
            try:
                page.screenshot(path=str(SCREENSHOT_DIR / "final-state.jpeg"), full_page=False, type="jpeg", quality=50)
            except Exception:
                pass
            browser.close()
            context.close()
            _write_results(results, metadata)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify staging billing-dashboard project counts")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--record-video", action="store_true")
    parser.add_argument("--keep-video", action="store_true")
    args = parser.parse_args()
    run(**vars(args))
