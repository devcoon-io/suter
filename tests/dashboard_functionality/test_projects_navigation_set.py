"""
Test case: Projects Tab Navigation Test (SET)
Verifies that all options in the Projects tab can be opened and display correctly.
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

from utils.nav_tabs import nav_tab, active_nav_tab_text
from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import convert_video_to_mp4
from utils import auth_helper

# Test configuration
test_name = "Projects Tab Navigation Test (SET)"
test_description = "Verifies that all options in the Projects tab can be opened and display correctly for SET tenant."
test_group = "Dashboard Functionality"
test_slug = "projects_navigation_set"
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
        try:
            page.screenshot(path=str(screenshot_path), full_page=False, type="jpeg", quality=50)
            entry["screenshot"] = str(screenshot_path)
        except Exception:
            pass
    results.append(entry)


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


def run_projects_navigation_test(headless=True, record_video=False, keep_video=False):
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
    has_failures = False

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized"])
        
        # Configure video recording if enabled and not in headless mode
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

        # ==================== LOGIN ====================
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
            record_step(results, "Login page loaded", "pass", page)
        except PlaywrightTimeoutError as exc:
            record_step(results, "Login page loaded", "fail", page, f"Timeout loading login page: {exc}")
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            browser.close()
            return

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
            browser.close()
            return

        try:
            login_button = page.locator('button[type="submit"]:has-text("login")').first
            login_button.click()
            page.wait_for_timeout(1000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:
            record_step(results, "Submitted login form", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            browser.close()
            return

        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            write_results(results, test_metadata)
            browser.close()
            return

        # ==================== SELECT SET TENANT ====================
        try:
            auth_helper.select_tenant(page, "SET")
            record_step(results, "Selected SET tenant", "pass", page)
        except Exception as exc:
            record_step(results, "Selected SET tenant", "fail", page, str(exc))
            has_failures = True

        # ==================== CLICK PROJECTS TAB ====================
        try:
            projects_link = page.locator('a:has-text("Projects")').first
            projects_link.wait_for(state="visible", timeout=5000)
            projects_link.click()
            page.wait_for_timeout(2000)
            record_step(results, "Clicked Projects tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Projects tab", "fail", page, str(exc))
            has_failures = True

        # ==================== VERIFY PROJECTS PAGE (Kanban Board) ====================
        try:
            offered_tab = page.locator('span.md-title:has-text("Offered")')
            offered_tab.wait_for(state="visible", timeout=10000)
            record_step(results, "Projects page loaded - Offered tab visible", "pass", page)
        except Exception as exc:
            record_step(results, "Projects page loaded - Offered tab visible", "fail", page, str(exc))
            has_failures = True

        # ==================== CLICK PROPOSAL ====================
        try:
            proposal_link = page.locator('a:has-text("Proposal")').first
            proposal_link.wait_for(state="visible", timeout=5000)
            proposal_link.click()
            page.wait_for_timeout(2000)
            
            # Check for either the popup dialog or the Application step
            popup_title = page.locator('h2.mat-dialog-title:has-text("An unfinished proposal version was found.")')
            application_step = page.locator('div.mat-step-text-label:has-text("Application")')
            
            # Wait for either element to be visible
            try:
                popup_title.wait_for(state="visible", timeout=5000)
                record_step(results, "Proposal page loaded - Popup dialog visible", "pass", page)
                # Close the popup if it appeared
                try:
                    close_button = page.locator('button:has-text("No")').first
                    close_button.click()
                    page.wait_for_timeout(1000)
                except Exception:
                    pass
            except Exception:
                application_step.wait_for(state="visible", timeout=5000)
                record_step(results, "Proposal page loaded - Application step visible", "pass", page)
        except Exception as exc:
            record_step(results, "Proposal page loaded", "fail", page, str(exc))
            has_failures = True

        # ==================== CLICK POTENTIAL PROJECT ====================
        try:
            potential_link = page.locator('a:has-text("Potential Project")').first
            potential_link.wait_for(state="visible", timeout=5000)
            potential_link.click()
            page.wait_for_timeout(2000)
            
            # First wait for paginator to confirm page loaded
            paginator = page.locator('div.mat-paginator-page-size-label:has-text("Rows per page:")')
            paginator.wait_for(state="visible", timeout=10000)
            
            # Then verify Project header is present
            project_header = page.locator('div.mat-sort-header-content:has-text("Project")').first
            project_header.wait_for(state="visible", timeout=5000)
            record_step(results, "Potential Project page loaded - Project header visible", "pass", page)
        except Exception as exc:
            record_step(results, "Potential Project page loaded", "fail", page, str(exc))
            has_failures = True

        # ==================== CLICK SILO/TANK REFILLING ====================
        try:
            silo_link = page.locator('a:has-text("Silo/Tank Refilling")').first
            silo_link.wait_for(state="visible", timeout=5000)
            silo_link.click()
            page.wait_for_timeout(2000)

            # Open / Confirmed / Delivered moved from mat-tab-link to app-toolbar-nav-bar.
            open_tab = nav_tab(page, "Open")
            open_tab.wait_for(state="visible", timeout=10000)
            confirmed_tab = nav_tab(page, "Confirmed")
            confirmed_tab.wait_for(state="visible", timeout=5000)
            delivered_tab = nav_tab(page, "Delivered")
            delivered_tab.wait_for(state="visible", timeout=5000)
            assert active_nav_tab_text(page).lower() == "open", \
                f"orders list opened on {active_nav_tab_text(page)!r}, expected Open"
            record_step(results, "Silo/Tank Refilling page loaded - Open, Confirmed, Delivered tabs visible", "pass", page)
        except Exception as exc:
            record_step(results, "Silo/Tank Refilling page loaded", "fail", page, str(exc))
            has_failures = True

        # ==================== CLICK TIME SHEET ====================
        try:
            timesheet_link = page.locator('a:has-text("Time Sheet")').first
            timesheet_link.wait_for(state="visible", timeout=5000)
            timesheet_link.click()
            page.wait_for_timeout(2000)
            
            project_header = page.locator('div.mat-sort-header-content:has-text("Project")')
            project_header.wait_for(state="visible", timeout=10000)
            record_step(results, "Time Sheet page loaded - Project header visible", "pass", page)
        except Exception as exc:
            record_step(results, "Time Sheet page loaded", "fail", page, str(exc))
            has_failures = True

        # ==================== CLICK MATERIAL LIST ====================
        try:
            material_link = page.locator('a:has-text("Material List")').first
            material_link.wait_for(state="visible", timeout=5000)
            material_link.click()
            page.wait_for_timeout(2000)
            
            date_header = page.locator('div.mat-sort-header-content:has-text("Date")')
            date_header.wait_for(state="visible", timeout=10000)
            record_step(results, "Material List page loaded - Date header visible", "pass", page)
        except Exception as exc:
            record_step(results, "Material List page loaded", "fail", page, str(exc))
            has_failures = True

        # ==================== CLICK BILLING DASHBOARD ====================
        try:
            billing_link = page.locator('a:has-text("Billing Dashboard")').first
            billing_link.wait_for(state="visible", timeout=5000)
            billing_link.click()
            page.wait_for_timeout(2000)
            
            # SILO-2252 added a "Project Manager" column, so match the name column's header.
            project_header = page.locator('app-billing-dashboard th.mat-column-name div.mat-sort-header-content',
                                          has_text=re.compile(r"^\s*Project\s*$"))
            project_header.wait_for(state="visible", timeout=10000)
            record_step(results, "Billing Dashboard page loaded - Project header visible", "pass", page)
        except Exception as exc:
            record_step(results, "Billing Dashboard page loaded", "fail", page, str(exc))
            has_failures = True

        # ==================== CLICK REGIONS ====================
        try:
            regions_link = page.locator('a:has-text("Regions")').first
            regions_link.wait_for(state="visible", timeout=5000)
            regions_link.click()
            page.wait_for_timeout(2000)
            
            sales_regions_header = page.locator('th.mat-column-sales-region:has-text("Sales Regions")')
            sales_regions_header.wait_for(state="visible", timeout=10000)
            record_step(results, "Regions page loaded - Sales Regions header visible", "pass", page)
        except Exception as exc:
            record_step(results, "Regions page loaded", "fail", page, str(exc))
            has_failures = True

        # ==================== FINAL SCREENSHOT ====================
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-projects-navigation-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - Projects navigation test complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot captured", "fail", page, str(exc))
        finally:
            # Save video if recording
            if record_video:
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Playwright projects navigation test with optional headless mode")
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
    run_projects_navigation_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
