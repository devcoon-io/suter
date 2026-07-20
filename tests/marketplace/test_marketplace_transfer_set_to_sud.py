"""
Test case: Marketplace Transfer Test - SET to SUD
Verifies that marketplace equipment transfers correctly from SET to SUD tenant.
Logs in, sets tenant to SET, navigates to Marketplace > Warm air heaters,
deletes all items for the first product, assigns it to Suter Deutschland GmbH user, saves,
then switches to SUD tenant and verifies the item appears there.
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
test_name = "Marketplace Transfer Test - SET to SUD"
test_description = "Logs in, navigates to the Marketplace on SET tenant, initiates an equipment transfer to SUD tenant, and verifies the transfer completes successfully with the equipment appearing in the target tenant"
test_group = "Marketplace"
test_slug = "marketplace_transfer_set_to_sud"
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


def run_marketplace_transfer_test(headless=True, record_video=False, keep_video=False):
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
    product_name = None
    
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
            # Step 1: Navigate to login page
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
            record_step(results, "Login page loaded", "pass", page)
        except PlaywrightTimeoutError as exc:
            record_step(results, "Login page loaded", "fail", page, f"Timeout loading login page: {exc}")
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 2: Fill credentials and login
            email_input = page.locator('input[formcontrolname="username"]').first
            email_input.wait_for(state="visible", timeout=5000)
            email_input.fill(EMAIL)
            
            password_input = page.locator('input[formcontrolname="password"]').first
            password_input.fill(PASSWORD)
            record_step(results, "Filled credentials", "pass", page)
        except Exception as exc:
            record_step(results, "Filled credentials", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 3: Submit login form
            login_button = page.locator('button[type="submit"]:has-text("login")').first
            login_button.click()
            page.wait_for_timeout(1000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:
            record_step(results, "Submitted login form", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 4: Verify login successful
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            page.wait_for_timeout(2000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 5: Switch to SET tenant
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            
            tenant_option = page.locator('mat-option:has-text("SET")').first
            tenant_option.wait_for(state="visible", timeout=5000)
            tenant_option.click()
            page.wait_for_timeout(2000)
            record_step(results, "Switched to SET tenant", "pass", page)
        except Exception as exc:
            record_step(results, "Switched to SET tenant", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 6: Click on Market Place
            marketplace_link = page.locator('span:has-text("Market Place")').first
            marketplace_link.wait_for(state="visible", timeout=5000)
            marketplace_link.click()
            page.wait_for_timeout(2000)
            record_step(results, "Navigated to Market Place", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Market Place", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 7: Click on Warm air heaters tab
            warm_air_heaters_tab = page.locator('a[mat-tab-link]:has-text("Warm air heaters")').first
            warm_air_heaters_tab.wait_for(state="visible", timeout=5000)
            warm_air_heaters_tab.click()
            page.wait_for_timeout(2000)
            record_step(results, "Clicked on Warm air heaters tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked on Warm air heaters tab", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 8: Click on the first product in the name column
            first_product_link = page.locator('mat-cell.mat-column-name a').first
            first_product_link.wait_for(state="visible", timeout=5000)
            product_name = first_product_link.inner_text()
            first_product_link.click()
            page.wait_for_timeout(2000)
            record_step(results, f"Clicked on first product: {product_name}", "pass", page, f"Product name: {product_name}")
        except Exception as exc:
            record_step(results, "Clicked on first product", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        # Step 9: Delete all items until no more Delete button exists
        delete_count = 0
        while True:
            try:
                # Check if Delete button exists
                delete_button = page.locator('button[mat-button][color="warn"]:has-text("Delete")').first
                delete_button.wait_for(state="visible", timeout=3000)
                
                # Click Delete button
                delete_button.click()
                page.wait_for_timeout(1000)
                
                # Click OK on confirmation dialog
                ok_button = page.locator('button:has-text("ok")').first
                ok_button.wait_for(state="visible", timeout=3000)
                ok_button.click()
                page.wait_for_timeout(1500)
                
                delete_count += 1
                record_step(results, f"Deleted item #{delete_count}", "pass", page)
                
            except Exception:
                # No more Delete buttons found
                record_step(results, f"All items deleted (total: {delete_count})", "pass", page, f"Deleted {delete_count} items")
                break

        try:
            # Step 10: Select Suter Deutschland GmbH from User dropdown
            user_dropdown = page.locator('mat-select').filter(has_text="User").first
            user_dropdown.wait_for(state="visible", timeout=5000)
            user_dropdown.click()
            page.wait_for_timeout(1000)
            
            sud_option = page.locator('mat-option:has-text("Suter Deutschland GmbH")').first
            sud_option.wait_for(state="visible", timeout=3000)
            sud_option.click()
            page.wait_for_timeout(1000)
            record_step(results, "Selected Suter Deutschland GmbH from User dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Suter Deutschland GmbH from User dropdown", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 11: Click Save button
            save_button = page.locator('button[mat-flat-button][color="primary"]:has-text("Save")').first
            save_button.wait_for(state="visible", timeout=5000)
            save_button.click()
            page.wait_for_timeout(2000)
            record_step(results, "Clicked Save button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Save button", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 12: Switch to SUD tenant
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            
            tenant_option = page.locator('mat-option:has-text("SUD")').first
            tenant_option.wait_for(state="visible", timeout=5000)
            tenant_option.click()
            page.wait_for_timeout(2000)
            record_step(results, "Switched to SUD tenant", "pass", page)
        except Exception as exc:
            record_step(results, "Switched to SUD tenant", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 13: Click on Market Place again
            marketplace_link = page.locator('span:has-text("Market Place")').first
            marketplace_link.wait_for(state="visible", timeout=5000)
            marketplace_link.click()
            page.wait_for_timeout(2000)
            record_step(results, "Navigated to Market Place in SUD", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Market Place in SUD", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 14: Click on Warm air heaters tab again
            warm_air_heaters_tab = page.locator('a[mat-tab-link]:has-text("Warm air heaters")').first
            warm_air_heaters_tab.wait_for(state="visible", timeout=5000)
            warm_air_heaters_tab.click()
            page.wait_for_timeout(2000)
            record_step(results, "Clicked on Warm air heaters tab in SUD", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked on Warm air heaters tab in SUD", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Step 15: Verify the first product name matches the one from SET
            first_product_link_sud = page.locator('mat-cell.mat-column-name a').first
            first_product_link_sud.wait_for(state="visible", timeout=5000)
            product_name_sud = first_product_link_sud.inner_text()
            
            if product_name == product_name_sud:
                record_step(results, f"Product name matches in SUD: {product_name_sud}", "pass", page, f"Expected: {product_name}, Found: {product_name_sud}")
            else:
                record_step(results, f"Product name mismatch", "fail", page, f"Expected: {product_name}, Found: {product_name_sud}")
        except Exception as exc:
            record_step(results, "Verify product name in SUD", "fail", page, str(exc))
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)
            return

        try:
            # Take final screenshot
            page.screenshot(path=str(SCREENSHOT_DIR / "final-marketplace-sync-test-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, f"Final screenshot captured - Marketplace transfer test complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot captured", "fail", page, str(exc))
        finally:
            finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video)


def finalize_test(page, browser, context, test_start_time, test_metadata, results, video_filename, record_video, headless, keep_video):
    """Finalize test execution, save results, and clean up resources."""
    # Save video if recording
    if record_video and not headless:
        try:
            page.close()
            video_path = page.video.path()
            video_filename = Path(video_path).name
            video_path = convert_video_to_mp4(video_path)
            video_filename = Path(video_path).name
            print(f"Video saved to: {video_path}")
        except Exception:
            pass
    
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
    parser = argparse.ArgumentParser(description="Run Playwright marketplace transfer test (SET to SUD) with optional headless mode")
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
    run_marketplace_transfer_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
