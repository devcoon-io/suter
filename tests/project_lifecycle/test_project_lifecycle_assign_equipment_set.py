"""
Test case: Project Lifecycle - Assign Equipment with Utilization Verification
Creates a project with equipment (S 50, S 150, G 200) and verifies the utilization counts increase.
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

test_name = "Project Lifecycle - Assign Equipment (SET)"
test_description = "Logs in, selects SET tenant, creates a Warm Air project with S 50, S 150, and G 200 equipment, then navigates to Utilization Planning and verifies that the equipment counts increased in the Warm Air category"
test_group = "Project Lifecycle"
test_slug = "project_lifecycle_assign_equipment_set"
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

    initial_counts = {"S 50": 0, "S 150": 0, "G 200": 0}
    final_counts = {"S 50": 0, "S 150": 0, "G 200": 0}

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized"])
        
        context_options = {"no_viewport": True}
        if record_video and not headless:
            video_dir = ARTIFACT_DIR / "videos"
            video_dir.mkdir(parents=True, exist_ok=True)
            context_options["record_video_dir"] = str(video_dir)
            context_options["record_video_size"] = {"width": 1280, "height": 720}
        
        context = browser.new_context(**context_options)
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

        def click_utilization_planning_button():
            equalizer_button = page.locator('button[routerlink="/projects/utilization"] mat-icon:has-text("equalizer")').first
            equalizer_button.wait_for(state="visible", timeout=5000)
            equalizer_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_utilization_planning_button)
            record_step(results, "Clicked Utilization Planning button (equalizer)", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Utilization Planning button (equalizer)", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_warm_air_category():
            page.wait_for_timeout(4000)
            
            category_dropdown = page.locator('div.mat-form-field-infix:has(mat-label:has-text("Select category"))').first
            category_dropdown.scroll_into_view_if_needed()
            category_dropdown.wait_for(state="visible", timeout=15000)
            category_dropdown.click()
            page.wait_for_timeout(1500)
            
            warm_air_option = page.locator('mat-option span.mat-option-text:has-text("Warm Air")').first
            warm_air_option.wait_for(state="visible", timeout=5000)
            warm_air_option.click()
            page.wait_for_timeout(2000)

            apply_button = page.locator('button[mat-flat-button][color="primary"]:has-text("Apply Filters")').first
            apply_button.wait_for(state="visible", timeout=5000)
            apply_button.click()
            page.wait_for_timeout(2000)

            days_header = page.locator('div.unit-title:has-text("Days")').first
            days_header.wait_for(state="visible", timeout=10000)
        
        try:
            retry_step(select_warm_air_category)
            record_step(results, "Selected Warm Air from category dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Warm Air from category dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def expand_all_chevrons():
            equipment_names = ["S 50", "S 150", "G 200"]
            for equip_name in equipment_names:
                try:
                    node = page.locator(f'div.node-name:has(span:has-text("{equip_name}"))').first
                    chevron_button = node.locator('button[mattreenodetoggle]').first
                    chevron_button.wait_for(state="visible", timeout=5000)
                    chevron_button.click()
                    page.wait_for_timeout(1000)
                    
                    offered_row = page.locator(f'div.node-name:has(span:has-text("Offered"))').first
                    offered_chevron = offered_row.locator('button[mattreenodetoggle]').first
                    if offered_chevron.is_visible():
                        offered_chevron.click()
                        page.wait_for_timeout(1000)
                except Exception:
                    pass
        
        try:
            retry_step(expand_all_chevrons)
            record_step(results, "Expanded chevrons for S 50, S 150, G 200 and Offered rows", "pass", page)
        except Exception as exc:
            record_step(results, "Expanded chevrons for S 50, S 150, G 200 and Offered rows", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def record_initial_counts():
            nonlocal initial_counts
            page.wait_for_timeout(2000)
            
            offered_rows = page.locator('div.mat-tree-node:has(span:has-text("Offered"))')
            row_count = offered_rows.count()
            
            equipment_names = ["S 50", "S 150", "G 200"]
            
            for i, equip_name in enumerate(equipment_names):
                if i < row_count:
                    row = offered_rows.nth(i)
                    count_cell = row.locator('span.count-value').nth(1)
                    try:
                        count_text = count_cell.inner_text(timeout=3000)
                        initial_counts[equip_name] = int(count_text) if count_text.strip() else 0
                    except Exception:
                        initial_counts[equip_name] = 0
            
            return initial_counts
        
        try:
            counts = retry_step(record_initial_counts)
            record_step(results, f"Recorded initial counts - S 50: {counts['S 50']}, S 150: {counts['S 150']}, G 200: {counts['G 200']}", "pass", page)
        except Exception as exc:
            record_step(results, "Recorded initial counts", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_projects_menu_again():
            projects_link = page.locator('a:has-text("Projects")').first
            projects_link.wait_for(state="visible", timeout=5000)
            projects_link.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_projects_menu_again)
            record_step(results, "Clicked Projects link to go back", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Projects link to go back", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_proposal_tab():
            proposal_tab = page.locator('a:has-text("Proposal")').first
            proposal_tab.wait_for(state="visible", timeout=5000)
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
            lead_source_dropdown = page.locator('mat-select[formcontrolname="leadSource"]').first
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
            
            count_input = page.locator('input[formcontrolname="number"]').first
            count_input.wait_for(state="visible", timeout=5000)
            count_input.fill("1")
            page.wait_for_timeout(500)
        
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
            name_inputs = page.locator('input[formcontrolname="name"][type="text"]')
            second_name_input = name_inputs.nth(1)
            second_name_input.wait_for(state="visible", timeout=5000)
            second_name_input.fill("S 150")
            page.wait_for_timeout(500)
            
            subtemplate_dropdowns = page.locator('mat-select[formcontrolname="subTemplate"]')
            second_dropdown = subtemplate_dropdowns.nth(1)
            second_dropdown.wait_for(state="visible", timeout=5000)
            second_dropdown.click()
            page.wait_for_timeout(1000)
            
            s150_option = page.locator('mat-option:has-text("S 150")').first
            s150_option.wait_for(state="visible", timeout=5000)
            s150_option.click()
            page.wait_for_timeout(1000)
            
            count_inputs = page.locator('input[formcontrolname="number"]')
            second_count_input = count_inputs.nth(1)
            second_count_input.wait_for(state="visible", timeout=5000)
            second_count_input.fill("1")
            page.wait_for_timeout(500)
        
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
            page.wait_for_timeout(2000)
        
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
            name_inputs = page.locator('input[formcontrolname="name"][type="text"]')
            third_name_input = name_inputs.nth(2)
            third_name_input.wait_for(state="visible", timeout=5000)
            third_name_input.fill("G 200")
            page.wait_for_timeout(500)
            
            subtemplate_dropdowns = page.locator('mat-select[formcontrolname="subTemplate"]')
            third_dropdown = subtemplate_dropdowns.nth(2)
            third_dropdown.wait_for(state="visible", timeout=5000)
            third_dropdown.click()
            page.wait_for_timeout(1000)
            
            g200_option = page.locator('mat-option:has-text("G 200")').first
            g200_option.wait_for(state="visible", timeout=5000)
            g200_option.click()
            page.wait_for_timeout(1000)
            
            count_inputs = page.locator('input[formcontrolname="number"]')
            third_count_input = count_inputs.nth(2)
            third_count_input.wait_for(state="visible", timeout=5000)
            third_count_input.fill("1")
            page.wait_for_timeout(500)
        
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
            zip_input = page.locator('input[formcontrolname="postcode"]').first
            zip_input.fill("5242")
            page.wait_for_timeout(500)
            
            town_input = page.locator('input[formcontrolname="town"]').first
            town_input.fill("Lupfig")
            page.wait_for_timeout(500)
            
            timestamp = datetime.now(UTC).strftime("%d_%m_%Y_%H_%M_%S")
            project_name = f"Test_Equipment_{timestamp}"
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

        def navigate_back_to_projects():
            projects_link = page.locator('a:has-text("Projects")').first
            projects_link.wait_for(state="visible", timeout=5000)
            projects_link.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(navigate_back_to_projects)
            record_step(results, "Navigated back to Projects", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated back to Projects", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def click_utilization_planning_button_again():
            equalizer_button = page.locator('button[routerlink="/projects/utilization"] mat-icon:has-text("equalizer")').first
            equalizer_button.wait_for(state="visible", timeout=5000)
            equalizer_button.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_utilization_planning_button_again)
            record_step(results, "Clicked Utilization Planning button again", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Utilization Planning button again", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def select_warm_air_category_again():
            page.wait_for_timeout(4000)
            
            category_dropdown = page.locator('div.mat-form-field-infix:has(mat-label:has-text("Select category"))').first
            category_dropdown.scroll_into_view_if_needed()
            category_dropdown.wait_for(state="visible", timeout=15000)
            category_dropdown.click()
            page.wait_for_timeout(1500)
            
            warm_air_option = page.locator('mat-option span.mat-option-text:has-text("Warm Air")').first
            warm_air_option.wait_for(state="visible", timeout=5000)
            warm_air_option.click()
            page.wait_for_timeout(2000)

            apply_button = page.locator('button[mat-flat-button][color="primary"]:has-text("Apply Filters")').first
            apply_button.wait_for(state="visible", timeout=5000)
            apply_button.click()
            page.wait_for_timeout(2000)

            days_header = page.locator('div.unit-title:has-text("Days")').first
            days_header.wait_for(state="visible", timeout=10000)
        
        try:
            retry_step(select_warm_air_category_again)
            record_step(results, "Selected Warm Air from category dropdown again", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Warm Air from category dropdown again", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def expand_all_chevrons_again():
            equipment_names = ["S 50", "S 150", "G 200"]
            for equip_name in equipment_names:
                try:
                    node = page.locator(f'div.node-name:has(span:has-text("{equip_name}"))').first
                    chevron_button = node.locator('button[mattreenodetoggle]').first
                    chevron_button.wait_for(state="visible", timeout=5000)
                    chevron_button.click()
                    page.wait_for_timeout(1000)
                    
                    offered_row = page.locator(f'div.node-name:has(span:has-text("Offered"))').first
                    offered_chevron = offered_row.locator('button[mattreenodetoggle]').first
                    if offered_chevron.is_visible():
                        offered_chevron.click()
                        page.wait_for_timeout(1000)
                except Exception:
                    pass
        
        try:
            retry_step(expand_all_chevrons_again)
            record_step(results, "Expanded chevrons for S 50, S 150, G 200 and Offered rows again", "pass", page)
        except Exception as exc:
            record_step(results, "Expanded chevrons for S 50, S 150, G 200 and Offered rows again", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        def record_final_counts_and_verify():
            nonlocal final_counts
            page.wait_for_timeout(2000)
            
            offered_rows = page.locator('div.mat-tree-node:has(span:has-text("Offered"))')
            row_count = offered_rows.count()
            
            equipment_names = ["S 50", "S 150", "G 200"]
            
            for i, equip_name in enumerate(equipment_names):
                if i < row_count:
                    row = offered_rows.nth(i)
                    count_cell = row.locator('span.count-value').nth(1)
                    try:
                        count_text = count_cell.inner_text(timeout=3000)
                        final_counts[equip_name] = int(count_text) if count_text.strip() else 0
                    except Exception:
                        final_counts[equip_name] = 0
            
            all_increased = True
            for equip_name in equipment_names:
                expected = initial_counts[equip_name] + 1
                actual = final_counts[equip_name]
                if actual != expected:
                    all_increased = False
            
            return all_increased
        
        try:
            verification_passed = retry_step(record_final_counts_and_verify)
            
            details = f"Initial: S 50={initial_counts['S 50']}, S 150={initial_counts['S 150']}, G 200={initial_counts['G 200']} | "
            details += f"Final: S 50={final_counts['S 50']}, S 150={final_counts['S 150']}, G 200={final_counts['G 200']}"
            
            if verification_passed:
                record_step(results, f"Verification PASSED - All counts increased by 1. {details}", "pass", page)
            else:
                record_step(results, f"Verification FAILED - Counts did not increase as expected. {details}", "fail", page)
        except Exception as exc:
            record_step(results, "Record final counts and verify", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-verification.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot captured", "fail", page, str(exc))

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
    parser = argparse.ArgumentParser(description="Run project lifecycle equipment assignment test with utilization verification")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode")
    parser.add_argument("--record-video", action="store_true", help="Record video (only works in non-headless mode)")
    parser.add_argument("--keep-video", action="store_true", default=False, help="Keep video files even when test passes")
    args = parser.parse_args()
    run_login_flow(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
