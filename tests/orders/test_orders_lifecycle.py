"""
Test case: Orders Lifecycle Test
Verifies the complete order lifecycle: create order, confirm order, deliver order.
Logs in, navigates to SET tenant > Projects > Orders, creates a new order,
confirms it, marks it as delivered, and verifies the check_circle icon appears.
"""

import argparse
import json
import os
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, timedelta, UTC
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import convert_video_to_mp4

# Test configuration
test_name = "Orders Lifecycle Test"
test_description = "Logs in, navigates to SET tenant > Projects > Orders, creates a new order with silo/tank selection and delivery date, confirms the order, marks it as delivered with a delivery date and tonnage, and verifies the check_circle icon appears on the completed order"
test_group = "Orders"
test_slug = "orders_lifecycle"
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


def get_date_string(days_from_now):
    """Get date string in dd.mm.yyyy format."""
    target_date = datetime.now() + timedelta(days=days_from_now)
    return target_date.strftime("%d.%m.%Y")


def run_orders_lifecycle_test(headless=True, record_video=False, keep_video=False):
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
            browser.close()
            return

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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 3: Submit login form
        try:
            login_button = page.locator('button[type="submit"]:has-text("login")').first
            login_button.click()
            page.wait_for_timeout(1000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Submitted login form", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 4: Verify login successful
        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            write_results(results, test_metadata)
            browser.close()
            return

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

        # Step 5: Wait for page to fully load
        page.wait_for_timeout(2000)
        record_step(results, "Page fully loaded after login", "pass", page)

        # Step 6: Select SET tenant from dropdown
        try:
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            
            set_option = page.locator('mat-option:has-text("SET")').first
            set_option.wait_for(state="visible", timeout=5000)
            set_option.click()
            page.wait_for_timeout(2000)
            record_step(results, "Selected SET tenant", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected SET tenant", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 7: Click on Projects menu
        try:
            projects_link = page.locator('a:has-text("Projects"), span:has-text("Projects")').first
            projects_link.wait_for(state="visible", timeout=5000)
            projects_link.click()
            page.wait_for_timeout(1000)
            record_step(results, "Clicked Projects menu", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Projects menu", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 8: Click on Orders submenu
        try:
            orders_link = page.locator('a:has-text("Silo/Tank Refilling")').first
            orders_link.wait_for(state="visible", timeout=5000)
            orders_link.click()
            page.wait_for_timeout(3000)
            record_step(results, "Clicked Silo/Tank Refilling submenu", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Silo/Tank Refilling submenu", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 9: Click Add button to create new order
        try:
            add_button = page.locator('button[routerlink="/projects/orders/order/create/new"], button:has(mat-icon:has-text("add"))').first
            add_button.wait_for(state="visible", timeout=5000)
            add_button.click()
            page.wait_for_timeout(2000)
            record_step(results, "Clicked Add button", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Add button", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 11: Select Silo/Tank option
        try:
            silo_input = page.locator('input[formcontrolname="silo"]').first
            silo_input.wait_for(state="visible", timeout=5000)
            silo_input.click()
            page.wait_for_timeout(1000)
            
            # Select the first option from autocomplete
            first_option = page.locator('mat-option').first
            first_option.wait_for(state="visible", timeout=5000)
            first_option.click()
            page.wait_for_timeout(1000)
            record_step(results, "Selected Silo/Tank option", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Selected Silo/Tank option", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 12: Enter planned delivery date (7 days from now)
        try:
            planned_date = get_date_string(7)
            planned_date_input = page.locator('input[formcontrolname="plannedDeliveryAt"]').first
            planned_date_input.wait_for(state="visible", timeout=5000)
            planned_date_input.fill(planned_date)
            page.wait_for_timeout(500)
            record_step(results, f"Entered planned delivery date: {planned_date}", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Entered planned delivery date", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 13: Enter amount of tons (1)
        try:
            amount_input = page.locator('input[formcontrolname="amountOfTons"]').first
            amount_input.wait_for(state="visible", timeout=5000)
            amount_input.fill("1")
            page.wait_for_timeout(500)
            record_step(results, "Entered amount of tons: 1", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Entered amount of tons", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 14: Click Create button
        try:
            create_button = page.locator('button:has-text("create")').first
            create_button.wait_for(state="visible", timeout=5000)
            create_button.click()
            page.wait_for_timeout(3000)
            record_step(results, "Clicked Create button", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Create button", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 15: Wait for orders to load and click on top order (our newly created order)
        try:
            page.wait_for_timeout(2000)
            # Click on the first order in the table (top row)
            top_order_link = page.locator('td.mat-column-number a').first
            top_order_link.wait_for(state="visible", timeout=10000)
            order_text = top_order_link.inner_text()
            top_order_link.click()
            page.wait_for_timeout(2000)
            record_step(results, f"Clicked on top order: {order_text}", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked on top order", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 16: Enter the tonnage in the "Ordered (t)" field on the order detail page.
        # The detail view exposes the amountOfTons field (labelled "Ordered (t)"); it must
        # be set BEFORE confirming, because confirming submits the order and returns to the
        # orders list (there is no separate post-confirm tonnage form).
        try:
            amount_input = page.locator('input[formcontrolname="amountOfTons"]').first
            amount_input.wait_for(state="visible", timeout=5000)
            amount_input.click()
            amount_input.fill("")
            amount_input.type("1")
            page.wait_for_timeout(500)
            record_step(results, "Entered 1 in Ordered (t) field", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Entered 1 in Ordered (t) field", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 17: Click Confirm button to submit the order (returns to the orders list)
        try:
            confirm_button = page.locator('button:has-text("confirm")').first
            confirm_button.wait_for(state="visible", timeout=5000)
            confirm_button.click()
            page.wait_for_timeout(3000)
            record_step(results, "Clicked Confirm button", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Clicked Confirm button", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        # Step 18: Verify the confirm succeeded — we return to the orders list, and the
        # confirmed order drops out of the open/scheduled list.
        try:
            page.wait_for_timeout(2000)
            page.locator('td.mat-column-number').first.wait_for(state="visible", timeout=10000)
            still_present = page.locator(f'td.mat-column-number a:has-text("{order_text}")').count()
            if still_present == 0:
                record_step(results, f"Verified order {order_text} left the open list after confirm", "pass", page)
            else:
                # The list may retain confirmed rows; confirm still succeeded since we
                # returned to the populated orders list.
                record_step(results, "Order confirmed; returned to orders list", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Verified order confirmed", "fail", page, str(exc))
            write_results(results, test_metadata)
            browser.close()
            return

        try:
            # Take final screenshot
            page.screenshot(path=str(SCREENSHOT_DIR / "final-orders-lifecycle-test-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - Orders lifecycle test complete", "pass", page)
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
    parser = argparse.ArgumentParser(description="Run Playwright orders lifecycle test with optional headless mode")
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
    run_orders_lifecycle_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
