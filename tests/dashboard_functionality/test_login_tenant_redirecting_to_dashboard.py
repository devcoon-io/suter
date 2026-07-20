"""
Test case: Login, Tenant Selection, and Dashboard Redirect
Verifies that a user can successfully log in, select SET tenant,
get redirected to the dashboard, and see the ongoing projects widget.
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
test_name = "Login, Tenant Selection, and Dashboard Redirect"
test_description = "Verifies that a user can successfully log in, select SET tenant, get redirected to the dashboard, and see the ongoing projects widget."
test_group = "Dashboard Functionality"
test_slug = "login_tenant_redirecting_to_dashboard"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"
DASHBOARD_URL = "https://st.sutertechnologies.com/dashboard"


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


def run_login_tenant_dashboard_test(headless=True, record_video=False, keep_video=False):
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

        # ── SELECT SET FROM DROPDOWN ───────────────────────────────────────────
        try:
            page.wait_for_timeout(2000)
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            
            set_option = page.locator('mat-option:has-text("SET")').first
            set_option.click()
            page.wait_for_timeout(2000)
            record_step(results, "Selected SET from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected SET from dropdown", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY REDIRECT TO DASHBOARD ───────────────────────────────────────
        try:
            # Wait for navigation to complete
            page.wait_for_timeout(2000)
            
            # Check if we're on the dashboard URL
            current_url = page.url
            if DASHBOARD_URL in current_url:
                record_step(results, f"Redirected to dashboard: {current_url}", "pass", page)
            else:
                record_step(
                    results, 
                    "Redirected to dashboard", 
                    "fail", 
                    page, 
                    f"Expected URL to contain '{DASHBOARD_URL}', but got '{current_url}'"
                )
        except Exception as exc:
            record_step(results, "Redirected to dashboard", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY ONGOING PROJECTS WIDGET LOADED ──────────────────────────────
        try:
            # Wait for the projects widget to be visible
            projects_widget = page.locator('app-projects-widget').first
            projects_widget.wait_for(state="visible", timeout=10000)
            record_step(results, "Projects widget loaded", "pass", page)
        except Exception as exc:
            record_step(results, "Projects widget loaded", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY "ONGOING PROJECTS" TEXT PRESENT ─────────────────────────────
        try:
            # Look for the "Ongoing projects" text
            ongoing_projects_text = page.locator('p:has-text("Ongoing projects")').first
            ongoing_projects_text.wait_for(state="visible", timeout=10000)
            
            text_content = ongoing_projects_text.inner_text().strip()
            record_step(
                results, 
                f"'Ongoing projects' text found: {text_content}", 
                "pass", 
                page
            )
        except Exception as exc:
            record_step(
                results, 
                "'Ongoing projects' text found", 
                "fail", 
                page, 
                str(exc)
            )
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY ONGOING PROJECTS COUNT LINK ─────────────────────────────────
        try:
            # Look for the ongoing projects count link
            ongoing_projects_link = page.locator('div.ongoing-projects-block a[routerlink="/projects/kanbanBoard"]').first
            ongoing_projects_link.wait_for(state="visible", timeout=5000)
            
            count_text = ongoing_projects_link.inner_text().strip()
            record_step(
                results, 
                f"Ongoing projects count displayed: {count_text}", 
                "pass", 
                page
            )
        except Exception as exc:
            record_step(
                results, 
                "Ongoing projects count displayed", 
                "fail", 
                page, 
                str(exc)
            )

        # ── VERIFY LATEST PROJECTS SECTION ─────────────────────────────────────
        try:
            # Look for "Latest Projects" text
            latest_projects_text = page.locator('p:has-text("Latest Projects")').first
            latest_projects_text.wait_for(state="visible", timeout=5000)
            
            record_step(
                results, 
                "'Latest Projects' section found", 
                "pass", 
                page
            )
        except Exception as exc:
            record_step(
                results, 
                "'Latest Projects' section found", 
                "fail", 
                page, 
                str(exc)
            )

        # ── VERIFY PROJECT CARDS PRESENT ───────────────────────────────────────
        try:
            # Check if there are any project cards (mat-card elements)
            project_cards = page.locator('app-projects-widget mat-card')
            
            # Wait a bit for cards to load
            page.wait_for_timeout(1000)
            
            card_count = project_cards.count()
            
            if card_count > 0:
                # Get the first card's title as a sample
                first_card_title = project_cards.first.locator('mat-card-title').first
                sample_title = first_card_title.inner_text().strip()
                
                record_step(
                    results,
                    f"Project cards displayed - Found {card_count} projects",
                    "pass",
                    page,
                    f"Sample project: {sample_title}"
                )
            else:
                record_step(
                    results,
                    "Project cards displayed",
                    "pass",
                    page,
                    "No project cards found (may be expected if no recent projects)"
                )
        except Exception as exc:
            record_step(results, "Project cards displayed", "fail", page, str(exc))

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-dashboard-redirect-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot - Dashboard redirect test complete", "pass", page)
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
    parser = argparse.ArgumentParser(description="Run login, tenant selection, and dashboard redirect test")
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
    run_login_tenant_dashboard_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
