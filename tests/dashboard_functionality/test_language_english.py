"""
Test case: Language Change Test - English (EN)
Verifies that a user can successfully change the language to English.
Logs in, sets project to SET, changes language to EN, and verifies English menu items.
"""

import argparse
import json
import os
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import convert_video_to_mp4

# Test configuration
test_name = "Language Change Test - English (EN)"
test_description = "Verifies language switching to English by opening the language selector, choosing English, and confirming that UI labels and menu items update to English text."
test_group = "Dashboard Functionality"
test_slug = "language_english"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

# Expected English menu items
EXPECTED_MENU_ITEMS_EN = [
    "Market Place",
    "Dashboard",
    "Projects",
    "Customers",
    "Equipment",
    "Statistics",
    "Admin"
]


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


def run_language_test(headless=True, record_video=False, keep_video=False):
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

        # Step 1: Navigate to login page
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
            record_step(results, "Login page loaded", "pass", page)
        except PlaywrightTimeoutError as exc:
            record_step(results, "Login page loaded", "fail", page, f"Timeout loading login page: {exc}")
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # Step 2: Fill credentials
        try:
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

        # Step 3: Submit login form
        try:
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

        # Step 4: Verify login successful
        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            write_results(results, test_metadata)
            raise

        # Step 5: Select SET from dropdown
        try:
            page.wait_for_timeout(2000)
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            
            set_option = page.locator('mat-option:has-text("SET")').first
            set_option.click()
            page.wait_for_timeout(1000)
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

        # Step 6: Click account_circle icon
        try:
            page.wait_for_timeout(1000)
            account_icon = page.locator('mat-icon.material-icons:has-text("account_circle")').first
            account_icon.wait_for(state="visible", timeout=5000)
            account_icon.click()
            page.wait_for_timeout(2000)
            record_step(results, "Clicked account_circle icon", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked account_circle icon", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Step 7: Click language dropdown (preferredLanguage)
        try:
            language_dropdown = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
            language_dropdown.wait_for(state="visible", timeout=5000)
            language_dropdown.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            language_dropdown.click()
            page.wait_for_timeout(1000)
            record_step(results, "Clicked language dropdown", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked language dropdown", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Step 8: Select EN (English)
        try:
            en_option = page.locator('mat-option:has-text("EN")').first
            en_option.wait_for(state="visible", timeout=5000)
            en_option.click()
            page.wait_for_timeout(1000)
            record_step(results, "Selected EN (English) language", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected EN (English) language", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Step 9: Click Update button
        try:
            # The Update button label reflects the CURRENT (pre-change) language,
            # so match it across all languages: update / Updaten / Mettre à jour.
            update_button = page.locator(
                'button:has(span.mat-button-wrapper:has-text("update")), '
                'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                'button:has(span.mat-button-wrapper:has-text("Mettre à jour"))'
            ).first
            update_button.wait_for(state="visible", timeout=5000)
            update_button.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            # If the account is already EN, selecting EN is a no-op and the Update
            # button stays disabled — the target state (EN) is already in effect.
            if update_button.is_enabled():
                update_button.click()
                page.wait_for_timeout(3000)
                record_step(results, "Clicked Update button", "pass", page)
            else:
                page.keyboard.press("Escape")
                page.wait_for_timeout(1500)
                record_step(results, "Language already EN (Update not needed)", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Update button", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        # Step 10: Verify English menu items in dashboard
        try:
            page.wait_for_timeout(2000)
            
            # Get all menu item spans
            menu_items = page.locator('div._navigationBar ul.nav li span').all_text_contents()
            
            # Filter out empty strings and arrow icons
            menu_items = [item.strip() for item in menu_items if item.strip() and item.strip() not in ['keyboard_arrow_down', 'keyboard_arrow_up']]
            
            # Check if all expected English menu items are present
            missing_items = []
            for expected_item in EXPECTED_MENU_ITEMS_EN:
                if expected_item not in menu_items:
                    missing_items.append(expected_item)
            
            if missing_items:
                record_step(results, "Verify English menu items", "fail", page, 
                           f"Missing English menu items: {missing_items}. Found: {menu_items}")
            else:
                record_step(results, f"Verify English menu items - Found: {menu_items}", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Verify English menu items", "fail", page, str(exc))
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            write_results(results, test_metadata)
            raise

        try:
            # Take final screenshot
            page.screenshot(path=str(SCREENSHOT_DIR / "final-language-english-test-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - English language test complete", "pass", page)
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
    parser = argparse.ArgumentParser(description="Run Playwright language test with optional headless mode")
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
    run_language_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
