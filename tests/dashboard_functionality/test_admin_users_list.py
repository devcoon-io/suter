"""
Test case: Admin Users List
Verifies that a user can successfully log in, navigate to Admin Users page,
and see a list of admin users.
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
test_name = "Admin Users List"
test_description = "Verifies that a user can successfully log in, navigate to Admin Users page, and see a list of admin users."
test_group = "Dashboard Functionality"
test_slug = "admin_users_list"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"
CONFIG_DASHBOARD_URL = "https://st.sutertechnologies.com/superAdmin/config"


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


def run_admin_users_list_test(headless=True, record_video=False, keep_video=False):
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

        # ── LOAD LOGIN PAGE ────────────────────────────────────────────────────
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
            record_step(results, "Login page loaded", "pass", page)
        except PlaywrightTimeoutError as exc:
            record_step(results, "Login page loaded", "fail", page, f"Timeout loading login page: {exc}")
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY LOGIN FORM ELEMENTS ─────────────────────────────────────────
        try:
            email_input = page.locator('input[formcontrolname="username"]').first
            email_input.wait_for(state="visible", timeout=5000)
            
            password_input = page.locator('input[formcontrolname="password"]').first
            password_input.wait_for(state="visible", timeout=5000)
            
            login_button = page.locator('button[type="submit"]:has-text("login")').first
            login_button.wait_for(state="visible", timeout=5000)
            
            record_step(results, "Login form elements present", "pass", page)
        except Exception as exc:
            record_step(results, "Login form elements present", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── FILL CREDENTIALS ───────────────────────────────────────────────────
        try:
            email_input = page.locator('input[formcontrolname="username"]').first
            email_input.fill(EMAIL)
            
            password_input = page.locator('input[formcontrolname="password"]').first
            password_input.fill(PASSWORD)
            record_step(results, "Filled credentials", "pass", page)
        except Exception as exc:
            record_step(results, "Filled credentials", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── SUBMIT LOGIN FORM ──────────────────────────────────────────────────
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

        # ── VERIFY LOGIN SUCCESSFUL ────────────────────────────────────────────
        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful - URL changed", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful - URL changed", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY ON CONFIG DASHBOARD ─────────────────────────────────────────
        try:
            # Wait for navigation to complete
            page.wait_for_timeout(2000)
            
            # Check if we're on the config dashboard URL
            current_url = page.url
            if CONFIG_DASHBOARD_URL in current_url:
                record_step(results, f"On config dashboard: {current_url}", "pass", page)
            else:
                record_step(
                    results, 
                    "On config dashboard", 
                    "fail", 
                    page, 
                    f"Expected URL to contain '{CONFIG_DASHBOARD_URL}', but got '{current_url}'"
                )
        except Exception as exc:
            record_step(results, "On config dashboard", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY GENERAL SETTINGS HEADING ────────────────────────────────────
        try:
            # Look for the "General settings" heading to confirm dashboard loaded
            general_settings_heading = page.locator('h2:has-text("General settings")').first
            general_settings_heading.wait_for(state="visible", timeout=10000)
            
            heading_text = general_settings_heading.inner_text().strip()
            record_step(
                results, 
                f"Config dashboard loaded - 'General settings' heading found: {heading_text}", 
                "pass", 
                page
            )
        except Exception as exc:
            record_step(
                results, 
                "Config dashboard loaded - 'General settings' heading found", 
                "fail", 
                page, 
                str(exc)
            )
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK ADMIN USERS BUTTON ───────────────────────────────────────────
        try:
            admin_users_link = page.locator('a:has-text("Admin Users")').first
            admin_users_link.wait_for(state="visible", timeout=10000)
            admin_users_link.click()
            page.wait_for_timeout(3000)
            record_step(results, "Clicked Admin Users button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Admin Users button", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY ADMIN USERS TABLE LOADED ────────────────────────────────────
        try:
            # Wait for the table body to be visible
            table_body = page.locator('tbody[role="rowgroup"]').first
            table_body.wait_for(state="visible", timeout=10000)
            record_step(results, "Admin Users table loaded", "pass", page)
        except Exception as exc:
            record_step(results, "Admin Users table loaded", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY ADMIN USERS ARE LISTED ──────────────────────────────────────
        try:
            # Find all table rows with admin user data
            admin_rows = page.locator('tbody[role="rowgroup"] tr[role="row"].mat-row')
            admin_rows.first.wait_for(state="visible", timeout=10000)
            
            # Count the number of admin users
            admin_count = admin_rows.count()
            
            if admin_count > 1:
                # Get some sample usernames to verify data is present
                sample_usernames = []
                for i in range(min(3, admin_count)):
                    username_cell = admin_rows.nth(i).locator('td.mat-column-username a').first
                    username = username_cell.inner_text().strip()
                    sample_usernames.append(username)
                
                record_step(
                    results,
                    f"Admin users listed successfully - Found {admin_count} users",
                    "pass",
                    page,
                    f"Sample users: {', '.join(sample_usernames)}"
                )
            elif admin_count == 1:
                # Only one admin user found
                username_cell = admin_rows.first.locator('td.mat-column-username a').first
                username = username_cell.inner_text().strip()
                record_step(
                    results,
                    f"Admin users listed - Found 1 user: {username}",
                    "pass",
                    page
                )
            else:
                # No admin users found - test fails
                record_step(
                    results,
                    "Admin users listed",
                    "fail",
                    page,
                    "No admin users found in the table"
                )
        except Exception as exc:
            record_step(results, "Admin users listed", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY TABLE STRUCTURE ─────────────────────────────────────────────
        try:
            # Verify the first row has expected columns (username, company, role, active, 2FA)
            first_row = admin_rows.first
            
            # Check for username column
            username_col = first_row.locator('td.mat-column-username').first
            username_col.wait_for(state="visible", timeout=5000)
            
            # Check for role column
            role_col = first_row.locator('td.mat-column-roleId').first
            role_col.wait_for(state="visible", timeout=5000)
            role_text = role_col.inner_text().strip()
            
            record_step(
                results,
                f"Table structure verified - columns present with role: {role_text}",
                "pass",
                page
            )
        except Exception as exc:
            record_step(results, "Table structure verified", "fail", page, str(exc))

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-admin-users-list-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot - Admin Users list test complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot", "fail", page, str(exc))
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
    parser = argparse.ArgumentParser(description="Run Admin Users list test")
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
    run_admin_users_list_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
