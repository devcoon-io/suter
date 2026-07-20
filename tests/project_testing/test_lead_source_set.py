"""
Test case: Project References Validation (SET) - English
Logs in, selects SET tenant, navigates to project creation, opens the Lead Source
dropdown, and verifies all expected reference options are present.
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

test_name = "Lead Source Validation (SET)"
test_description = "Logs in, selects SET tenant, navigates to project creation, opens the Lead Source dropdown, and verifies all expected English reference options are present"
test_group = "Project Testing"
test_slug = "lead_source_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

EXPECTED_OPTIONS = [
    "Website Contact Form",
    "Website Project Planner",
    "Direct Email Inquiry (e.g., tender requests)",
    "Social Media",
    "Internet Research",
    "Platform Leads (login-based platforms, e.g., portals requiring user accounts)",
    "Phone Inquiry (existing or referred customer)",
    "Customer visits (proactive)",
    "Existing relationships",
    "Supplier leads",
]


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


def run_project_references_test(headless=True, record_video=False, keep_video=False):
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
            write_results(results, test_metadata)
            raise

        # ── Navigate to Projects > Proposal ────────────────────
        def click_projects_menu():
            projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first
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
            # Handle incomplete offer popup if it appears
            try:
                no_button = page.locator('button:has-text("No")').first
                if no_button.is_visible(timeout=3000):
                    no_button.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass

        try:
            retry_step(click_proposal_tab)
            record_step(results, "Clicked Proposal tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Proposal tab", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── Verify each Lead Source option one by one ──────────
        for expected_option in EXPECTED_OPTIONS:
            def verify_option(opt=expected_option):
                # Dismiss any lingering overlay
                page.keyboard.press("Escape")
                page.wait_for_timeout(500)

                lead_source_dropdown = page.locator('mat-select[formcontrolname="leadSource"]').first
                lead_source_dropdown.wait_for(state="visible", timeout=5000)
                lead_source_dropdown.click()
                page.wait_for_timeout(1000)

                option_locator = page.locator(f'mat-option:has-text("{opt}")').first
                option_locator.wait_for(state="visible", timeout=5000)
                option_locator.click()
                page.wait_for_timeout(500)

            try:
                retry_step(verify_option)
                record_step(results, f"Verified option: {expected_option}", "pass", page)
            except Exception as exc:
                record_step(results, f"Verified option: {expected_option}", "fail", page, str(exc))
                write_results(results, test_metadata)
                raise

        # Final screenshot
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-project-references-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - Project References test complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot captured", "fail", page, str(exc))

        # ── Cleanup ────────────────────────────────────────────
        if record_video and not headless:
            page.close()
            video_path = page.video.path()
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
                video_path_obj = ARTIFACT_DIR / "videos" / video_filename
                if video_path_obj.exists():
                    os.remove(video_path_obj)
                    print(f"Test passed - video deleted: {video_filename}")
                    if "video_file" in test_metadata:
                        del test_metadata["video_file"]
                    write_results(results, test_metadata)

        print(f"Test completed. Results saved to {RESULTS_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run project references validation test (English)")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode")
    parser.add_argument("--record-video", action="store_true", help="Record video (only works in non-headless mode)")
    parser.add_argument("--keep-video", action="store_true", default=False, help="Keep video files even when test passes")
    args = parser.parse_args()
    run_project_references_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
