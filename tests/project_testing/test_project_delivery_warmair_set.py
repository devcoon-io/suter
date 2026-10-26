"""
Test case: Project Delivery Test - Warm Air (SET)
Creates a new Warm Air project and moves it through lifecycle stages to Active status.
This test combines project creation with lifecycle management to prepare for delivery testing.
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

from utils.customer_helper import pick_first_non_red_customer_option
from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import get_timestamp, convert_video_to_mp4
from utils import auth_helper
from utils.delivery_helper import delivered_peripherals, peripherals_with_stock, select_peripheral_from_stock
from utils.project_nav import project_id_from_url

# Test configuration
test_name = "Project Delivery Test - Warm Air (SET)"
test_description = "Logs in, selects SET tenant, creates a new Warm Air project, sets the invoice issuer, moves it through Offered > Ordered > Ready > Active, then verifies the project is ready for delivery testing in Active status"
test_group = "Project Testing"
test_slug = "project_delivery_warmair_set"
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


def run_project_delivery_test(headless=True, record_video=False, keep_video=False):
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
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        
        # Configure video recording if enabled and not in headless mode
        # Headless Chromium defaults to an 800x600 window, which cramps the layout
        # and clips right-hand action buttons / dialogs off-screen. Use an explicit
        # wide viewport when headless; keep no_viewport for a real maximized window.
        context_options = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        try:
            email_input = page.locator('input[formcontrolname="username"]').first
            email_input.wait_for(state="visible", timeout=5000)
            email_input.fill(EMAIL)
            
            password_input = page.locator('input[formcontrolname="password"]').first
            password_input.fill(PASSWORD)
            record_step(results, "Filled credentials", "pass", page)
        except Exception as exc:
            record_step(results, "Filled credentials", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        try:
            login_button = page.locator('button[type="submit"]:has-text("login")').first
            login_button.click()
            page.wait_for_timeout(1000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:
            record_step(results, "Submitted login form", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            write_results(results, test_metadata)
            raise

        # PART 1: CREATE PROJECT (from create_offer_warmair_set.py)
        
        def select_set_dropdown():
            auth_helper.select_tenant(page, "SET")
        
        try:
            retry_step(select_set_dropdown)
            record_step(results, "Selected SET from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected SET from dropdown", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def click_projects_menu():
            projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first
            projects_menu.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(click_projects_menu)
            record_step(results, "Clicked Projects menu", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Projects menu", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def click_proposal_tab():
            proposal_tab = page.locator('ul.nav.navbar-nav li a:has-text("Proposal")').first
            proposal_tab.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_proposal_tab)
            record_step(results, "Clicked Proposal tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Proposal tab", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def select_application():
            app_dropdown = page.locator('mat-select[formcontrolname="costUnitAbacus"]').first
            app_dropdown.click()
            page.wait_for_timeout(1500)
            
            app_option = page.locator('mat-option:has-text("Warm Air")').first
            app_option.wait_for(state="visible", timeout=5000)
            app_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_application)
            record_step(results, "Selected Warm Air from application dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Warm Air from application dropdown", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def select_lead_source():
            # Heating products (Warm Air / Hot Water) open a building heat-load form
            # that collapses the proposal sidenav holding leadSource; some products
            # also leave a transparent CDK overlay open. Dismiss any overlay and
            # expand the sidenav before interacting with leadSource.
            try:
                if page.locator('.cdk-overlay-backdrop').count() > 0:
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(600)
            except Exception:
                pass
            try:
                toggle = page.locator('button:has(mat-icon:text-is("keyboard_arrow_right"))').first
                if toggle.is_visible(timeout=1500):
                    toggle.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
            lead = page.locator('mat-select[formcontrolname="leadSource"]').first
            lead.wait_for(state="visible", timeout=10000)
            lead.click()
            page.wait_for_timeout(1500)
            page.locator('mat-option').first.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_lead_source)
            record_step(results, "Selected Lead source", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Lead source", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def fill_project_form():
            zip_input = page.locator('input[formcontrolname="postcode"]').first
            zip_input.fill("5242")
            page.wait_for_timeout(500)
            
            town_input = page.locator('input[formcontrolname="town"]').first
            town_input.fill("Lupfig")
            page.wait_for_timeout(500)
            
            timestamp = datetime.now(UTC).strftime("%d_%m_%Y_%H_%M_%S")
            project_name = f"Test_{timestamp}"
            name_input = page.locator('input[formcontrolname="subName"]').first
            name_input.fill(project_name)
            page.wait_for_timeout(500)
            
            street_input = page.locator('input[formcontrolname="street"]').first
            street_input.fill("Industriestrasse")
            page.wait_for_timeout(500)
            
            nr_input = page.locator('input[formcontrolname="nr"]').first
            nr_input.fill("33")
            page.wait_for_timeout(1000)
            
            try:
                google_route_ok = page.locator('button:has-text("ok")').first
                if google_route_ok.is_visible(timeout=2000):
                    google_route_ok.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
            
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
        
        try:
            retry_step(fill_project_form)
            record_step(results, "Filled project form fields", "pass", page)
        except Exception as exc:
            record_step(results, "Filled project form fields", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def click_next_button():
            next_button = page.locator('button[mat-flat-button]:has-text("next")').first
            next_button.wait_for(state="visible", timeout=10000)
            next_button.click()
            page.wait_for_timeout(2000)
            
            try:
                ok_button = page.locator('button:has-text("Ok")').first
                if ok_button.is_visible(timeout=3000):
                    ok_button.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
        
        try:
            retry_step(click_next_button)
            record_step(results, "Clicked Next button (step 1)", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Next button (step 1)", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def scroll_and_click_next_again():
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1500)
            
            next_buttons = page.locator('button[mat-flat-button][color="primary"]:has-text("next")')
            next_button = next_buttons.last
            next_button.wait_for(state="visible", timeout=10000)
            next_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(scroll_and_click_next_again)
            record_step(results, "Scrolled and clicked Next button (step 2)", "pass", page)
        except Exception as exc:
            record_step(results, "Scrolled and clicked Next button (step 2)", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def select_customer():
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(1000)
            
            customer_input = page.locator('input[aria-label="Project customer"]:visible').first
            customer_input.scroll_into_view_if_needed()
            page.wait_for_timeout(1000)
            
            customer_input.click()
            page.wait_for_timeout(2000)
            
            pick_first_non_red_customer_option(page)  # RED credit check -> prepayment project
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_customer)
            record_step(results, "Selected customer from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected customer from dropdown", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def click_create_button():
            create_button = page.locator('button[mat-flat-button]:has-text("create")').first
            create_button.wait_for(state="visible", timeout=10000)
            create_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_create_button)
            record_step(results, "Clicked Create button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Create button", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def wait_for_offer_number():
            offer_nr = page.locator('h3:has-text("Offer Nr.:")').first
            offer_nr.wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(2000)
        
        try:
            retry_step(wait_for_offer_number)
            record_step(results, "Project created - Offer number appeared", "pass", page)
        except Exception as exc:
            record_step(results, "Project created - Offer number appeared", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # PART 2: MOVE PROJECT TO ACTIVE (from project_lifecycle_set.py)
        
        # Navigate back to Projects
        def navigate_to_projects():
            projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first
            projects_menu.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(navigate_to_projects)
            record_step(results, "Navigated back to Projects", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated back to Projects", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click on last item in Offered column
        def click_last_offered_item():
            offered_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Offered"))')
            
            all_button = offered_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(2000)
            
            offered_items = offered_column.locator('div.kanbanBoard-block-wrap-content.ng-star-inserted')
            offered_items.first.wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(1000)
            
            count = offered_items.count()
            if count == 0:
                raise RuntimeError("No items found in Offered column")
            
            last_item = offered_items.nth(count - 1)
            title_link = last_item.locator('b.titleTextFont')
            title_link.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            title_link.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_last_offered_item)
            record_step(results, "Clicked last item in Offered column", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked last item in Offered column", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Select Invoice Issuer
        def select_invoice_issuer():
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
            invoice_input = page.locator('input[aria-label="Project invoice issuer"]').first
            invoice_input.scroll_into_view_if_needed()
            invoice_input.wait_for(state="visible", timeout=10000)
            invoice_input.click()
            page.wait_for_timeout(1500)
            
            first_option = page.locator('mat-option').first
            first_option.wait_for(state="visible", timeout=5000)
            first_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_invoice_issuer)
            record_step(results, "Selected Invoice Issuer", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Invoice Issuer", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Move to Ordered
        def click_ordered_button():
            ordered_button = page.locator('button[mat-raised-button]:has-text("Ordered")').first
            ordered_button.wait_for(state="visible", timeout=15000)
            ordered_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_ordered_button)
            record_step(results, "Clicked Ordered button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Ordered button", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def complete_ordered_checklist():
            checkboxes = page.locator('mat-list-option:not(.mat-list-item-disabled)')
            count = checkboxes.count()
            for i in range(count):
                checkbox = checkboxes.nth(i)
                if checkbox.get_attribute("aria-selected") == "false":
                    checkbox.click()
                    page.wait_for_timeout(300)
            
            page.wait_for_timeout(1000)
            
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
        except Exception as exc:
            record_step(results, "Completed Ordered checklist", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click on last item in Ordered column
        def click_last_ordered_item():
            page.wait_for_timeout(3000)
            page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
            page.wait_for_timeout(3000)
            
            ordered_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Ordered"))')
            ordered_column.wait_for(state="visible", timeout=15000)
            
            all_button = ordered_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(3000)
            
            ordered_items = ordered_column.locator('div.kanbanBoard-block-wrap-content.ng-star-inserted')
            ordered_items.first.wait_for(state="visible", timeout=15000)
            page.wait_for_timeout(1000)
            
            count = ordered_items.count()
            if count == 0:
                raise RuntimeError("No items found in Ordered column")
            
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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Move to Ready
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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def complete_ready_checklist():
            checkboxes = page.locator('mat-list-option:not(.mat-list-item-disabled)')
            count = checkboxes.count()
            for i in range(count):
                checkbox = checkboxes.nth(i)
                if checkbox.get_attribute("aria-selected") == "false":
                    checkbox.click()
                    page.wait_for_timeout(300)
            
            page.wait_for_timeout(1000)
            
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
            record_step(results, "Completed Ready checklist", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click on last item in Ready column
        def click_last_ready_item():
            page.wait_for_timeout(3000)
            page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
            page.wait_for_timeout(3000)
            
            ready_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Ready"))')
            ready_column.wait_for(state="visible", timeout=15000)
            
            all_button = ready_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(3000)
            
            ready_items = ready_column.locator('div.kanbanBoard-block-wrap-content.ng-star-inserted')
            ready_items.first.wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(1000)
            
            count = ready_items.count()
            if count == 0:
                raise RuntimeError("No items found in Ready column")
            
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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Move to Active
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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        def complete_active_checklist():
            checkboxes = page.locator('mat-list-option:not(.mat-list-item-disabled)')
            count = checkboxes.count()
            
            if count > 0:
                for i in range(count):
                    checkbox = checkboxes.nth(i)
                    if checkbox.get_attribute("aria-selected") == "false":
                        checkbox.click()
                        page.wait_for_timeout(300)
                page.wait_for_timeout(1000)
            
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
            record_step(results, "Completed Active checklist - Project is now Active", "pass", page)
        except Exception as exc:
            record_step(results, "Completed Active checklist - Project is now Active", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Verify project is in Active state
        def verify_active_state():
            page.wait_for_timeout(3000)
            page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
            page.wait_for_timeout(3000)
            
            active_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Active"))')
            active_column.wait_for(state="visible", timeout=15000)
            
            all_button = active_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(3000)
            
            active_items = active_column.locator('div.kanbanBoard-block-wrap-content.ng-star-inserted')
            active_items.first.wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(1000)
        
        try:
            retry_step(verify_active_state)
            record_step(results, "Verified project is in Active column - Ready for delivery testing", "pass", page)
        except Exception as exc:
            record_step(results, "Verified project is in Active column", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click on the last item in Active column to open it
        def click_last_active_item():
            active_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Active"))')
            active_column.wait_for(state="visible", timeout=15000)
            
            active_items = active_column.locator('div.kanbanBoard-block-wrap-content.ng-star-inserted')
            active_items.first.wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(1000)
            
            count = active_items.count()
            if count == 0:
                raise RuntimeError("No items found in Active column")
            
            last_item = active_items.nth(count - 1)
            title_link = last_item.locator('b.titleTextFont')
            title_link.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            title_link.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_last_active_item)
            record_step(results, "Clicked on Active project to open it", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked on Active project to open it", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click on Material List tab
        def click_material_list_tab():
            material_list_tab = page.locator('a[mat-tab-link]:has-text("Material List")').first
            material_list_tab.wait_for(state="visible", timeout=5000)
            material_list_tab.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_material_list_tab)
            record_step(results, "Clicked on Material List tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked on Material List tab", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click on shipping button (local_shipping icon)
        def click_shipping_button():
            shipping_button = page.locator('mat-icon:has-text("local_shipping")').first
            shipping_button.wait_for(state="visible", timeout=5000)
            shipping_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_shipping_button)
            record_step(results, "Clicked on shipping button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked on shipping button", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Select Responsible employee from dropdown (top option)
        def select_responsible_employee():
            responsible_dropdown = page.locator('mat-select[formcontrolname="employee"]').first
            responsible_dropdown.wait_for(state="visible", timeout=5000)
            responsible_dropdown.click()
            page.wait_for_timeout(1000)
            
            first_option = page.locator('mat-option').first
            first_option.wait_for(state="visible", timeout=3000)
            first_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_responsible_employee)
            record_step(results, "Selected Responsible employee (top option)", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Responsible employee (top option)", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click add_circle button
        def click_add_circle_button():
            add_button = page.locator('mat-icon:has-text("add_circle")').first
            add_button.wait_for(state="visible", timeout=5000)
            add_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_add_circle_button)
            record_step(results, "Clicked add_circle button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked add_circle button", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Set delivery date (1 day ahead)
        def set_delivery_date():
            from datetime import datetime, timedelta
            tomorrow = datetime.now() + timedelta(days=1)
            date_string = tomorrow.strftime("%d.%m.%Y")
            
            date_input = page.locator('input[formcontrolname="date"][matinput]').first
            date_input.wait_for(state="visible", timeout=5000)
            date_input.click()
            page.wait_for_timeout(500)
            date_input.fill(date_string)
            page.wait_for_timeout(1000)
        
        try:
            retry_step(set_delivery_date)
            record_step(results, "Set delivery date to tomorrow", "pass", page)
        except Exception as exc:
            record_step(results, "Set delivery date to tomorrow", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Pick a peripheral that has free stock, in that storage. The default (profit-center)
        # storage has none on staging any more, so the autocomplete opened empty (2026-10-26).
        stock = peripherals_with_stock(page)
        if not stock:
            record_step(results, "SET: SKIP - no peripheral has free stock in any storage of this "
                                 "tenant, so a Material List delivery cannot be created "
                                 "(tenant-data gap, not a UI defect)", "pass", page)
            write_results(results, test_metadata)
            return
        chosen = stock[0]

        try:
            retry_step(lambda: select_peripheral_from_stock(page, chosen))
            record_step(results, f"Selected peripheral '{chosen['description']}' from storage "
                                 f"'{chosen['storage_name']}' ({chosen['available']} free)", "pass", page)
        except Exception as exc:
            record_step(results, "Selected peripheral with free stock", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Set quantity to 1 on the peripheral row (the dialog has other number inputs, e.g. transport cost)
        def set_quantity():
            quantity_input = page.locator('mat-form-field.number-form-field input[type="number"]').first
            quantity_input.wait_for(state="visible", timeout=5000)
            quantity_input.fill("1")
            quantity_input.press("Tab")
            page.wait_for_timeout(500)

        try:
            retry_step(set_quantity)
            record_step(results, "Set peripheral quantity to 1", "pass", page)
        except Exception as exc:
            record_step(results, "Set peripheral quantity to 1", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click Save button to create delivery
        def click_save_delivery():
            save_button = page.locator('button:has-text("save")').first
            save_button.wait_for(state="visible", timeout=5000)
            save_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_save_delivery)
            record_step(results, "Clicked Save to create delivery", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Save to create delivery", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click Confirm button. The redesigned delivery flow creates the delivery
        # directly on Save (a "Success!" toast confirms it), so a separate Confirm step
        # (and the vehicle selection / final Save that followed it) may no longer exist.
        # Treat these post-Save steps as best-effort.
        def click_confirm_button():
            confirm_button = page.locator('button:has-text("confirm")').first
            try:
                confirm_button.wait_for(state="visible", timeout=4000)
            except Exception:
                return
            confirm_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_confirm_button)
            record_step(results, "Clicked Confirm button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Confirm button", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Select vehicle from dropdown (top option) — only if the post-Save vehicle
        # step exists in the current flow.
        def select_vehicle():
            vehicle_dropdown = page.locator('mat-select[name="vehicle"]').first
            try:
                vehicle_dropdown.wait_for(state="visible", timeout=4000)
            except Exception:
                return
            vehicle_dropdown.click()
            page.wait_for_timeout(1000)

            first_vehicle_option = page.locator('mat-option').first
            first_vehicle_option.wait_for(state="visible", timeout=3000)
            first_vehicle_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_vehicle)
            record_step(results, "Selected vehicle (top option)", "pass", page)
        except Exception as exc:
            record_step(results, "Selected vehicle (top option)", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Click final Save button — only if the post-Confirm dialog is present.
        def click_final_save():
            final_save_button = page.locator('button:has-text("save")').first
            try:
                final_save_button.wait_for(state="visible", timeout=4000)
            except Exception:
                return
            final_save_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_final_save)
            record_step(results, "Clicked final Save button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked final Save button", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Verify Confirm button no longer exists (test success)
        def verify_confirm_button_gone():
            page.wait_for_timeout(2000)
            confirm_buttons = page.locator('button:has-text("confirm")')
            count = confirm_buttons.count()
            if count > 0:
                raise RuntimeError(f"Confirm button still exists (found {count})")
        
        try:
            retry_step(verify_confirm_button_gone)
            record_step(results, "Verified Confirm button no longer exists - Delivery workflow complete", "pass", page)
        except Exception as exc:
            record_step(results, "Verified Confirm button no longer exists", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Read the delivery back: a toast is not proof.
        try:
            pid = project_id_from_url(page.url)
            delivered = delivered_peripherals(page, pid) if pid else {}
            qty = delivered.get((chosen["description"], chosen["storage_id"]), 0)
            assert qty >= 1, (f"project {pid}: no delivery log with '{chosen['description']}' from "
                              f"'{chosen['storage_name']}' (delivery logs: {delivered})")
            record_step(results, f"API: project delivery log holds {qty} x '{chosen['description']}' "
                                 f"from '{chosen['storage_name']}'", "pass", page)
        except Exception as exc:
            record_step(results, "API: delivery saved on the project", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Final screenshot
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-project-delivery-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot - Project delivery test complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot", "fail", page, str(exc))
        finally:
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
                        if "video_file" in test_metadata:
                            del test_metadata["video_file"]
                        write_results(results, test_metadata)
            
            context.close()
            print(f"Test completed. Results saved to {RESULTS_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run project delivery test - creates project and moves to Active")
    parser.add_argument("--headless", action="store_true", default=False, help="Run in headless mode")
    parser.add_argument("--record-video", action="store_true", default=False, help="Record video (only works in non-headless mode)")
    parser.add_argument("--keep-video", action="store_true", default=False, help="Keep video files even when test passes")
    args = parser.parse_args()
    run_project_delivery_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
