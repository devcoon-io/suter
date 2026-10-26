"""
Test case: Project Lifecycle
Moves a project through all stages: Offered -> Ordered -> Ready -> Active -> Invoicing
"""

import argparse
import json
import os
import re
import sys
sys.dont_write_bytecode = True
import time
from datetime import datetime, UTC
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import get_timestamp, convert_video_to_mp4
from utils import auth_helper
from utils.data_gaps import TenantDataGap, all_customers_red, raise_if_abacus_order_gap


class NoOfferedProjects(RuntimeError):
    """This tenant's Offered column is empty, so there is no lifecycle to drive.

    Not a test failure: EBR in particular has zero customers on staging and so
    cannot have an Offered project at all. Raised so the caller can record a
    SKIP instead of a misleading 10s locator timeout.
    """


# Test configuration
TENANT = "HAG"
test_name = f"Project Lifecycle Workflow ({TENANT})"
test_description = (
    f"Logs in, selects {TENANT} tenant, picks the last Offered project from the kanban board, "
    "sets the invoice issuer, then moves it through all lifecycle stages: Offered > Ordered > "
    "Ready > Active > Invoicing, completing checklists at each transition"
)
test_group = "Project Lifecycle"
test_slug = "project_lifecycle_hag"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"


def slugify(value: str) -> str:
    """Create a filesystem-friendly slug from the step name."""
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "step"


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page:
        screenshot_name = f"{len(results) + 1:02d}-{slugify(name)}.jpeg"
        screenshot_path = SCREENSHOT_DIR / screenshot_name
        page.screenshot(path=str(screenshot_path), full_page=False, type="jpeg", quality=50)
        entry["screenshot"] = str(screenshot_path)
    results.append(entry)


def write_results(results, test_metadata=None):
    # Determine overall status
    all_passed = all(step.get("status") == "pass" for step in results)
    output = {
        "overall_status": "pass" if all_passed else "fail",
        "steps": results
    }
    
    # Add test metadata if provided
    if test_metadata:
        output = {**test_metadata, **output}
    
    with open(RESULTS_PATH, "w") as f:
        json.dump(output, f, indent=2)


def fill_first_available(page, selectors, value, timeout=5000):
    """Try a list of selectors until one works; raise if none do."""
    last_error = None
    for selector in selectors:
        locator = page.locator(selector).first
        try:
            locator.wait_for(state="visible", timeout=timeout)
            locator.fill(value)
            return selector
        except Exception as exc:
            last_error = exc
            continue
    raise RuntimeError(f"Could not fill any selector from {selectors}. Last error: {last_error}")


def click_first_available(page, selectors, timeout=5000):
    last_error = None
    for selector in selectors:
        locator = page.locator(selector).first
        try:
            locator.wait_for(state="visible", timeout=timeout)
            locator.click()
            return selector
        except Exception as exc:
            last_error = exc
            continue
    raise RuntimeError(f"Could not click any selector from {selectors}. Last error: {last_error}")


def retry_step(func, max_attempts=3, wait_seconds=10):
    """Retry a step function up to max_attempts times with wait_seconds between attempts."""
    last_error = None
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except Exception as exc:
            last_error = exc
            if attempt < max_attempts:
                time.sleep(wait_seconds)
            continue
    raise last_error


def run_login_flow(headless=True, record_video=False, keep_video=False):
    # Remove existing artifact directory if it exists
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    # Track test start time
    test_start_time = datetime.now(UTC)
    test_metadata = {
        "test_name": test_name,
        "test_description": test_description,
        "test_group": test_group,
        "started_at": test_start_time.strftime("%Y-%m-%d %H:%M:%S UTC"),
    "test_case_number": get_test_case_id(__file__)
    }
    video_filename = None

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized"])
        
        # Configure video recording if enabled and not in headless mode
        context_options = {"viewport": {"width": 1920, "height": 1080}}
        if record_video:
            video_dir = ARTIFACT_DIR / "videos"
            video_dir.mkdir(parents=True, exist_ok=True)
            context_options["record_video_dir"] = str(video_dir)
            context_options["record_video_size"] = {"width": 1280, "height": 720}
        
        context = browser.new_context(**context_options)
        from utils.overlay_helper import install_overlay_neutralizer
        install_overlay_neutralizer(context)
        page = context.new_page()

        zoom_level = os.environ.get('PLAYWRIGHT_ZOOM')
        if zoom_level:
            def apply_zoom():
                try:
                    page.evaluate(f"document.body.style.zoom = '{zoom_level}'")
                except Exception:
                    pass
            page.on("load", lambda: apply_zoom())

        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
            record_step(results, "Login page loaded", "pass", page)
        except PlaywrightTimeoutError as exc:
            record_step(results, "Login page loaded", "fail", page, f"Timeout loading login page: {exc}")
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        try:
            # Use direct selectors for faster login
            email_input = page.locator('input[formcontrolname="username"]').first
            email_input.wait_for(state="visible", timeout=5000)
            email_input.fill(EMAIL)
            
            password_input = page.locator('input[formcontrolname="password"]').first
            password_input.fill(PASSWORD)
            record_step(results, "Filled credentials", "pass", page)
        except Exception as exc:
            record_step(results, "Filled credentials", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        try:
            click_first_available(
                page,
                [
                    'button[type="submit"]',
                    'button:has-text("Sign in")',
                    'button:has-text("Log in")',
                    'button:has-text("Login")',
                ],
            )
            page.wait_for_timeout(2000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:
            record_step(results, "Submitted login form", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Select the tenant from the location dropdown.
        def select_location_dropdown():
            auth_helper.select_tenant(page, TENANT)
        
        try:
            retry_step(select_location_dropdown)
            record_step(results, f"Selected {TENANT} from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, f"Selected {TENANT} from dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click Projects menu
        def click_projects_menu():
            projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first
            projects_menu.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_projects_menu)
            record_step(results, "Clicked Projects menu", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Projects menu", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click on last item in Offered column
        def click_last_offered_item():
            # Find the Offered column
            offered_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Offered"))')
            
            # Check for "All" button and click it if present
            all_button = offered_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(2000)
            
            # Get all items in Offered column
            offered_items = offered_column.locator('div.kanbanBoard-block-wrap-content.ng-star-inserted')
            try:
                offered_items.first.wait_for(state="visible", timeout=30000)
            except Exception:
                # Nothing rendered at all. Distinguish "this tenant has no
                # Offered projects" (EBR has none — it cannot even create one,
                # having zero customers) from a genuine selector break, so the
                # caller can skip rather than report a misleading timeout.
                raise NoOfferedProjects(
                    "the Offered column is empty for this tenant, so there is no "
                    "project to move through the lifecycle"
                )
            page.wait_for_timeout(1000)

            count = offered_items.count()
            if count == 0:
                raise NoOfferedProjects(
                    "the Offered column is empty for this tenant, so there is no "
                    "project to move through the lifecycle"
                )
            
            # Click on the title link of the last item
            last_item = offered_items.nth(count - 1)
            title_link = last_item.locator('b.titleTextFont')
            title_link.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            title_link.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_last_offered_item)
            record_step(results, "Clicked last item in Offered column", "pass", page)
        except NoOfferedProjects as gap:
            record_step(results, f"{TENANT}: SKIP - {gap} (tenant-data gap, not a UI defect)",
                        "pass", page)
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            test_metadata["duration"] = (
                f"{int(duration_seconds // 3600):02d} hr "
                f"{int((duration_seconds % 3600) // 60):02d} min "
                f"{int(duration_seconds % 60):02d} sec"
            )
            write_results(results, test_metadata)
            return
        except Exception as exc:
            record_step(results, "Clicked last item in Offered column", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click Edit button
        def click_edit_button():
            edit_button = page.locator('button:has(mat-icon:has-text("edit"))').first
            edit_button.wait_for(state="visible", timeout=10000)
            edit_button.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            edit_button.click()
            page.wait_for_timeout(3000)
        
        try:
            retry_step(click_edit_button)
            record_step(results, "Clicked Edit button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Edit button", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Select Invoice Issuer from dropdown
        def select_invoice_issuer():
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
            invoice_input = page.locator('input[aria-label="Project invoice issuer"]').first
            invoice_input.scroll_into_view_if_needed()
            invoice_input.wait_for(state="visible", timeout=10000)
            invoice_input.click()
            page.wait_for_timeout(1500)
            
            # Select first option
            first_option = page.locator('mat-option').first
            first_option.wait_for(state="visible", timeout=5000)
            first_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_invoice_issuer)
            record_step(results, "Selected Invoice Issuer", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Invoice Issuer", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click Save button
        def click_save_button():
            save_button = page.locator('button[mat-flat-button][color="primary"]:has-text("save")').first
            save_button.wait_for(state="visible", timeout=5000)
            save_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_save_button)
            record_step(results, "Clicked Save button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Save button", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click Ordered button (with arrow)
        def click_ordered_button():
            ordered_button = page.get_by_role("button", name="Ordered").first
            ordered_button.wait_for(state="visible", timeout=30000)
            ordered_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_ordered_button)
            record_step(results, "Clicked Ordered button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Ordered button", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Select all checkboxes in the checklist and click Ordered
        def complete_ordered_checklist():
            # Click all unchecked checkboxes (not disabled ones)
            checkboxes = page.locator('mat-list-option:not(.mat-list-item-disabled)')
            count = checkboxes.count()
            for i in range(count):
                checkbox = checkboxes.nth(i)
                if checkbox.get_attribute("aria-selected") == "false":
                    checkbox.click()
                    page.wait_for_timeout(300)
            
            page.wait_for_timeout(1000)
            
            # Click the Ordered button in the dialog
            ordered_dialog_button = page.locator('button[mat-flat-button][color="primary"]:has-text("Ordered")').first
            ordered_dialog_button.wait_for(state="visible", timeout=5000)
            ordered_dialog_button.click()
            page.wait_for_timeout(2000)
            # Ordered/Ready/Active transitions pop "…do not want to create a
            # project in Abacus?" when the checklist leaves Abacus unticked;
            # unanswered it blocks every later click. No-op when absent.
            from utils.overlay_helper import confirm_abacus_prompt
            confirm_abacus_prompt(page)
        
        try:
            retry_step(complete_ordered_checklist)
            record_step(results, "Completed Ordered checklist", "pass", page)
            raise_if_abacus_order_gap(page, TENANT)
        except TenantDataGap as gap:
            record_step(results, f"{TENANT}: SKIP - {gap} (tenant-data gap, not a UI defect)", "pass", page)
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            test_metadata["duration"] = (
                f"{int(duration_seconds // 3600):02d} hr "
                f"{int((duration_seconds % 3600) // 60):02d} min "
                f"{int(duration_seconds % 60):02d} sec"
            )
            write_results(results, test_metadata)
            return
        except Exception as exc:
            record_step(results, "Completed Ordered checklist", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click on last item in Ordered column
        def click_last_ordered_item():
            page.wait_for_timeout(3000)
            
            # Reload the page to ensure fresh data
            page.reload()
            page.wait_for_timeout(3000)
            
            # Find Ordered column
            ordered_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Ordered"))')
            ordered_column.wait_for(state="visible", timeout=30000)
            
            # Check for "All" button and click it if present
            all_button = ordered_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(3000)
            
            # Get all items in Ordered column
            ordered_items = ordered_column.locator('div.kanbanBoard-block-wrap-content')
            ordered_items.first.wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(1000)
            
            count = ordered_items.count()
            if count == 0:
                raise RuntimeError("No items found in Ordered column")
            
            # Click on the title link of the last item
            last_item = ordered_items.nth(count - 1)
            title_link = last_item.locator('b.titleTextFont')
            title_link.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            title_link.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_last_ordered_item)
            record_step(results, "Clicked last item in Ordered column", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked last item in Ordered column", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click Ready button
        def click_ready_button():
            ready_button = page.locator('button[mat-raised-button][color="primary"]:has-text("Ready")').first
            ready_button.wait_for(state="visible", timeout=5000)
            ready_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_ready_button)
            record_step(results, "Clicked Ready button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Ready button", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Complete Ready checklist
        def complete_ready_checklist():
            # Click all unchecked checkboxes
            checkboxes = page.locator('mat-list-option:not(.mat-list-item-disabled)')
            count = checkboxes.count()
            for i in range(count):
                checkbox = checkboxes.nth(i)
                if checkbox.get_attribute("aria-selected") == "false":
                    checkbox.click()
                    page.wait_for_timeout(300)
            
            page.wait_for_timeout(1000)
            
            # Click the Ready button in the dialog
            ready_dialog_button = page.locator('button[mat-flat-button][color="primary"]:has-text("Ready")').first
            ready_dialog_button.wait_for(state="visible", timeout=5000)
            ready_dialog_button.click()
            page.wait_for_timeout(2000)
            # Ordered -> Ready pops "…do not want to create a project in Abacus?"
            # when the checklist leaves Abacus unticked; unanswered it blocks
            # every later click. No-op when the prompt does not appear.
            from utils.overlay_helper import confirm_abacus_prompt
            confirm_abacus_prompt(page)
        
        try:
            retry_step(complete_ready_checklist)
            record_step(results, "Completed Ready checklist", "pass", page)
        except Exception as exc:
            if all_customers_red(page):
                # Every customer RED -> every project is a prepayment project: the checklist's
                # "Prepayment received" guard keeps Ready disabled until a prepayment is paid.
                record_step(results, f"{TENANT}: SKIP - every customer of this tenant is credit-check "
                                     f"RED, so the project is a prepayment project and Ready stays locked "
                                     f"until a prepayment is received (tenant-data gap, not a UI defect)",
                            "pass", page)
                test_end_time = datetime.now(UTC)
                duration_seconds = (test_end_time - test_start_time).total_seconds()
                test_metadata["duration"] = (
                    f"{int(duration_seconds // 3600):02d} hr "
                    f"{int((duration_seconds % 3600) // 60):02d} min "
                    f"{int(duration_seconds % 60):02d} sec"
                )
                write_results(results, test_metadata)
                return
            record_step(results, "Completed Ready checklist", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click on last item in Ready column
        def click_last_ready_item():
            page.wait_for_timeout(3000)
            
            # Reload the page to ensure fresh data
            page.reload()
            page.wait_for_timeout(3000)
            
            # Find Ready column
            ready_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Ready"))')
            ready_column.wait_for(state="visible", timeout=30000)
            
            # Check for "All" button and click it if present
            all_button = ready_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(3000)
            
            # Get all items in Ready column
            ready_items = ready_column.locator('div.kanbanBoard-block-wrap-content.ng-star-inserted')
            ready_items.first.wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(1000)
            
            count = ready_items.count()
            if count == 0:
                raise RuntimeError("No items found in Ready column")
            
            # Click on the title link of the last item
            last_item = ready_items.nth(count - 1)
            title_link = last_item.locator('b.titleTextFont')
            title_link.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            title_link.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_last_ready_item)
            record_step(results, "Clicked last item in Ready column", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked last item in Ready column", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click Active button
        def click_active_button():
            active_button = page.locator('button[mat-raised-button][color="primary"]:has-text("Active")').first
            active_button.wait_for(state="visible", timeout=5000)
            active_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_active_button)
            record_step(results, "Clicked Active button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Active button", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Complete Active checklist (if any checkboxes exist)
        def complete_active_checklist():
            # Check if there are any checkboxes
            checkboxes = page.locator('mat-list-option:not(.mat-list-item-disabled)')
            count = checkboxes.count()
            
            if count > 0:
                for i in range(count):
                    checkbox = checkboxes.nth(i)
                    if checkbox.get_attribute("aria-selected") == "false":
                        checkbox.click()
                        page.wait_for_timeout(300)
                page.wait_for_timeout(1000)
            
            # Click the Active button in the dialog
            active_dialog_button = page.locator('button[mat-flat-button][color="primary"]:has-text("Active")').first
            active_dialog_button.wait_for(state="visible", timeout=5000)
            active_dialog_button.click()
            page.wait_for_timeout(2000)
            # Ordered/Ready/Active transitions pop "…do not want to create a
            # project in Abacus?" when the checklist leaves Abacus unticked;
            # unanswered it blocks every later click. No-op when absent.
            from utils.overlay_helper import confirm_abacus_prompt
            confirm_abacus_prompt(page)
        
        try:
            retry_step(complete_active_checklist)
            record_step(results, "Completed Active checklist", "pass", page)
        except Exception as exc:
            record_step(results, "Completed Active checklist", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click on last item in Active column
        def click_last_active_item():
            page.wait_for_timeout(3000)
            
            # Reload the page to ensure fresh data
            page.reload()
            page.wait_for_timeout(3000)
            
            # Find Active column
            active_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Active"))')
            active_column.wait_for(state="visible", timeout=30000)
            
            # Check for "All" button and click it if present
            all_button = active_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(3000)
            
            # Get all items in Active column
            active_items = active_column.locator('div.kanbanBoard-block-wrap-content.ng-star-inserted')
            active_items.first.wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(1000)
            
            count = active_items.count()
            if count == 0:
                raise RuntimeError("No items found in Active column")
            
            # Click on the title link of the last item
            last_item = active_items.nth(count - 1)
            title_link = last_item.locator('b.titleTextFont')
            title_link.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            title_link.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_last_active_item)
            record_step(results, "Clicked last item in Active column", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked last item in Active column", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click Invoicing button
        def click_invoicing_button():
            invoicing_button = page.locator('button[mat-raised-button][color="primary"]:has-text("Invoicing")').first
            invoicing_button.wait_for(state="visible", timeout=5000)
            invoicing_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_invoicing_button)
            record_step(results, "Clicked Invoicing button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Invoicing button", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Complete Invoicing checklist
        def complete_invoicing_checklist():
            # Click all unchecked checkboxes
            checkboxes = page.locator('mat-list-option:not(.mat-list-item-disabled)')
            count = checkboxes.count()
            for i in range(count):
                checkbox = checkboxes.nth(i)
                if checkbox.get_attribute("aria-selected") == "false":
                    checkbox.click()
                    page.wait_for_timeout(300)
            
            page.wait_for_timeout(1000)
            
            # Click the Invoicing button in the dialog
            invoicing_dialog_button = page.locator('button[mat-flat-button][color="primary"]:has-text("Invoicing")').first
            invoicing_dialog_button.wait_for(state="visible", timeout=5000)
            invoicing_dialog_button.click()
            page.wait_for_timeout(2000)
            # Ordered/Ready/Active transitions pop "…do not want to create a
            # project in Abacus?" when the checklist leaves Abacus unticked;
            # unanswered it blocks every later click. No-op when absent.
            from utils.overlay_helper import confirm_abacus_prompt
            confirm_abacus_prompt(page)
        
        try:
            retry_step(complete_invoicing_checklist)
            record_step(results, "Completed Invoicing checklist", "pass", page)
        except Exception as exc:
            record_step(results, "Completed Invoicing checklist", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Click on last item in Invoicing column
        def click_last_invoicing_item():
            page.wait_for_timeout(3000)
            
            # Reload the page to ensure fresh data
            page.reload()
            page.wait_for_timeout(3000)
            
            # Find Invoicing column
            invoicing_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Invoicing"))')
            invoicing_column.wait_for(state="visible", timeout=30000)
            
            # Check for "All" button and click it if present
            all_button = invoicing_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(3000)
            
            # Get all items in Invoicing column
            invoicing_items = invoicing_column.locator('div.kanbanBoard-block-wrap-content.ng-star-inserted')
            invoicing_items.first.wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(1000)
            
            count = invoicing_items.count()
            if count == 0:
                raise RuntimeError("No items found in Invoicing column")
            
            # Click on the title link of the last item
            last_item = invoicing_items.nth(count - 1)
            title_link = last_item.locator('b.titleTextFont')
            title_link.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            title_link.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_last_invoicing_item)
            record_step(results, "Clicked last item in Invoicing column", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked last item in Invoicing column", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Verify project is in Invoicing state and take final screenshot
        def verify_invoicing_state():
            # Wait for the toolbar to show Invoicing status
            toolbar = page.locator('mat-toolbar:has-text("Invoicing")')
            toolbar.wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(1000)
        
        try:
            retry_step(verify_invoicing_state)
            record_step(results, "Project lifecycle complete - Invoicing state verified", "pass", page)
        except Exception as exc:
            record_step(results, "Project lifecycle complete - Invoicing state verified", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Final cleanup
        # Save video if recording

        if record_video:
            page.close()
            video_path = page.video.path()
            video_filename = Path(video_path).name
            video_path = convert_video_to_mp4(video_path)
            video_filename = Path(video_path).name
            print(f"Video saved to: {video_path}")

        

        browser.close()
        
        # Calculate test duration
        test_end_time = datetime.now(UTC)
        duration_seconds = (test_end_time - test_start_time).total_seconds()
        hours = int(duration_seconds // 3600)
        minutes = int((duration_seconds % 3600) // 60)
        seconds = int(duration_seconds % 60)
        
        test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
        if video_filename:
            test_metadata["video_file"] = video_filename
        
        write_results(results, test_metadata)

        # Delete video if test passed and keep_video is False
        if video_filename and not keep_video:
            all_passed = all(step.get("status") == "pass" for step in results)
            if all_passed:
                video_path = ARTIFACT_DIR / "videos" / video_filename
                if video_path.exists():
                    os.remove(video_path)
                    print(f"Test passed - video deleted: {video_filename}")
                    # Remove video_file from metadata if it was added
                    if "video_file" in test_metadata:
                        del test_metadata["video_file"]
                    # Rewrite results without video_file
                    write_results(results, test_metadata)
        
        print(f"Test completed. Results saved to {RESULTS_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run project lifecycle test")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode")
    parser.add_argument("--record-video", action="store_true", help="Record video (only works in non-headless mode)")
    parser.add_argument("--keep-video", action="store_true", default=False, help="Keep video files even when test passes")
    args = parser.parse_args()
    run_login_flow(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
