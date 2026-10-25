"""
Test case: CRM Customers - Filter Validation (SET)
Logs in, sets language to EN, selects SET tenant, navigates to Customers,
and validates all filter dropdowns contain the expected options.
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

from utils import sales_region_helper as SR
from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import convert_video_to_mp4
from utils import auth_helper

# Test configuration
test_name = "CRM Customers - Filter Validation (SET)"
test_description = "Logs in, navigates to CRM > Customers on SET tenant (English UI), opens each filter dropdown, and validates that all expected filter options are present"
test_group = "CRM"
test_slug = "crm_customers_filters_set"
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


def run_crm_customers_filters_test(headless=True, record_video=False, keep_video=False):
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
        browser = p.chromium.launch(headless=headless, args=["--start-maximized"])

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

        # ── LOGIN ──────────────────────────────────────────────────────────────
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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── SET LANGUAGE TO EN ─────────────────────────────────────────────────
        def set_language_to_en():
            account_icon = page.locator("a.user-account-link:visible").first
            account_icon.wait_for(state="visible", timeout=5000)
            account_icon.click()
            page.wait_for_timeout(1500)

            lang_dropdown = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
            lang_dropdown.wait_for(state="visible", timeout=5000)
            lang_dropdown.click()
            page.wait_for_timeout(1000)

            en_option = page.locator('mat-option:has-text("EN")').first
            en_option.wait_for(state="visible", timeout=5000)
            en_option.click()
            page.wait_for_timeout(500)

            update_button = page.locator(
                'button:has(span.mat-button-wrapper:has-text("update")), '
                'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                'button:has(span.mat-button-wrapper:has-text("Mettre à jour"))'
            ).first
            update_button.wait_for(state="visible", timeout=5000)
            # The Update button only enables when the language actually changes.
            # If the account is already in the target language it stays disabled —
            # that's fine, the language is already correct, so skip the click.
            if update_button.is_enabled():
                update_button.click()
                page.wait_for_timeout(2000)
            else:
                page.keyboard.press("Escape")
                page.wait_for_timeout(500)

        try:
            retry_step(set_language_to_en)
            record_step(results, "Set language to EN", "pass", page)
        except Exception as exc:
            record_step(results, "Set language to EN", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── SELECT SET TENANT ──────────────────────────────────────────────────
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

        # ── NAVIGATE TO CUSTOMERS ──────────────────────────────────────────────
        def click_customers_menu():
            customers_link = page.locator('a:has(mat-icon[data-mat-icon-name="customer"]) span:has-text("Customers")').first
            customers_link.wait_for(state="visible", timeout=5000)
            customers_link.click()
            page.wait_for_timeout(3000)

        try:
            retry_step(click_customers_menu)
            record_step(results, "Navigated to Customers page", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Customers page", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── HELPER: check options in a dropdown ───────────────────────────────
        def check_dropdown_options(dropdown_label, mat_select_locator, expected_options):
            """
            Opens a mat-select dropdown identified by mat_select_locator (a Playwright Locator),
            checks all expected_options are present, closes the dropdown, returns True/False.
            Each missing option is recorded individually as a fail step.
            """
            all_found = True
            try:
                mat_select_locator.wait_for(state="visible", timeout=5000)
                mat_select_locator.click()
                page.wait_for_timeout(1000)

                for option_text in expected_options:
                    try:
                        opt = page.locator(f'mat-option:has-text("{option_text}")').first
                        opt.wait_for(state="visible", timeout=4000)
                        record_step(results, f"{dropdown_label} - option '{option_text}' present", "pass", page)
                    except Exception as exc:
                        record_step(results, f"{dropdown_label} - option '{option_text}' present", "fail", page,
                                    f"Option not found: {exc}")
                        all_found = False

                # Close dropdown by pressing Escape
                page.keyboard.press("Escape")
                page.wait_for_timeout(500)
            except Exception as exc:
                record_step(results, f"{dropdown_label} - opened dropdown", "fail", page,
                            f"Could not open dropdown: {exc}")
                all_found = False

            return all_found

        # ── FILTER: STATUS ─────────────────────────────────────────────────────
        try:
            status_select = page.locator('mat-form-field:has(mat-label:has-text("Status")) mat-select').first
            check_dropdown_options("Status filter", status_select, ["Active", "Inactive"])
        except Exception as exc:
            record_step(results, "Status filter - opened dropdown", "fail", page, str(exc))

        # ── FILTER: SALES REGION ───────────────────────────────────────────────
        try:
            sales_region_select = page.locator('mat-form-field:has(mat-label:has-text("Sales region")) mat-select').first
            # Options are the tenant's own region records (GET /api/salesRegion, A-Z) plus
            # "All", never hardcoded names (manual-qa Q-20261024-1).
            expected = SR.expected_options(page, "en")
            shown = SR.rendered_options(page, sales_region_select)
            record_step(results, f"Sales region filter - options equal 'All' + the tenant's sales regions A-Z "
                                 f"({len(expected) - 1} region(s))",
                        "pass" if shown == expected else "fail", page,
                        None if shown == expected else f"rendered {shown}, expected {expected}")
        except Exception as exc:
            record_step(results, "Sales region filter - opened dropdown", "fail", page, str(exc))

        # ── FILTER: BLACKLIST ──────────────────────────────────────────────────
        try:
            blacklist_select = page.locator('mat-form-field:has(mat-label:has-text("Blacklist")) mat-select').first
            check_dropdown_options("Blacklist filter", blacklist_select, ["Yes", "No"])
        except Exception as exc:
            record_step(results, "Blacklist filter - opened dropdown", "fail", page, str(exc))

        # ── FILTER: PROJECT AVAILABLE ──────────────────────────────────────────
        try:
            project_avail_select = page.locator('mat-form-field:has(mat-label:has-text("Project Available")) mat-select').first
            check_dropdown_options("Project Available filter", project_avail_select,
                                   ["All", "Potential", "Offered", "Active", "Invoicing"])
        except Exception as exc:
            record_step(results, "Project Available filter - opened dropdown", "fail", page, str(exc))

        # ── FILTER: ACCOUNT MANAGER ────────────────────────────────────────────
        try:
            account_mgr_select = page.locator('mat-form-field:has(mat-label:has-text("Account manager")) mat-select').first
            check_dropdown_options("Account manager filter", account_mgr_select, ["No Key Account"])
        except Exception as exc:
            record_step(results, "Account manager filter - opened dropdown", "fail", page, str(exc))

        # ── FILTER: TYPE ───────────────────────────────────────────────────────
        type_options = [
            "No Value",
            "Construction companies",
            "Architect / Planner",
            "Housing cooperative",
            "Building services / Heating / Plumbing",
            "Energy supply (local & district heating)",
            "Property management",
            "Public sector / Foundation",
            "Waste management / Recycling",
            "Agriculture",
            "Industry (other)",
            "Organizer / Event",
            "Owner",
        ]
        try:
            type_select = page.locator('mat-form-field:has(mat-label:has-text("Type")) mat-select').first
            check_dropdown_options("Type filter", type_select, type_options)
        except Exception as exc:
            record_step(results, "Type filter - opened dropdown", "fail", page, str(exc))

        # ── FILTER: DISCOUNT ───────────────────────────────────────────────────
        try:
            discount_select = page.locator('mat-form-field:has(mat-label:has-text("Discount")) mat-select').first
            check_dropdown_options("Discount filter", discount_select,
                                   ["All", "Discount Available", "Discount Not Available"])
        except Exception as exc:
            record_step(results, "Discount filter - opened dropdown", "fail", page, str(exc))

        # ── FILTER: CUSTOMER ───────────────────────────────────────────────────
        try:
            customer_select = page.locator('mat-form-field:has(mat-label:has-text("Customer")) mat-select').first
            check_dropdown_options("Customer filter", customer_select,
                                   ["All", "Customer Is Private Person", "Company"])
        except Exception as exc:
            record_step(results, "Customer filter - opened dropdown", "fail", page, str(exc))

        # ── RESTORE LANGUAGE TO EN ─────────────────────────────────────────────
        def restore_language_to_en():
            account_icon = page.locator("a.user-account-link:visible").first
            account_icon.wait_for(state="visible", timeout=5000)
            account_icon.click()
            page.wait_for_timeout(1500)

            lang_dropdown = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
            lang_dropdown.wait_for(state="visible", timeout=5000)
            lang_dropdown.click()
            page.wait_for_timeout(1000)

            en_option = page.locator('mat-option:has-text("EN")').first
            en_option.wait_for(state="visible", timeout=5000)
            en_option.click()
            page.wait_for_timeout(500)

            update_button = page.locator(
                'button:has(span.mat-button-wrapper:has-text("update")), '
                'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                'button:has(span.mat-button-wrapper:has-text("Mettre à jour"))'
            ).first
            update_button.wait_for(state="visible", timeout=5000)
            # The Update button only enables when the language actually changes.
            # If the account is already in the target language it stays disabled —
            # that's fine, the language is already correct, so skip the click.
            if update_button.is_enabled():
                update_button.click()
                page.wait_for_timeout(2000)
            else:
                page.keyboard.press("Escape")
                page.wait_for_timeout(500)

        try:
            retry_step(restore_language_to_en)
            record_step(results, "Restored language to EN", "pass", page)
        except Exception as exc:
            record_step(results, "Restored language to EN", "fail", page, str(exc))

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-crm-customers-filters.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot - CRM customers filter validation complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot", "fail", page, str(exc))
        finally:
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

            context.close()
            print(f"Test completed. Results saved to {RESULTS_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run CRM customers filter validation test")
    parser.add_argument("--headless", action="store_true", default=False, help="Run in headless mode")
    parser.add_argument("--record-video", action="store_true", default=False, help="Record video (only works in non-headless mode)")
    parser.add_argument("--keep-video", action="store_true", default=False, help="Keep video files even when test passes")
    args = parser.parse_args()
    run_crm_customers_filters_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
