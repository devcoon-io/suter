"""
Test case: Create Potential Project - Dehumidification (SET)
Creates a new potential project by filling out the form.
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

# Test configuration
test_name = "Create Potential Project - Dehumidification (SET)"
test_description = "Logs in, navigates to Potential Projects on SET tenant, and creates a new Dehumidification potential project by filling out the project form with address and equipment details"
test_group = "Potential Project"
test_slug = "potential_project_dehum_set"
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
    
    # Generate unique project name with timestamp
    project_name = f"SET_Potential_Project_{datetime.now(UTC).strftime('%d_%m_%H_%M_%S')}"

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
            # Click login button directly
            login_button = page.locator('button[type="submit"]:has-text("login")').first
            login_button.click()
            page.wait_for_timeout(1000)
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
            # Consider login successful if we navigated away from the login form.
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            write_results(results, test_metadata)
            raise

        # Initialize localStorage with required pagination settings to avoid "limit must be positive" errors
        # This is needed because fresh browser contexts don't have these values set
        page.evaluate('''() => {
            // Set default pagination limits for various tables
            localStorage.setItem('opportunitiesLimit', '10');
            localStorage.setItem('ordersLimit', '10');
            localStorage.setItem('projectsLimit', '10');
            localStorage.setItem('proposalsLimit', '10');
            // Set default page sizes
            localStorage.setItem('pageSize', '10');
            localStorage.setItem('rowsPerPage', '10');
        }''')
        page.wait_for_timeout(500)

        def select_set_dropdown():
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            
            # Click SET option
            set_option = page.locator('mat-option:has-text("SET")').first
            set_option.click()
            page.wait_for_timeout(3000)
        
        try:
            retry_step(select_set_dropdown)
            record_step(results, "Selected SET from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected SET from dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def navigate_to_create_opportunity():
            # Navigate directly to create new opportunity page to avoid 500 errors
            page.goto("https://st.sutertechnologies.com/projects/opportunities/opportunity/create/new", wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(3000)
        
        try:
            retry_step(navigate_to_create_opportunity)
            record_step(results, "Navigated to Create Opportunity page", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Create Opportunity page", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_application():
            # Click application dropdown
            app_dropdown = page.locator('mat-select[formcontrolname="costUnitAbacus"], mat-select:has(mat-select-trigger:has-text("Application"))').first
            app_dropdown.click()
            page.wait_for_timeout(1500)
            
            # Wait for dropdown options to be visible and click Dehumidification
            app_option = page.locator('mat-option:has-text("Dehumidification")').first
            app_option.wait_for(state="visible", timeout=5000)
            app_option.click()
            page.wait_for_timeout(3000)
            
            # Dismiss any error dialogs that may appear from background API calls
            try:
                error_close = page.locator('mat-dialog-container button:has-text("×"), button.mat-icon-button:has(mat-icon:has-text("close"))').first
                if error_close.is_visible(timeout=2000):
                    error_close.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
        
        try:
            retry_step(select_application)
            record_step(results, "Selected Dehumidification from application dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Dehumidification from application dropdown", "fail", page, str(exc))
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
        except Exception as exc:
            record_step(results, "Selected Lead source", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def fill_project_form():
            # Dismiss any error dialogs before filling form
            try:
                error_close = page.locator('mat-dialog-container button:has-text("×"), button.mat-icon-button:has(mat-icon:has-text("close"))').first
                if error_close.is_visible(timeout=1000):
                    error_close.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
            
            # Zip code
            zip_input = page.locator('input[formcontrolname="postcode"]').first
            zip_input.fill("5242")
            page.wait_for_timeout(500)
            
            # Town
            town_input = page.locator('input[formcontrolname="town"]').first
            town_input.fill("Lupfig")
            page.wait_for_timeout(500)
            
            # Street
            street_input = page.locator('input[formcontrolname="street"]').first
            street_input.fill("Industriestrasse")
            page.wait_for_timeout(500)
            
            # Name with timestamp for uniqueness
            name_input = page.locator('input[formcontrolname="subName"]').first
            name_input.fill(project_name)
            page.wait_for_timeout(500)
            
            # Check for "Google route unsuccessful!" dialog and close it
            try:
                google_route_ok = page.locator('button:has-text("ok")').first
                if google_route_ok.is_visible(timeout=2000):
                    google_route_ok.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
        
        try:
            retry_step(fill_project_form)
            record_step(results, "Filled project form fields", "pass", page)
        except Exception as exc:
            record_step(results, "Filled project form fields", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_project_contact():
            # Dismiss any error dialogs before selecting contact
            try:
                error_close = page.locator('mat-dialog-container button:has-text("×"), button.mat-icon-button:has(mat-icon:has-text("close"))').first
                if error_close.is_visible(timeout=1000):
                    error_close.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
            
            # Click on Project Contact dropdown
            contact_input = page.locator('input[aria-label="Project Contact"], input[formcontrolname="customer"]').first
            contact_input.click()
            page.wait_for_timeout(2000)
            
            # Select the first option from dropdown
            contact_option = page.locator('mat-option').first
            contact_option.wait_for(state="visible", timeout=5000)
            contact_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_project_contact)
            record_step(results, "Selected Project Contact from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Project Contact from dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_save_button():
            # Dismiss any error dialogs before saving
            try:
                error_close = page.locator('mat-dialog-container button:has-text("×"), button.mat-icon-button:has(mat-icon:has-text("close"))').first
                if error_close.is_visible(timeout=1000):
                    error_close.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
            
            # Click save button
            save_button = page.locator('button:has-text("save")').first
            save_button.wait_for(state="visible", timeout=10000)
            save_button.click()
            page.wait_for_timeout(2000)
            
            # Check if "Are you sure?" dialog appears and click Ok
            try:
                ok_button = page.locator('button:has-text("Ok")').first
                if ok_button.is_visible(timeout=3000):
                    ok_button.click()
                    page.wait_for_timeout(2000)
            except Exception:
                # Dialog didn't appear, continue normally
                pass
        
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

        # Project created - now navigate to Potential Project list to verify
        page.wait_for_timeout(2000)
        
        # Dismiss any error dialogs that may appear after save
        try:
            error_dialog = page.locator('mat-dialog-container:has-text("Error"), div.mat-dialog-container:has-text("Error")').first
            if error_dialog.is_visible(timeout=2000):
                close_button = page.locator('mat-dialog-container button:has-text("×"), mat-dialog-container button.close, mat-dialog-container mat-icon:has-text("close")').first
                if close_button.is_visible(timeout=1000):
                    close_button.click()
                    page.wait_for_timeout(1000)
        except Exception:
            pass
        
        record_step(results, "Clicked Save button successfully", "pass", page)

        def navigate_to_potential_project_list():
            # Navigate to Potential Project list page
            page.goto("https://st.sutertechnologies.com/projects/opportunities", wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(3000)
            
            # Dismiss any error dialogs that may appear
            try:
                error_dialog = page.locator('mat-dialog-container:has-text("Error")').first
                if error_dialog.is_visible(timeout=2000):
                    close_button = page.locator('mat-dialog-container button:has-text("×"), mat-dialog-container mat-icon:has-text("close")').first
                    if close_button.is_visible(timeout=1000):
                        close_button.click()
                        page.wait_for_timeout(1000)
            except Exception:
                pass
        
        try:
            retry_step(navigate_to_potential_project_list)
            record_step(results, "Navigated to Potential Project list", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Potential Project list", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def verify_project_in_list():
            # Wait for table to load
            page.wait_for_timeout(2000)
            
            # Find the first row in the table and check the project name column
            first_row_name = page.locator('tbody tr:first-child td.mat-column-subName b').first
            first_row_name.wait_for(state="visible", timeout=15000)
            
            # Get the text content
            actual_name = first_row_name.text_content().strip()
            
            # Verify project name is in the first row (may have "(undefined)" suffix)
            if project_name not in actual_name:
                raise RuntimeError(f"Project name mismatch. Expected '{project_name}' to be in '{actual_name}'")
        
        try:
            retry_step(verify_project_in_list)
            record_step(results, f"Verified project '{project_name}' appears in Potential Project list", "pass", page)
        except Exception as exc:
            record_step(results, f"Verified project '{project_name}' appears in Potential Project list", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        try:
            # Take final screenshot of the list showing the project
            page.screenshot(path=str(SCREENSHOT_DIR / "final-project-created.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot captured", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise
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
    parser = argparse.ArgumentParser(description="Run Playwright test with optional headless mode")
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
    run_login_flow(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
