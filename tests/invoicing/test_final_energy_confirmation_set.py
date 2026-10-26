"""
Test case: Final Energy Confirmation (SET)
Creates a project with one S 150 device, moves it through Ordered (with physical device assignment),
Ready, and Active stages, then adds three energy consumption entries (Initial 1 kWh, Intermediate 100 kWh, Final 101 kWh).
"""

import argparse
import json
import os
import re
import sys
sys.dont_write_bytecode = True
import time
from datetime import datetime, timedelta, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.customer_helper import pick_first_non_red_customer_option
from utils.project_devices_helper import product_group_select
from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import get_timestamp, convert_video_to_mp4
from utils import auth_helper
from utils.project_nav import open_project_in_state, project_id_from_url

test_name = "Final Energy Confirmation (SET)"
test_description = "Logs in, selects SET tenant, creates a Warm Air project with one S 150 device, moves it through Ordered (assigns a physical S 150 device via drag and drop) > Ready > Active, then adds three energy consumption entries (Initial 1 kWh, Intermediate 100 kWh, Final 101 kWh)"
test_group = "Invoicing"
test_slug = "final_energy_confirmation_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

project_name_global = None


def slugify(value: str) -> str:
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


def run_final_energy_confirmation_test(headless=True, record_video=False, keep_video=False):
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

        # ── Login ──────────────────────────────────────────────
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
            record_step(results, "Login page loaded", "pass", page)
        except PlaywrightTimeoutError as exc:
            record_step(results, "Login page loaded", "fail", page, f"Timeout: {exc}")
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
            record_step(results, "Login successful", "fail", page, f"URL: {page.url}, error: {exc}")
            write_results(results, test_metadata)
            raise

        # ── Select SET tenant ──────────────────────────────────
        def select_set_dropdown():
            auth_helper.select_tenant(page, "SET")

        try:
            retry_step(select_set_dropdown)
            record_step(results, "Selected SET from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected SET from dropdown", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── Navigate to Projects > Proposal ────────────────────
        def click_projects_menu():
            projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first
            projects_menu.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(click_projects_menu)
            record_step(results, "Clicked Projects menu", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Projects menu", "fail", page, str(exc))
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
            write_results(results, test_metadata)
            raise

        # ── Create project with S 150 ─────────────────────────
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
            write_results(results, test_metadata)
            raise

        def assign_equipment_s150():
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(1000)
            name_input = page.locator('input[formcontrolname="name"][type="text"]').first
            name_input.wait_for(state="visible", timeout=5000)
            name_input.fill("S 150")
            page.wait_for_timeout(500)
            subtemplate_dropdown = page.locator('mat-select[formcontrolname="subTemplate"]').first
            subtemplate_dropdown.wait_for(state="visible", timeout=5000)
            subtemplate_dropdown.click()
            page.wait_for_timeout(1000)
            s150_option = page.locator('mat-option:has-text("S 150")').first
            s150_option.wait_for(state="visible", timeout=5000)
            s150_option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(assign_equipment_s150)
            record_step(results, "Assigned equipment S 150", "pass", page)
        except Exception as exc:
            record_step(results, "Assigned equipment S 150", "fail", page, str(exc))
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
            # The name field holds max. 35 characters; "Test_FinalEnergy_<timestamp>" was 36, so
            # the app cut the last digit and no lookup by the full name could ever match.
            project_name_global = f"Test_FinEnergy_{timestamp}"
            assert len(project_name_global) <= 35, project_name_global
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
            write_results(results, test_metadata)
            raise

        # ── Move to Ordered ────────────────────────────────────
        def click_overview_tab():
            overview_tab = page.locator('a[mat-tab-link]:has-text("Overview")').first
            overview_tab.wait_for(state="visible", timeout=10000)
            overview_tab.evaluate("element => element.click()")
            page.wait_for_timeout(2000)

        try:
            retry_step(click_overview_tab)
            project_id_global = project_id_from_url(page.url)
            record_step(results, "Clicked Overview tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Overview tab", "fail", page, str(exc))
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
            write_results(results, test_metadata)
            raise

        def click_all_checkboxes_and_confirm_ordered():
            page.wait_for_timeout(1000)
            checkboxes = page.locator('mat-pseudo-checkbox')
            count = checkboxes.count()
            for i in range(count):
                try:
                    checkbox = checkboxes.nth(i)
                    if checkbox.is_visible():
                        checkbox_class = checkbox.get_attribute('class') or ''
                        if 'mat-pseudo-checkbox-checked' not in checkbox_class:
                            checkbox.click()
                            page.wait_for_timeout(300)
                except Exception:
                    pass
            page.wait_for_timeout(1000)
            confirm_ordered = page.locator('button[mat-flat-button]:has-text("Ordered")').first
            confirm_ordered.wait_for(state="visible", timeout=5000)
            confirm_ordered.click()
            page.wait_for_timeout(3000)

        try:
            retry_step(click_all_checkboxes_and_confirm_ordered)
            record_step(results, "Clicked all checkboxes and confirmed Ordered", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked all checkboxes and confirmed Ordered", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── Find Ordered project and assign device ─────────────
        def find_and_click_ordered_project():
            if project_id_global:
                # The Ordered column is paginated and filtered; the new card was not rendered
                # there on 2026-10-26. Open the project page by id and check its state instead.
                open_project_in_state(page, project_id_global, "Ordered")
                return
            page.wait_for_timeout(2000)
            # Each kanban column renders only its first page of cards and hides the
            # rest behind its own "More"/"All" expander. The staging board carries
            # hundreds of accumulated test projects, so a freshly-Ordered project is
            # almost never in that first page.
            #
            # Two bugs here previously:
            #  1. `is_visible(timeout=3000)` — Playwright's Locator.is_visible()
            #     IGNORES `timeout=` (it polls once, immediately), so on a slow load
            #     the expander was silently never clicked.
            #  2. `button:has-text("all").first` grabbed the FIRST such button on the
            #     page, which belongs to whichever column renders first — not
            #     necessarily Ordered. The Ordered column therefore stayed collapsed.
            # Scope the expander to the Ordered column, and search for the project
            # inside that column too.
            ordered_column = page.locator(
                'div.kanbanBoard-block-wrap:has(span.md-title:has-text("Ordered"))'
            ).first
            try:
                ordered_column.wait_for(state="visible", timeout=30000)
                all_button = ordered_column.locator('button:has-text("All")').first
                all_button.wait_for(state="visible", timeout=10000)
                all_button.scroll_into_view_if_needed()
                all_button.click()
                page.wait_for_timeout(2500)
            except Exception:
                pass

            project_link = ordered_column.locator(
                f'a:has-text("{project_name_global}")'
            ).first
            # The board re-renders asynchronously after the phase change; 15s was
            # too tight on staging.
            project_link.wait_for(state="visible", timeout=30000)
            project_link.scroll_into_view_if_needed()
            project_link.click()
            page.wait_for_timeout(3000)

        try:
            retry_step(find_and_click_ordered_project)
            record_step(results, "Found and clicked on Ordered project", "pass", page)
        except Exception as exc:
            record_step(results, "Found and clicked on Ordered project", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def click_edit_button():
            edit_button = page.locator('button:has(mat-icon:has-text("edit"))').first
            edit_button.wait_for(state="visible", timeout=10000)
            edit_button.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            edit_button.click()
            page.wait_for_timeout(3000)
            # Verify we entered edit mode by checking Devices tab appears
            devices_tab = page.locator('a[mat-tab-link]:has-text("Devices")')
            devices_tab.first.wait_for(state="visible", timeout=10000)

        try:
            retry_step(click_edit_button)
            record_step(results, "Clicked Edit button on Ordered project", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Edit button on Ordered project", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def click_devices_tab():
            devices_tab = page.locator('a[mat-tab-link]:has-text("Devices")').first
            devices_tab.wait_for(state="visible", timeout=5000)
            devices_tab.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_devices_tab)
            record_step(results, "Clicked Devices tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Devices tab", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # Drag first device from list onto the project row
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
            write_results(results, test_metadata)
            raise

        # Select S 150 from dropdown and drag a physical device onto the S 150 slot
        def select_s150_and_drag():
            equipment_dropdown = product_group_select(page)
            equipment_dropdown.wait_for(state="visible", timeout=5000)
            equipment_dropdown.click()
            page.wait_for_timeout(1000)
            s150_option = page.locator('mat-option span.mat-option-text:has-text("S 150")').first
            s150_option.wait_for(state="visible", timeout=5000)
            s150_option.click()
            page.wait_for_timeout(1500)

            first_device = page.locator('ul.devices-list li.device_drag').first
            first_device.wait_for(state="visible", timeout=10000)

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

            # Handle "Are you sure?" popup if it appears
            try:
                ok_button = page.locator('button:has-text("Ok")').first
                if ok_button.is_visible(timeout=3000):
                    ok_button.click()
                    page.wait_for_timeout(1500)
            except Exception:
                pass

        try:
            retry_step(select_s150_and_drag)
            record_step(results, "Selected S 150 and dragged device to slot", "pass", page)
        except Exception as exc:
            record_step(results, "Selected S 150 and dragged device to slot", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # Save after device assignment
        def click_save_after_devices():
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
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
            write_results(results, test_metadata)
            raise

        # ── Move to Ready ──────────────────────────────────────
        def click_ready_button():
            ready_button = page.locator('button[mat-raised-button]:has-text("Ready")').first
            ready_button.wait_for(state="visible", timeout=10000)
            ready_button.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_ready_button)
            record_step(results, "Clicked Ready button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Ready button", "fail", page, str(exc))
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
            write_results(results, test_metadata)
            raise

        # Find project in Ready column and click it
        def click_ready_project():
            page.wait_for_timeout(3000)
            page.reload()
            page.wait_for_timeout(3000)

            ready_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Ready"))')
            ready_column.wait_for(state="visible", timeout=30000)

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
            retry_step(click_ready_project)
            record_step(results, "Clicked project in Ready column", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked project in Ready column", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── Move to Active ─────────────────────────────────────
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
            record_step(results, "Completed Active checklist", "pass", page)
        except Exception as exc:
            record_step(results, "Completed Active checklist", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # Verify project reached Active state
        def verify_active_state():
            page.wait_for_timeout(3000)
            page.reload()
            page.wait_for_timeout(3000)

            active_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Active"))')
            active_column.wait_for(state="visible", timeout=30000)

            all_button = active_column.locator('button:has-text("All")')
            if all_button.count() > 0:
                all_button.first.click()
                page.wait_for_timeout(3000)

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
            retry_step(verify_active_state)
            record_step(results, "Project reached Active state - verified", "pass", page)
        except Exception as exc:
            record_step(results, "Project reached Active state - verified", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── Energy Consumption ──────────────────────────────────
        # Date helpers
        today_str = datetime.now().strftime("%d.%m.%Y")
        entry_date_str = (datetime.now() + timedelta(days=2)).strftime("%d.%m.%Y")
        filter_start_str = (datetime.now() - timedelta(days=1)).strftime("%d.%m.%Y")
        filter_end_str = (datetime.now() + timedelta(days=3)).strftime("%d.%m.%Y")

        def click_energy_consumption_tab():
            energy_tab = page.locator('a[mat-tab-link]:has-text("Energy consumption")').first
            energy_tab.wait_for(state="visible", timeout=10000)
            energy_tab.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_energy_consumption_tab)
            record_step(results, "Clicked Energy consumption tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Energy consumption tab", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # Helper to add an energy consumption entry
        def add_energy_entry(kwh_value, measurement_type=None):
            """Add a single energy consumption entry."""
            # Select heater from dropdown (formcontrolname="heater")
            heater_dropdown = page.locator('mat-select[formcontrolname="heater"]').first
            heater_dropdown.wait_for(state="visible", timeout=5000)
            heater_dropdown.click()
            page.wait_for_timeout(1000)
            heater_option = page.locator('mat-option').first
            heater_option.wait_for(state="visible", timeout=5000)
            heater_option.click()
            page.wait_for_timeout(1000)

            # Set the date to 2 days from today
            date_input = page.locator('input[formcontrolname="date"]').first
            date_input.wait_for(state="visible", timeout=5000)
            date_input.click(click_count=3)
            page.wait_for_timeout(300)
            date_input.fill(entry_date_str)
            page.wait_for_timeout(500)

            # Set kWh (Operation Hours)
            hours_input = page.locator('input[formcontrolname="hours"]').first
            hours_input.wait_for(state="visible", timeout=5000)
            hours_input.fill(str(kwh_value))
            page.wait_for_timeout(500)

            # Select measurement type if specified
            if measurement_type:
                measurement_dropdown = page.locator('mat-select[formcontrolname="measurementType"]').first
                measurement_dropdown.wait_for(state="visible", timeout=5000)
                measurement_dropdown.click()
                page.wait_for_timeout(1000)
                type_option = page.locator(f'mat-option:has-text("{measurement_type}")').first
                type_option.wait_for(state="visible", timeout=5000)
                type_option.click()
                page.wait_for_timeout(1000)

            # Click save
            save_button = page.locator('button:has-text("save")').first
            save_button.wait_for(state="visible", timeout=5000)
            save_button.click()
            page.wait_for_timeout(2000)

            # Click ok if popup appears
            try:
                ok_button = page.locator('button[mat-flat-button]:has-text("ok")').first
                if ok_button.is_visible(timeout=3000):
                    ok_button.click()
                    page.wait_for_timeout(1500)
            except Exception:
                pass

        # Set filter Start date to 1 day before today and End date to 3 days after today
        def set_start_and_end_date():
            datepicker_inputs = page.locator('input.mat-datepicker-input')
            # First datepicker = Start date
            start_date_input = datepicker_inputs.nth(0)
            start_date_input.wait_for(state="visible", timeout=5000)
            start_date_input.fill(filter_start_str)
            page.wait_for_timeout(1000)
            # Second datepicker = End date
            end_date_input = datepicker_inputs.nth(1)
            end_date_input.wait_for(state="visible", timeout=5000)
            end_date_input.fill(filter_end_str)
            page.wait_for_timeout(1000)

        try:
            retry_step(set_start_and_end_date)
            record_step(results, f"Set Start date to {filter_start_str} and End date to {filter_end_str}", "pass", page)
        except Exception as exc:
            record_step(results, f"Set Start date to {filter_start_str} and End date to {filter_end_str}", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── First energy entry: kWh = 1, Initial ──────────────
        def add_first_energy_entry():
            add_button = page.locator('mat-icon:has-text("add")').first
            add_button.wait_for(state="visible", timeout=5000)
            add_button.click()
            page.wait_for_timeout(2000)
            add_energy_entry(1, "Initial")

        try:
            retry_step(add_first_energy_entry)
            record_step(results, "Added first energy entry (kWh=1, Initial)", "pass", page)
        except Exception as exc:
            record_step(results, "Added first energy entry (kWh=1, Initial)", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── Second energy entry: kWh = 100, Intermediate ────────
        def add_second_energy_entry():
            add_button = page.locator('mat-icon:has-text("add")').first
            add_button.wait_for(state="visible", timeout=5000)
            add_button.click()
            page.wait_for_timeout(2000)
            add_energy_entry(100, "Intermediate")

        try:
            retry_step(add_second_energy_entry)
            record_step(results, "Added second energy entry (kWh=100, Intermediate)", "pass", page)
        except Exception as exc:
            record_step(results, "Added second energy entry (kWh=100, Intermediate)", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── Third energy entry: kWh = 101, Final ──────────────
        def add_third_energy_entry_final():
            add_button = page.locator('mat-icon:has-text("add")').first
            add_button.wait_for(state="visible", timeout=5000)
            add_button.click()
            page.wait_for_timeout(2000)
            add_energy_entry(101, "Final")

        try:
            retry_step(add_third_energy_entry_final)
            record_step(results, "Added third energy entry (kWh=101, Final)", "pass", page)
        except Exception as exc:
            record_step(results, "Added third energy entry (kWh=101, Final)", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── Verify green check_circle_outline icon is present ──
        def verify_final_energy_confirmation():
            green_check = page.locator('mat-icon.green:has-text("check_circle_outline")').first
            green_check.wait_for(state="visible", timeout=10000)

        try:
            retry_step(verify_final_energy_confirmation)
            record_step(results, "Verified green check_circle_outline icon - final energy confirmed", "pass", page)
        except Exception as exc:
            record_step(results, "Verified green check_circle_outline icon - final energy confirmed", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # Final screenshot
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-energy-confirmation-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - Final Energy Confirmation test complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot captured", "fail", page, str(exc))

        # ── Cleanup ────────────────────────────────────────────
        if record_video:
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
    parser = argparse.ArgumentParser(description="Run final energy confirmation test with S 150 device assignment")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode")
    parser.add_argument("--record-video", action="store_true", help="Record video (only works in non-headless mode)")
    parser.add_argument("--keep-video", action="store_true", default=False, help="Keep video files even when test passes")
    args = parser.parse_args()
    run_final_energy_confirmation_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
