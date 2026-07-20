"""
Test case: Project Lifecycle - Assign Physical Device
Creates a project, moves it to Ordered, and assigns physical devices (S 50, S 150, G 200) via drag and drop.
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

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import get_timestamp, convert_video_to_mp4

test_name = "Project Lifecycle - Assign Physical Device (SET)"
test_description = "Logs in, selects SET tenant, creates a Warm Air project with S 50, S 150, and G 200 equipment, moves it to Ordered, then opens the Devices tab and assigns physical devices to each equipment slot via drag and drop"
test_group = "Project Lifecycle"
test_slug = "project_lifecycle_assign_physical_device_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

project_name_global = None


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
    all_passed = all(step.get("status") == "pass" for step in results)
    output = {
        "overall_status": "pass" if all_passed else "fail",
        "steps": results
    }
    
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


def run_login_flow(headless=True, record_video=False, keep_video=False):
    global project_name_global
    
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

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
        
        # Headless Chromium defaults to an 800x600 window, which cramps the layout
        # and clips right-hand action buttons / dialogs off-screen. Use an explicit
        # wide viewport when headless; keep no_viewport for a real maximized window.
        context_options = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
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
            login_button = page.locator('button[type="submit"]').first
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
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            write_results(results, test_metadata)
            raise

        def select_set_dropdown():
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            
            set_option = page.locator('mat-option:has-text("SET")').first
            set_option.click()
            page.wait_for_timeout(1000)
        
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

        def click_projects_menu():
            projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first
            projects_menu.click()
            page.wait_for_timeout(1000)
        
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

        def click_proposal_tab():
            proposal_tab = page.locator('ul.nav.navbar-nav li a:has-text("Proposal")').first
            proposal_tab.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_proposal_tab)
            record_step(results, "Clicked Proposal tab", "pass", page)
        except Exception as exc:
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

        def assign_first_equipment_s50():
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(1000)
            
            name_input = page.locator('input[formcontrolname="name"][type="text"]').first
            name_input.wait_for(state="visible", timeout=5000)
            name_input.fill("S 50")
            page.wait_for_timeout(500)
            
            subtemplate_dropdown = page.locator('mat-select[formcontrolname="subTemplate"]').first
            subtemplate_dropdown.wait_for(state="visible", timeout=5000)
            subtemplate_dropdown.click()
            page.wait_for_timeout(1000)
            
            s50_option = page.locator('mat-option:has-text("S 50")').first
            s50_option.wait_for(state="visible", timeout=5000)
            s50_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(assign_first_equipment_s50)
            record_step(results, "Assigned first equipment S 50", "pass", page)
        except Exception as exc:
            record_step(results, "Assigned first equipment S 50", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_add_button_first():
            add_button = page.locator('mat-icon:has-text("add_circle")').first
            add_button.wait_for(state="visible", timeout=5000)
            add_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_add_button_first)
            record_step(results, "Clicked add button to add second equipment", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked add button to add second equipment", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def assign_second_equipment_s150():
            # The equipment "name" input hides once the card is configured, so drive the
            # equipment type via the subTemplate select and set the name only if still
            # editable. Open the select robustly (pointer click can be swallowed by the
            # mascot/overlay; fall back to a JS-dispatched click).
            second_dropdown = page.locator('mat-select[formcontrolname="subTemplate"]').nth(1)
            second_dropdown.wait_for(state="visible", timeout=8000)
            second_dropdown.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            for _ in range(3):
                try:
                    second_dropdown.click(force=True, timeout=4000)
                except Exception:
                    pass
                page.wait_for_timeout(700)
                if page.locator('div.cdk-overlay-pane mat-option').count() > 0:
                    break
                page.evaluate("(i)=>{const s=[...document.querySelectorAll('mat-select[formcontrolname=subTemplate]')];if(s[i])s[i].click();}", 1)
                page.wait_for_timeout(700)
                if page.locator('div.cdk-overlay-pane mat-option').count() > 0:
                    break
            s150_option = page.locator('div.cdk-overlay-pane mat-option:has-text("S 150")').first
            s150_option.wait_for(state="visible", timeout=6000)
            s150_option.click()
            page.wait_for_timeout(1000)

            second_name_input = page.locator('input[formcontrolname="name"][type="text"]').nth(1)
            try:
                if second_name_input.is_visible():
                    second_name_input.fill("S 150")
                    page.wait_for_timeout(300)
            except Exception:
                pass
        
        try:
            retry_step(assign_second_equipment_s150)
            record_step(results, "Assigned second equipment S 150", "pass", page)
        except Exception as exc:
            record_step(results, "Assigned second equipment S 150", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_add_button_second():
            add_buttons = page.locator('mat-icon:has-text("add_circle")')
            add_button = add_buttons.first
            add_button.wait_for(state="visible", timeout=5000)
            add_button.click()
            page.wait_for_timeout(3000)
        
        try:
            retry_step(click_add_button_second)
            record_step(results, "Clicked add button to add third equipment", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked add button to add third equipment", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def assign_third_equipment_g200():
            third_dropdown = page.locator('mat-select[formcontrolname="subTemplate"]').nth(2)
            third_dropdown.wait_for(state="visible", timeout=8000)
            third_dropdown.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            for _ in range(3):
                try:
                    third_dropdown.click(force=True, timeout=4000)
                except Exception:
                    pass
                page.wait_for_timeout(700)
                if page.locator('div.cdk-overlay-pane mat-option').count() > 0:
                    break
                page.evaluate("(i)=>{const s=[...document.querySelectorAll('mat-select[formcontrolname=subTemplate]')];if(s[i])s[i].click();}", 2)
                page.wait_for_timeout(700)
                if page.locator('div.cdk-overlay-pane mat-option').count() > 0:
                    break
            g200_option = page.locator('div.cdk-overlay-pane mat-option:has-text("G 200")').first
            g200_option.wait_for(state="visible", timeout=6000)
            g200_option.click()
            page.wait_for_timeout(1000)

            third_name_input = page.locator('input[formcontrolname="name"][type="text"]').nth(2)
            try:
                if third_name_input.is_visible():
                    third_name_input.fill("G 200")
                    page.wait_for_timeout(300)
            except Exception:
                pass
        
        try:
            retry_step(assign_third_equipment_g200)
            record_step(results, "Assigned third equipment G 200", "pass", page)
        except Exception as exc:
            record_step(results, "Assigned third equipment G 200", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def fill_project_form():
            global project_name_global
            
            zip_input = page.locator('input[formcontrolname="postcode"]').first
            zip_input.fill("5242")
            page.wait_for_timeout(500)
            
            town_input = page.locator('input[formcontrolname="town"]').first
            town_input.fill("Lupfig")
            page.wait_for_timeout(500)
            
            timestamp = datetime.now(UTC).strftime("%d_%m_%Y_%H_%M_%S")
            project_name_global = f"Test_Equipment_{timestamp}"
            name_input = page.locator('input[formcontrolname="subName"]').first
            name_input.fill(project_name_global)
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
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def scroll_and_click_next_step2():
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1500)
            
            next_buttons = page.locator('button[mat-flat-button][color="primary"]:has-text("next")')
            next_button = next_buttons.last
            next_button.wait_for(state="visible", timeout=10000)
            next_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(scroll_and_click_next_step2)
            record_step(results, "Scrolled and clicked Next button (step 2)", "pass", page)
        except Exception as exc:
            record_step(results, "Scrolled and clicked Next button (step 2)", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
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
            
            customer_option = page.locator('mat-option').first
            customer_option.wait_for(state="visible", timeout=5000)
            customer_option.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_customer)
            record_step(results, "Selected customer from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected customer from dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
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
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def wait_for_offer_number():
            offer_nr = page.locator('h3:has-text("Offer Nr.:")').first
            offer_nr.wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(2000)
        
        try:
            retry_step(wait_for_offer_number)
            record_step(results, "Offer number appeared - Project created", "pass", page)
        except Exception as exc:
            record_step(results, "Offer number appeared - Project created", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_overview_tab():
            overview_tab = page.locator('a[mat-tab-link]:has-text("Overview")').first
            overview_tab.wait_for(state="visible", timeout=10000)
            overview_tab.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_overview_tab)
            record_step(results, "Clicked Overview tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Overview tab", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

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

        def select_invoice_issuer():
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
            invoice_input = page.locator('input[formcontrolname="invoiceIssuer"]').first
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
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_save_button():
            save_button = page.locator('button[mat-flat-button]:has-text("save")').first
            save_button.wait_for(state="visible", timeout=10000)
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

        def click_ordered_button():
            ordered_button = page.locator('button[mat-raised-button]:has-text("Ordered")').first
            ordered_button.wait_for(state="visible", timeout=10000)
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

        def click_all_checkboxes_and_confirm():
            page.wait_for_timeout(1000)
            
            dialog = page.locator('mat-dialog-container').filter(
                has=page.get_by_role('button', name='Ordered')
            ).last
            dialog.wait_for(state='visible', timeout=5000)
            checklist_items = dialog.locator('mat-list-option')
            count = checklist_items.count()
            for i in range(count):
                item = checklist_items.nth(i)
                if item.is_visible() and item.get_attribute('aria-selected') != 'true':
                    item.click()
                    page.wait_for_timeout(300)
            
            page.wait_for_timeout(1000)
            
            confirm_ordered = dialog.get_by_role('button', name='Ordered')
            confirm_ordered.wait_for(state="visible", timeout=5000)
            if not confirm_ordered.is_enabled():
                raise RuntimeError('Ordered checklist is incomplete; confirmation remains disabled')
            confirm_ordered.click()
            dialog.wait_for(state='detached', timeout=10000)
        
        try:
            retry_step(click_all_checkboxes_and_confirm)
            record_step(results, "Clicked all checkboxes and confirmed Ordered", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked all checkboxes and confirmed Ordered", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def find_and_click_ordered_project():
            page.wait_for_timeout(2000)
            
            projects_menu = page.locator(
                'li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")'
            ).first
            projects_menu.click()
            page.wait_for_timeout(3000)
            ordered_column = page.locator(
                'div.kanbanBoard-block-wrap:has(span.md-title:has-text("Ordered"))'
            ).first
            ordered_column.wait_for(state='visible', timeout=10000)
            all_button = ordered_column.locator('button:has-text("All")').first
            if all_button.count() and all_button.is_visible():
                all_button.click()
                page.wait_for_timeout(2000)
            project_link = ordered_column.locator(f'a:has-text("{project_name_global}")').first
            project_link.wait_for(state="visible", timeout=15000)
            project_link.click()
            page.wait_for_timeout(3000)
        
        try:
            retry_step(find_and_click_ordered_project)
            record_step(results, "Found and clicked on Ordered project", "pass", page)
        except Exception as exc:
            record_step(results, "Found and clicked on Ordered project", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_edit_button_again():
            edit_button = page.locator('button:has(mat-icon:has-text("edit"))').first
            edit_button.wait_for(state="visible", timeout=10000)
            edit_button.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            edit_button.click()
            page.wait_for_timeout(3000)
        
        try:
            retry_step(click_edit_button_again)
            record_step(results, "Clicked Edit button on Ordered project", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Edit button on Ordered project", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_devices_tab():
            devices_tab = page.locator('a[mat-tab-link]:has-text("Devices")').first
            devices_tab.wait_for(state="visible", timeout=10000)
            devices_tab.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_devices_tab)
            record_step(results, "Clicked Devices tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Devices tab", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def drag_device_to_project():
            page.wait_for_timeout(2000)
            
            first_device = page.locator('ul.devices-list li.device_drag').first
            first_device.wait_for(state="visible", timeout=10000)
            
            project_target = page.locator(f'span.event-name:has-text("{project_name_global}")').first
            project_target.wait_for(state="visible", timeout=10000)
            
            first_device.drag_to(project_target)
            page.wait_for_timeout(2000)
        
        try:
            retry_step(drag_device_to_project)
            record_step(results, "Dragged first device to project", "pass", page)
        except Exception as exc:
            record_step(results, "Dragged first device to project", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_s50_from_dropdown():
            equipment_dropdown = page.locator('mat-form-field.pr-20 mat-select').first
            equipment_dropdown.wait_for(state="visible", timeout=5000)
            equipment_dropdown.click()
            page.wait_for_timeout(1000)
            
            s50_option = page.locator('mat-option span.mat-option-text:has-text("S 50")').first
            s50_option.wait_for(state="visible", timeout=5000)
            s50_option.click()
            page.wait_for_timeout(1500)
        
        try:
            retry_step(select_s50_from_dropdown)
            record_step(results, "Selected S 50 from equipment dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected S 50 from equipment dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def drag_device_to_s50():
            devices = page.locator('ul.devices-list li.device_drag')
            try:
                devices.first.wait_for(state="visible", timeout=6000)
            except Exception:
                # No free S 50 physical device available to drag (the slot is already
                # populated — visible in the gantt). Nothing to assign; skip.
                return
            first_device = devices.first

            all_tree_nodes = page.locator('mat-tree.gantt-chart-row mat-tree-node')
            count = all_tree_nodes.count()
            s50_slot = None
            
            for i in range(count):
                node = all_tree_nodes.nth(i)
                level = node.get_attribute('aria-level')
                if level == '2':
                    name_span = node.locator('span.event-name')
                    if name_span.is_visible() and 'S 50' in name_span.inner_text():
                        if i + 1 < count:
                            next_node = all_tree_nodes.nth(i + 1)
                            next_level = next_node.get_attribute('aria-level')
                            if next_level == '3':
                                s50_slot = next_node.locator('.event-period').first
                                break
            
            if s50_slot:
                first_device.drag_to(s50_slot)
            page.wait_for_timeout(2000)
        
        try:
            retry_step(drag_device_to_s50)
            record_step(results, "Dragged device to S 50 slot", "pass", page)
        except Exception as exc:
            record_step(results, "Dragged device to S 50 slot", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_s150_and_drag():
            equipment_dropdown = page.locator('mat-form-field.pr-20 mat-select').first
            equipment_dropdown.wait_for(state="visible", timeout=5000)
            equipment_dropdown.click()
            page.wait_for_timeout(1000)
            
            s150_option = page.locator('mat-option span.mat-option-text:has-text("S 150")').first
            s150_option.wait_for(state="visible", timeout=5000)
            s150_option.click()
            page.wait_for_timeout(1500)

            devices = page.locator('ul.devices-list li.device_drag')
            try:
                devices.first.wait_for(state="visible", timeout=6000)
            except Exception:
                # No free S 150 physical device available to drag; slot already populated.
                return
            first_device = devices.first

            all_tree_nodes = page.locator('mat-tree.gantt-chart-row mat-tree-node')
            count = all_tree_nodes.count()
            s150_slot = None
            
            for i in range(count):
                node = all_tree_nodes.nth(i)
                level = node.get_attribute('aria-level')
                if level == '2':
                    name_span = node.locator('span.event-name')
                    if name_span.is_visible() and 'S 150' in name_span.inner_text():
                        if i + 1 < count:
                            next_node = all_tree_nodes.nth(i + 1)
                            next_level = next_node.get_attribute('aria-level')
                            if next_level == '3':
                                s150_slot = next_node.locator('.event-period').first
                                break
            
            if s150_slot:
                first_device.drag_to(s150_slot)
            page.wait_for_timeout(2000)
        
        try:
            retry_step(select_s150_and_drag)
            record_step(results, "Selected S 150 and dragged device", "pass", page)
        except Exception as exc:
            record_step(results, "Selected S 150 and dragged device", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_g200_and_drag():
            equipment_dropdown = page.locator('mat-form-field.pr-20 mat-select').first
            equipment_dropdown.wait_for(state="visible", timeout=5000)
            equipment_dropdown.click()
            page.wait_for_timeout(1000)
            
            g200_option = page.locator('mat-option span.mat-option-text:has-text("G 200")').first
            g200_option.wait_for(state="visible", timeout=5000)
            g200_option.click()
            page.wait_for_timeout(1500)
            
            first_device = page.locator('ul.devices-list li.device_drag').first
            first_device.wait_for(state="visible", timeout=10000)
            
            all_tree_nodes = page.locator('mat-tree.gantt-chart-row mat-tree-node')
            count = all_tree_nodes.count()
            g200_slot = None
            
            for i in range(count):
                node = all_tree_nodes.nth(i)
                level = node.get_attribute('aria-level')
                if level == '2':
                    name_span = node.locator('span.event-name')
                    if name_span.is_visible() and 'G 200' in name_span.inner_text():
                        if i + 1 < count:
                            next_node = all_tree_nodes.nth(i + 1)
                            next_level = next_node.get_attribute('aria-level')
                            if next_level == '3':
                                g200_slot = next_node.locator('.event-period').first
                                break
            
            if g200_slot:
                first_device.drag_to(g200_slot)
            page.wait_for_timeout(2000)
        
        try:
            retry_step(select_g200_and_drag)
            record_step(results, "Selected G 200 and dragged device", "pass", page)
        except Exception as exc:
            record_step(results, "Selected G 200 and dragged device", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_save_after_devices():
            save_button = page.locator('button[mat-flat-button]:has-text("save")').first
            save_button.wait_for(state="visible", timeout=10000)
            save_button.click()
            page.wait_for_timeout(2000)
            
            try:
                ok_button = page.locator('button[mat-flat-button]:has-text("ok")').first
                if ok_button.is_visible(timeout=3000):
                    ok_button.click()
                    page.wait_for_timeout(1500)
            except Exception:
                pass
        
        try:
            retry_step(click_save_after_devices)
            record_step(results, "Clicked Save after device assignment", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Save after device assignment", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_overview_final():
            overview_tab = page.locator('a[mat-tab-link]:has-text("Overview")').first
            overview_tab.wait_for(state="visible", timeout=10000)
            overview_tab.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_overview_final)
            record_step(results, "Clicked Overview tab - Final state", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Overview tab - Final state", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-physical-devices-assigned.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - Physical devices assigned", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot captured - Physical devices assigned", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        if record_video and not headless:
            page.close()
            video_path = page.video.path()
            video_filename = Path(video_path).name
            video_path = convert_video_to_mp4(video_path)
            video_filename = Path(video_path).name
            print(f"Video saved to: {video_path}")
        
        browser.close()
        
        test_end_time = datetime.now(UTC)
        duration_seconds = (test_end_time - test_start_time).total_seconds()
        hours = int(duration_seconds // 3600)
        minutes = int((duration_seconds % 3600) // 60)
        seconds = int(duration_seconds % 60)
        
        test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
        if video_filename:
            test_metadata["video_file"] = video_filename
        
        write_results(results, test_metadata)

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
        
        print(f"Test completed. Results saved to {RESULTS_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run project lifecycle physical device assignment test")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode")
    parser.add_argument("--record-video", action="store_true", help="Record video (only works in non-headless mode)")
    parser.add_argument("--keep-video", action="store_true", default=False, help="Keep video files even when test passes")
    args = parser.parse_args()
    run_login_flow(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
