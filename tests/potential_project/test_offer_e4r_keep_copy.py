"""
Test case: Offer Potential Project - SET to SET (No Copy)
Creates a potential project in SET, then offers it to SET tenant without keeping a copy.
Verifies the project appears in the Proposals list.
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
test_name = "Offer Potential Project - E4R (Keep Copy)"
test_description = "Creates a potential project in E4R tenant, converts it to an offer for E4R tenant while keeping a copy of the original, and verifies both the offer and the copy exist"
test_group = "Potential Project"
test_slug = "offer_e4r_keep_copy"
SOURCE_TENANT = "E4R"
TARGET_TENANT = "E4R"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"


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


def fill_first_available(page, selectors, value, timeout=5000):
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

    # Use local time for project name (matches what's shown in the UI, max 40 chars)
    import time as _time
    local_now = datetime.fromtimestamp(_time.time())
    project_name = f"{SOURCE_TENANT}_kc_{local_now.strftime('%d%m_%H%M')}"

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized"])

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
            _write_duration(results, test_metadata, test_start_time)
            raise

        try:
            login_button = page.locator('button[type="submit"]:has-text("login")').first
            login_button.click()
            page.wait_for_timeout(1000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:
            record_step(results, "Submitted login form", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful", "fail", page, f"URL: {page.url}, error: {exc}")
            write_results(results, test_metadata)
            raise

        page.evaluate('''() => {
            localStorage.setItem('opportunitiesLimit', '10');
            localStorage.setItem('ordersLimit', '10');
            localStorage.setItem('projectsLimit', '10');
            localStorage.setItem('proposalsLimit', '10');
            localStorage.setItem('pageSize', '10');
            localStorage.setItem('rowsPerPage', '10');
        }''')
        page.wait_for_timeout(500)

        # ── Step: Select source tenant ──────────────────────────────────────
        def select_source_tenant():
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            option = page.locator(f'mat-option:has-text("{SOURCE_TENANT}")').first
            option.click()
            page.wait_for_timeout(3000)

        try:
            retry_step(select_source_tenant)
            record_step(results, f"Selected {SOURCE_TENANT} from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, f"Selected {SOURCE_TENANT} from dropdown", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Create potential project ──────────────────────────────────
        def navigate_to_create_opportunity():
            page.goto("https://st.sutertechnologies.com/projects/opportunities/opportunity/create/new",
                      wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(3000)

        try:
            retry_step(navigate_to_create_opportunity)
            record_step(results, "Navigated to Create Opportunity page", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Create Opportunity page", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        def select_application():
            app_dropdown = page.locator('mat-select[formcontrolname="costUnitAbacus"]').first
            app_dropdown.click()
            page.wait_for_timeout(1500)
            app_option = page.locator('mat-option:has-text("Hot Water")').first
            app_option.wait_for(state="visible", timeout=5000)
            app_option.click()
            page.wait_for_timeout(3000)
            try:
                error_close = page.locator('mat-dialog-container button:has-text("×")').first
                if error_close.is_visible(timeout=2000):
                    error_close.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass

        try:
            retry_step(select_application)
            record_step(results, "Selected Hot Water from application dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Hot Water from application dropdown", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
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
            _write_duration(results, test_metadata, test_start_time)
            raise

        def fill_project_form():
            zip_input = page.locator('input[formcontrolname="postcode"]').first
            zip_input.fill("8490")
            page.wait_for_timeout(500)
            town_input = page.locator('input[formcontrolname="town"]').first
            town_input.fill("Lupfig")
            page.wait_for_timeout(500)
            street_input = page.locator('input[formcontrolname="street"]').first
            street_input.fill("Industriestrasse")
            page.wait_for_timeout(500)
            name_input = page.locator('input[formcontrolname="subName"]').first
            name_input.fill(project_name)
            page.wait_for_timeout(500)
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
            _write_duration(results, test_metadata, test_start_time)
            raise

        def select_project_contact():
            contact_input = page.locator('input[aria-label="Project Contact"], input[formcontrolname="customer"]').first
            contact_input.click()
            page.wait_for_timeout(2000)
            contact_option = page.locator('mat-option').first
            contact_option.wait_for(state="visible", timeout=5000)
            contact_option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_project_contact)
            record_step(results, "Selected Project Contact from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Project Contact from dropdown", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        def click_save_button():
            # Dismiss Google route unsuccessful dialog if present
            try:
                google_ok = page.locator('button:has-text("ok")').first
                if google_ok.is_visible(timeout=3000):
                    google_ok.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
            save_button = page.locator('button:has-text("save")').first
            save_button.wait_for(state="visible", timeout=10000)
            save_button.click()
            page.wait_for_timeout(2000)
            try:
                ok_button = page.locator('button:has-text("Ok")').first
                if ok_button.is_visible(timeout=3000):
                    ok_button.click()
                    page.wait_for_timeout(2000)
            except Exception:
                pass

        try:
            retry_step(click_save_button)
            record_step(results, "Saved potential project", "pass", page)
        except Exception as exc:
            record_step(results, "Saved potential project", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        page.wait_for_timeout(3000)

        # Dismiss any error dialogs after save
        try:
            error_close = page.locator('mat-dialog-container button:has-text("×"), mat-dialog-container mat-icon:has-text("close")').first
            if error_close.is_visible(timeout=2000):
                error_close.click()
                page.wait_for_timeout(1000)
        except Exception:
            pass

        # ── Step: Navigate to potential projects list and find our project ──
        def navigate_to_potential_list():
            # Re-select source tenant to ensure correct list
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            option = page.locator(f'mat-option:has-text("{SOURCE_TENANT}")').first
            option.click()
            page.wait_for_timeout(2000)
            page.goto("https://st.sutertechnologies.com/projects/opportunities",
                      wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(5000)

        try:
            retry_step(navigate_to_potential_list)
            record_step(results, "Navigated to Potential Project list", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Potential Project list", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        def verify_project_in_list():
            page.wait_for_timeout(3000)
            # Reload to ensure fresh data
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(3000)
            # Check if project name appears anywhere in the table
            page_content = page.locator('tbody').first.inner_text()
            if project_name not in page_content:
                raise RuntimeError(f"Project '{project_name}' not found in potential projects table. Table content: {page_content[:200]}")

        try:
            retry_step(verify_project_in_list)
            record_step(results, f"Verified project '{project_name}' in Potential Project list", "pass", page)
        except Exception as exc:
            record_step(results, f"Verified project '{project_name}' in Potential Project list", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Click the project row to open project detail ─────────────
        def click_project_row():
            # Find and click the row with our project name
            project_link = page.locator(f'tbody td.mat-column-subName b:has-text("{project_name}")').first
            project_link.wait_for(state="visible", timeout=15000)
            project_link.evaluate("el => el.scrollIntoView({block: 'center'})")
            page.wait_for_timeout(500)
            project_link.click()
            page.wait_for_timeout(3000)

        try:
            retry_step(click_project_row)
            record_step(results, "Clicked project row to open detail view", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked project row to open detail view", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Click Offer button in project detail ──────────────────────
        def click_offer_button():
            # The Offer button is in the project detail page header/actions area
            offer_button = page.locator('button:has-text("Offer")').first
            offer_button.wait_for(state="visible", timeout=10000)
            offer_button.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_offer_button)
            record_step(results, "Clicked Offer button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Offer button", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Select target tenant in popup ─────────────────────────────
        def select_target_tenant_in_popup():
            # Click the tenant dropdown in the popup
            tenant_dropdown = page.locator('mat-dialog-container mat-select').first
            tenant_dropdown.wait_for(state="visible", timeout=10000)
            tenant_dropdown.click()
            page.wait_for_timeout(1500)
            # Select target tenant
            tenant_option = page.locator(f'mat-option:has-text("{TARGET_TENANT}")').first
            tenant_option.wait_for(state="visible", timeout=5000)
            tenant_option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_target_tenant_in_popup)
            record_step(results, f"Selected {TARGET_TENANT} tenant in popup", "pass", page)
        except Exception as exc:
            record_step(results, f"Selected {TARGET_TENANT} tenant in popup", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Click Next (tenant step) ──────────────────────────────────
        def click_next_tenant():
            next_button = page.locator('mat-dialog-container button:has-text("next")').first
            next_button.wait_for(state="visible", timeout=10000)
            next_button.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_next_tenant)
            record_step(results, "Clicked Next (tenant step)", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Next (tenant step)", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Keep top customer option and click Next ───────────────────
        def click_next_customer():
            next_button = page.locator('mat-dialog-container button:has-text("next")').first
            next_button.wait_for(state="visible", timeout=10000)
            next_button.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_next_customer)
            record_step(results, "Clicked Next (customer step)", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Next (customer step)", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Click Yes (keep copy in potential projects) ───────────────
        def click_yes_copy():
            yes_button = page.locator('mat-dialog-container button:has-text("yes")').first
            yes_button.wait_for(state="visible", timeout=10000)
            yes_button.click()
            page.wait_for_timeout(3000)

        try:
            retry_step(click_yes_copy)
            record_step(results, "Clicked Yes (keep copy in potential projects)", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Yes (keep copy in potential projects)", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Select profit centre (office) on proposal form ───────────
        def select_proposal_office():
            office_dropdown = page.locator('mat-select[formcontrolname="officeAbacus"]').first
            office_dropdown.wait_for(state="visible", timeout=30000)
            office_dropdown.click()
            page.wait_for_timeout(1500)
            office_option = page.locator('mat-option').first
            office_option.wait_for(state="visible", timeout=5000)
            office_option.click()
            page.wait_for_timeout(1500)

        try:
            retry_step(select_proposal_office)
            record_step(results, "Selected profit centre on proposal form", "pass", page)
        except Exception as exc:
            record_step(results, "Selected profit centre on proposal form", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Select application on proposal form ────────────────────────
        def select_proposal_application():
            # The no-copy transfer lands on a fresh proposal form whose sidenav
            # (holding application/leadSource) can be collapsed, rendering the
            # costUnitAbacus select hidden. Expand the sidenav first.
            try:
                toggle = page.locator('button:has(mat-icon:text-is("keyboard_arrow_right"))').first
                if toggle.is_visible(timeout=1500):
                    toggle.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
            app_dropdown = page.locator('mat-select[formcontrolname="costUnitAbacus"]').first
            app_dropdown.wait_for(state="visible", timeout=10000)
            app_dropdown.click()
            page.wait_for_timeout(1500)
            hot_water_option = page.locator('mat-option:has-text("Hot Water")').first
            hot_water_option.wait_for(state="visible", timeout=5000)
            hot_water_option.click()
            page.wait_for_timeout(1500)

        try:
            retry_step(select_proposal_application)
            record_step(results, "Selected Hot Water application on proposal form", "pass", page)
        except Exception as exc:
            record_step(results, "Selected application on proposal form", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Select lead source on proposal form ────────────────────────
        def select_proposal_lead_source():
            # Heating application (Hot Water) can re-collapse the sidenav; expand it
            # and dismiss any lingering overlay before touching leadSource.
            try:
                if page.locator('.cdk-overlay-backdrop').count() > 0:
                    page.keyboard.press("Escape"); page.wait_for_timeout(500)
            except Exception:
                pass
            try:
                toggle = page.locator('button:has(mat-icon:text-is("keyboard_arrow_right"))').first
                if toggle.is_visible(timeout=1500):
                    toggle.click(); page.wait_for_timeout(1000)
            except Exception:
                pass
            lead_dropdown = page.locator('mat-select[formcontrolname="leadSource"]').first
            lead_dropdown.wait_for(state="visible", timeout=10000)
            lead_dropdown.click()
            page.wait_for_timeout(1500)
            lead_option = page.locator('mat-option:has-text("Website Contact Form")').first
            lead_option.wait_for(state="visible", timeout=5000)
            lead_option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_proposal_lead_source)
            record_step(results, "Selected lead source on proposal form", "pass", page)
        except Exception as exc:
            record_step(results, "Selected lead source on proposal form", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Fill address fields on proposal form ────────────────────────
        def fill_proposal_address():
            # Scroll down to reveal Project section
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1500)

            name_input = page.locator('input[formcontrolname="subName"]').first
            name_input.wait_for(state="visible", timeout=10000)
            name_input.fill(project_name)
            page.wait_for_timeout(500)

            page.locator('input[formcontrolname="postcode"]').first.fill("8490")
            page.wait_for_timeout(500)
            page.locator('input[formcontrolname="town"]').first.fill("Lupfig")
            page.wait_for_timeout(500)
            page.locator('input[formcontrolname="street"]').first.fill("Industriestrasse")
            page.wait_for_timeout(500)
            page.locator('input[formcontrolname="nr"]').first.fill("33")
            page.wait_for_timeout(1000)

            # Dismiss Google route dialog if it appears
            try:
                ok_btn = page.locator('button[mat-flat-button][color="primary"]:has-text("ok")').first
                if ok_btn.is_visible(timeout=2000):
                    ok_btn.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass

        try:
            retry_step(fill_proposal_address)
            record_step(results, "Filled address fields on proposal form", "pass", page)
        except Exception as exc:
            record_step(results, "Filled address fields on proposal form", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Click Next on proposal form ───────────────────────────────
        def click_next_proposal():
            next_button = page.locator('button[mat-flat-button]:has-text("next")').first
            next_button.wait_for(state="attached", timeout=10000)
            next_button.evaluate("el => el.scrollIntoView({block: 'center'})")
            page.wait_for_timeout(1000)
            next_button.wait_for(state="visible", timeout=10000)
            next_button.click()
            page.wait_for_timeout(2000)
            # Handle duplicate address confirmation dialog (may or may not appear)
            try:
                ok_button = page.locator('button[mat-flat-button][color="primary"]:has-text("ok")').first
                if ok_button.is_visible(timeout=3000):
                    ok_button.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass
            # Scroll down after ok so next page's next button is visible
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)

        try:
            retry_step(click_next_proposal)
            record_step(results, "Clicked Next on proposal form (Application step)", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Next on proposal form (Application step)", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Click Next (Indicative Offer - intermediate page) ────────
        def click_next_indicative():
            page.wait_for_timeout(2000)
            next_button = page.locator('button[mat-flat-button][color="primary"]:has-text("next")').last
            next_button.wait_for(state="attached", timeout=10000)
            next_button.evaluate("el => el.scrollIntoView({block: 'center'})")
            page.wait_for_timeout(1500)
            next_button.wait_for(state="visible", timeout=10000)
            next_button.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_next_indicative)
            record_step(results, "Clicked Next on Indicative Offer page", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Next on Indicative Offer page", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Select customer (Shipping Details step) ───────────────────
        def select_customer():
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(2000)
            # Multiple customer inputs exist - find the visible required one
            customer_input = page.locator('input[formcontrolname="customer"][required]').last
            customer_input.wait_for(state="attached", timeout=15000)
            customer_input.evaluate("el => el.scrollIntoView({block: 'center'})")
            page.wait_for_timeout(1000)
            customer_input.click(force=True)
            page.wait_for_timeout(1000)
            # Type a space then backspace to trigger autocomplete dropdown
            customer_input.press_sequentially("a", delay=100)
            page.wait_for_timeout(1500)
            customer_input.fill("")
            page.wait_for_timeout(500)
            customer_input.press_sequentially("a", delay=100)
            page.wait_for_timeout(2000)
            customer_option = page.locator('mat-option').first
            customer_option.wait_for(state="visible", timeout=10000)
            customer_option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_customer)
            record_step(results, "Selected customer from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected customer from dropdown", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Click Create ───────────────────────────────────────────────
        def click_create_button():
            create_button = page.locator('button[mat-flat-button]:has-text("create")').first
            create_button.wait_for(state="attached", timeout=10000)
            create_button.evaluate("el => el.scrollIntoView({block: 'center'})")
            page.wait_for_timeout(1000)
            create_button.wait_for(state="visible", timeout=10000)
            create_button.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_create_button)
            record_step(results, "Clicked Create button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Create button", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Wait for Offer Nr. ─────────────────────────────────────────
        def wait_for_offer_number():
            offer_nr = page.locator('h3:has-text("Offer Nr.:")').first
            offer_nr.wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(2000)

        try:
            retry_step(wait_for_offer_number)
            record_step(results, "Offer number appeared - proposal created successfully", "pass", page)
        except Exception as exc:
            record_step(results, "Offer number appeared", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        # ── Step: Verify project still in potential projects list ──────────
        def verify_still_in_potential():
            page.goto("https://st.sutertechnologies.com/projects/opportunities",
                      wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(3000)
            page_content = page.content()
            if project_name not in page_content:
                raise RuntimeError(f"Project '{project_name}' not found in potential projects list after keep-copy")

        try:
            retry_step(verify_still_in_potential)
            record_step(results, f"Verified project '{project_name}' still in Potential Project list (copy kept)", "pass", page)
        except Exception as exc:
            record_step(results, f"Verified project still in Potential Project list", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise

        try:
            page.screenshot(path=str(SCREENSHOT_DIR / f"final-{test_slug}-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, f"Final screenshot - {test_name} complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot", "fail", page, str(exc))
            _write_duration(results, test_metadata, test_start_time)
            raise
        finally:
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
                        if "video_file" in test_metadata:
                            del test_metadata["video_file"]
                        write_results(results, test_metadata)

            context.close()


def _write_duration(results, test_metadata, test_start_time):
    test_end_time = datetime.now(UTC)
    duration_seconds = (test_end_time - test_start_time).total_seconds()
    hours = int(duration_seconds // 3600)
    minutes = int((duration_seconds % 3600) // 60)
    seconds = int(duration_seconds % 60)
    test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
    write_results(results, test_metadata)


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Playwright test with optional headless mode")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_login_flow(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
