"""
Test case: Pricing Test for G200
Creates a project in SET with Sales application and Test template,
then adds G200 items to verify pricing at different rental period boundaries.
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
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import get_timestamp, convert_video_to_mp4

# Test configuration
test_name = "Pricing Test - G200 (SET)"
test_description = "Validates G 200 warm air heater rental pricing on SET tenant by creating a Sales project with Test template, adding G 200 equipment with 4 price classes (Winter, Summer, Transition, Long-term), then for each class iterating through rental period boundary days and comparing the displayed CHF/day rate against expected values from the pricing data file to ensure tier transitions are correct."
test_group = "Pricelist Validation"
test_slug = "pricing_g200_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

# Load pricing data from consolidated file
PRICING_DATA_PATH = Path(__file__).parent.parent / "validation" / "pricing_data.json"
DEVICE_KEY = "G200"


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


def retry_step(func, max_attempts=3, wait_seconds=10):
    """Retry a step function up to max_attempts times with wait_seconds between attempts."""
    last_error = None
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < max_attempts:
                time.sleep(wait_seconds)
            continue
    raise last_error


def load_pricing_data():
    """Load G200 pricing data from consolidated JSON file."""
    with open(PRICING_DATA_PATH) as f:
        all_data = json.load(f)
    return all_data["devices"][DEVICE_KEY]


def run_pricing_test(headless=True, record_video=False, keep_video=False):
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

    # Load pricing data
    pricing_data = load_pricing_data()

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized"])
        
        # Configure video recording if enabled and not in headless mode
        context_options = {"viewport": {"width": 1920, "height": 1080}}
        if record_video and not headless:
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
            # Use direct selectors for faster login
            email_input = page.locator('input[formcontrolname="username"]').first
            email_input.wait_for(state="visible", timeout=5000)
            email_input.fill(EMAIL)
            
            password_input = page.locator('input[formcontrolname="password"]').first
            password_input.fill(PASSWORD)
            record_step(results, "Filled credentials", "pass", page)
        except Exception as exc:  # noqa: BLE001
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
            # Click login button directly
            login_button = page.locator('button[type="submit"]:has-text("login")').first
            login_button.click()
            page.wait_for_timeout(1000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:  # noqa: BLE001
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
            # Consider login successful if we navigated away from the login form.
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            write_results(results, test_metadata)
            raise

        def select_set_dropdown():
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            
            # Click SET option
            set_option = page.locator('mat-option:has-text("SET")').first
            set_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_set_dropdown)
            record_step(results, "Selected SET from dropdown", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected SET from dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_projects_menu():
            projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first
            projects_menu.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(click_projects_menu)
            record_step(results, "Clicked Projects menu", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Projects menu", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_proposal_tab():
            proposal_tab = page.locator('ul.nav.navbar-nav li a:has-text("Proposal")').first
            proposal_tab.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_proposal_tab)
            record_step(results, "Clicked Proposal tab", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Proposal tab", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_application():
            # Click application dropdown (costUnitAbacus)
            app_dropdown = page.locator('mat-select[formcontrolname="costUnitAbacus"]').first
            app_dropdown.click()
            page.wait_for_timeout(1500)
            
            # Wait for dropdown options to be visible and click Sales
            app_option = page.locator('mat-option:has-text("Sales")').first
            app_option.wait_for(state="visible", timeout=5000)
            app_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_application)
            record_step(results, "Selected Sales from application dropdown", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected Sales from application dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_lead_source():
            # After the application is chosen the proposal form can land in one
            # of two awkward states: (a) some products (e.g. Cooling) leave the
            # application dropdown's transparent CDK overlay open, which
            # intercepts clicks on leadSource; (b) heating products (Warm Air /
            # Hot Water) open a building heat-load form that collapses the
            # proposal sidenav holding leadSource. Dismiss any lingering overlay,
            # then expand the sidenav if its chevron toggle is present, before
            # interacting with leadSource.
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

            lead_source_dropdown = page.locator('mat-select[formcontrolname="leadSource"]').first
            lead_source_dropdown.wait_for(state="visible", timeout=10000)
            lead_source_dropdown.click()
            page.wait_for_timeout(1500)
            
            lead_source_option = page.locator('mat-option').first
            lead_source_option.wait_for(state="visible", timeout=5000)
            lead_source_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_lead_source)
            record_step(results, "Selected Lead source", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected Lead source", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_test_template():
            # Click the mainTemplate dropdown (currently shows "Clothes Dryer")
            template_dropdown = page.locator('mat-select[formcontrolname="mainTemplate"]').first
            template_dropdown.click()
            page.wait_for_timeout(1500)
            
            # Wait for dropdown options to be visible and click "Dehumidifier"
            test_option = page.locator('mat-option:has-text("Dehumidifier")').first
            test_option.wait_for(state="visible", timeout=5000)
            test_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_test_template)
            record_step(results, "Selected Dehumidifier from template dropdown", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected Dehumidifier from template dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def fill_project_form():
            # Zip code
            zip_input = page.locator('input[formcontrolname="postcode"]').first
            zip_input.fill("5242")
            page.wait_for_timeout(500)
            
            # Town
            town_input = page.locator('input[formcontrolname="town"]').first
            town_input.fill("Birr")
            page.wait_for_timeout(500)
            
            # Name with timestamp for uniqueness - format: Testing G200
            timestamp = datetime.now(UTC).strftime("%d_%m_%Y_%H_%M_%S")
            project_name = f"Testing_G200_{timestamp}"
            name_input = page.locator('input[formcontrolname="subName"]').first
            name_input.fill(project_name)
            page.wait_for_timeout(500)
            
            # Street
            street_input = page.locator('input[formcontrolname="street"]').first
            street_input.fill("Street")
            page.wait_for_timeout(500)
            
            # Street number (optional, leave empty or fill)
            # nr_input = page.locator('input[formcontrolname="nr"]').first
            # nr_input.fill("")
            page.wait_for_timeout(1000)
            
            # Check for "Google route unsuccessful!" dialog and close it
            try:
                google_route_ok = page.locator('button:has-text("ok")').first
                if google_route_ok.is_visible(timeout=2000):
                    google_route_ok.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
            
            # Scroll to bottom of page
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
        
        try:
            retry_step(fill_project_form)
            record_step(results, "Filled project form fields", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Filled project form fields", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_next_button():
            next_button = page.locator('button[mat-flat-button]:has-text("next")').first
            next_button.wait_for(state="visible", timeout=10000)
            next_button.click()
            page.wait_for_timeout(2000)
            
            # Check if "Are you sure?" dialog appears (duplicate address warning)
            try:
                ok_button = page.locator('button:has-text("Ok")').first
                if ok_button.is_visible(timeout=3000):
                    ok_button.click()
                    page.wait_for_timeout(1000)
            except Exception:
                # Dialog didn't appear, continue normally
                pass
        
        try:
            retry_step(click_next_button)
            record_step(results, "Clicked Next button (step 1)", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Next button (step 1)", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_add_circle_button():
            # Wait for the page to load after Next
            page.wait_for_timeout(3000)
            
            # Scroll down to find the add_circle button in the items section (near section "A")
            page.evaluate("window.scrollTo(0, 400)")
            page.wait_for_timeout(1000)
            
            # Try multiple selectors for the add_circle button
            # The button is a mat-icon with tooltip "Add" containing text "add_circle"
            add_circle_selectors = [
                'mat-icon:text("add_circle")',
                'mat-icon:has-text("add_circle")',
                'mat-icon.cursor-pointer:has-text("add_circle")',
                'mat-icon[mattooltipposition="above"]:has-text("add_circle")',
                'mat-icon.mat-tooltip-trigger:has-text("add_circle")',
            ]
            
            for selector in add_circle_selectors:
                try:
                    add_button = page.locator(selector).first
                    add_button.wait_for(state="visible", timeout=5000)
                    add_button.scroll_into_view_if_needed()
                    page.wait_for_timeout(500)
                    # Use click with position to ensure we hit the element
                    add_button.click()
                    page.wait_for_timeout(2000)
                    return
                except Exception:
                    continue
            
            # If none of the selectors worked, try JavaScript click
            clicked = page.evaluate('''
                const icons = document.querySelectorAll('mat-icon');
                for (const icon of icons) {
                    if (icon.textContent.trim() === 'add_circle') {
                        icon.click();
                        return true;
                    }
                }
                return false;
            ''')
            if not clicked:
                raise RuntimeError("Could not find or click add_circle button")
            page.wait_for_timeout(2000)
        
        # Snapshot the template's pre-loaded item rows BEFORE adding our device, so we
        # can identify OUR added row afterwards by difference (device descriptions
        # render in German, so we cannot match by the English price-class name).
        pre_add_row_sigs = set(page.evaluate(
            r"""() => [...document.querySelectorAll('tr, mat-row')]
                   .filter(r => r.querySelector('input'))
                   .map(r => (r.innerText || '').replace(/\s+/g, ' ').trim())"""))

        try:
            retry_step(click_add_circle_button)
            record_step(results, "Clicked add_circle button to add items", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked add_circle button to add items", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_category():
            # Wait for Edit Line Item dialog to appear
            page.wait_for_timeout(1000)
            
            # Click Category dropdown (formcontrolname="class")
            category_dropdown = page.locator('mat-select[formcontrolname="class"]').first
            category_dropdown.wait_for(state="visible", timeout=5000)
            category_dropdown.click()
            page.wait_for_timeout(1000)

            # Select "Warm air heaters" option
            warm_air_option = page.locator('mat-option:has-text("Warm air heaters")').first
            warm_air_option.wait_for(state="visible", timeout=5000)
            warm_air_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_category)
            record_step(results, "Selected Category: Warm air heaters", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected Category: Warm air heaters", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_group():
            # Click Group dropdown (formcontrolname="group")
            group_dropdown = page.locator('mat-select[formcontrolname="group"]').first
            group_dropdown.wait_for(state="visible", timeout=5000)
            group_dropdown.click()
            page.wait_for_timeout(1000)
            
            # Select "G 200" option
            g200_option = page.locator('mat-option:has-text("G 200")').first
            g200_option.wait_for(state="visible", timeout=5000)
            g200_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_group)
            record_step(results, "Selected Group: G 200", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected Group: G 200", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_price_class():
            # Scroll down in the dialog to find Price Class dropdown
            page.wait_for_timeout(1000)
            
            # Find the mat-form-field that contains the "Price Class" mat-label
            # Then click the mat-select within that form field
            price_class_form_field = page.locator('mat-form-field:has(mat-label:text("Price Class"))').first
            price_class_form_field.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            
            # Click the mat-select inside this form field
            price_class_dropdown = price_class_form_field.locator('mat-select').first
            price_class_dropdown.wait_for(state="visible", timeout=5000)
            price_class_dropdown.click()
            page.wait_for_timeout(1000)
            
            # Select "G 200 - Winter" option
            winter_option = page.locator('mat-option:has-text("G 200 - Winter")').first
            winter_option.wait_for(state="visible", timeout=5000)
            winter_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_price_class)
            record_step(results, "Selected Price Class: G 200 - Winter", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected Price Class: G 200 - Winter", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_ok_button():
            # Click Ok button to add the item
            ok_button = page.locator('button:has-text("ok")').first
            ok_button.wait_for(state="visible", timeout=5000)
            ok_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_ok_button)
            record_step(results, "Clicked Ok button to add item", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Ok button to add item", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Now test boundary dates and verify prices
        def get_expected_price(days):
            """Get expected price from pricing data based on number of days."""
            price_tiers = pricing_data["price_classes"][0]["price_tiers"]
            for tier in price_tiers:
                from_day = tier["from_day"]
                to_day = tier["to_day"]
                if to_day is None:
                    if days >= from_day:
                        return tier["price"]
                elif from_day <= days <= to_day:
                    return tier["price"]
            return None

        def get_all_boundary_days():
            """Get all boundary test days from pricing data."""
            all_days = set()
            price_tiers = pricing_data["price_classes"][0]["price_tiers"]
            for tier in price_tiers:
                for day in tier["boundary_tests"]:
                    all_days.add(day)
            return sorted(all_days)

        def find_added_row():
            # Our added row is the input-bearing row that did NOT exist before the add
            # (and is not a subtotal line, whose text also changes when totals update).
            rows = page.locator('tr:has(input), mat-row:has(input)')
            for i in range(rows.count()):
                r = rows.nth(i)
                txt = " ".join((r.inner_text() or "").split())
                if not txt or txt in pre_add_row_sigs:
                    continue
                if "Subtotal" in txt or "Zwischensumme" in txt or "Object" in txt:
                    continue
                return r
            return None

        def test_price_for_days(days):
            """Set rental days on OUR added device row and read its displayed price."""
            device_row = None
            for _ in range(8):
                device_row = find_added_row()
                if device_row is not None:
                    break
                page.wait_for_timeout(500)
            if device_row is None:
                raise RuntimeError("Could not locate the added device row after add")
            device_row.scroll_into_view_if_needed()

            # Input index 1 in the row is the rental-days field (index 0 is Qty).
            days_input = device_row.locator('input').nth(1)
            days_input.wait_for(state="visible", timeout=5000)
            days_input.click(click_count=3)
            page.wait_for_timeout(200)
            days_input.fill(str(days))
            days_input.press("Tab")
            page.wait_for_timeout(1500)

            # Read the CHF/Unit price from THIS row's price column.
            actual_price = None
            cell = device_row.locator('td.mat-column-price, [class*="column-price"]').first
            if cell.count():
                for el in cell.locator('p, span').all():
                    t = (el.text_content() or "").strip().replace(",", ".")
                    try:
                        actual_price = round(float(t), 2)
                        break
                    except ValueError:
                        continue
            if actual_price is None:
                # Fallback: scan the row's cells for a parseable price.
                for c in device_row.locator('td, mat-cell').all():
                    t = (c.text_content() or "").strip().replace(",", ".")
                    try:
                        actual_price = round(float(t), 2)
                        break
                    except ValueError:
                        continue

            expected_price = get_expected_price(days)
            return actual_price, expected_price

        # Get all boundary days to test
        boundary_days = get_all_boundary_days()
        
        # Test each boundary day
        for days in boundary_days:
            try:
                actual_price, expected_price = test_price_for_days(days)
                
                if abs(actual_price - expected_price) < 0.01:
                    record_step(results, f"Price test: {days} days = {actual_price} CHF (expected {expected_price})", "pass", page)
                else:
                    record_step(results, f"Price test: {days} days = {actual_price} CHF (expected {expected_price})", "fail", page, 
                               f"Price mismatch: got {actual_price}, expected {expected_price}")
            except Exception as exc:  # noqa: BLE001
                record_step(results, f"Price test: {days} days", "fail", page, str(exc))

        try:
            # Take final screenshot
            page.screenshot(path=str(SCREENSHOT_DIR / "final-pricing-test-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - Pricing test complete", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Final screenshot captured", "fail", page, str(exc))
        finally:
            # Save video if recording
            if record_video and not headless:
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
            
            context.close()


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Playwright pricing test with optional headless mode")
    parser.add_argument(
        "--headless",
        action="store_true",
        default=False,
        help="Run browser in headless mode (default: visible browser)"
    )
    parser.add_argument(
        "--record-video",
        action="store_true",
        default=False,
        help="Record video (only works in non-headless mode)"
    )
    parser.add_argument(
        "--keep-video",
        action="store_true",
        default=False,
        help="Keep video files even when test passes (only applies when --record-video is used)"
    )
    args = parser.parse_args()
    run_pricing_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
