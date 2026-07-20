"""
Test case: CRM - Comment in Project appears in CRM Customers (SET)
Adds a uniquely-named comment to the first Active project of the first customer
in the CRM customers list, then verifies the comment appears in the
Comments / Meeting Notes section of that customer's CRM page.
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
from utils.helpers import convert_video_to_mp4

test_name = "CRM - Comment in Project appears in CRM Customers (SET)"
test_description = (
    "Verifies that a comment added to a project appears in the CRM customer view by logging in, "
    "selecting the SET tenant, navigating to CRM Customers, opening the first customer, expanding "
    "all projects, clicking the first Active project, navigating to its Comments tab, filling in a "
    "uniquely-named subject, selecting type Event, entering body text, clicking Add, then navigating "
    "back to the CRM Customers page, re-opening the same customer, scrolling to the Comments / Meeting "
    "Notes section, and confirming the new comment's subject and message text match the values entered."
)
test_group = "CRM"
test_slug = "crm_customers_comments_set"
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


def write_results(results, test_metadata=None):
    all_passed = all(step.get("status") == "pass" for step in results)
    output = {"overall_status": "pass" if all_passed else "fail", "steps": results}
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
    raise last_error


def run_crm_customers_comments_test(headless=True, record_video=False, keep_video=False):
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
        "test_case_number": get_test_case_id(__file__),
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

        # ── LOGIN ──────────────────────────────────────────────────────────────
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
            record_step(results, "Login page loaded", "pass", page)
        except PlaywrightTimeoutError as exc:
            record_step(results, "Login page loaded", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        try:
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            record_step(results, "Filled credentials", "pass", page)
        except Exception as exc:
            record_step(results, "Filled credentials", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        try:
            page.locator('button[type="submit"]:has-text("login")').first.click()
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
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── SELECT SET TENANT ──────────────────────────────────────────────────
        def select_set_dropdown():
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            set_option = page.locator('mat-option:has-text("SET")').first
            set_option.wait_for(state="visible", timeout=10000)
            set_option.click()
            page.wait_for_timeout(1000)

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
            link = page.locator('a:has(mat-icon[data-mat-icon-name="customer"]) span:has-text("Customers")').first
            link.wait_for(state="visible", timeout=10000)
            link.click()
            page.wait_for_timeout(5000)

        try:
            retry_step(click_customers_menu)
            record_step(results, "Navigated to Customers page", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Customers page", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK FIRST CUSTOMER ───────────────────────────────────────────────
        def click_first_customer():
            first_link = page.locator('a.customer-info-name').first
            first_link.wait_for(state="visible", timeout=15000)
            customer_name = first_link.inner_text().strip()
            first_link.click()
            page.wait_for_timeout(8000)
            return customer_name

        try:
            customer_name = retry_step(click_first_customer)
            record_step(results, f"Opened first customer: {customer_name}", "pass", page)
        except Exception as exc:
            record_step(results, "Opened first customer", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── WAIT FOR CUSTOMER PAGE TO LOAD (General tab visible) ───────────────
        try:
            general_tab = page.locator('a.mat-tab-link:has-text("General")').first
            general_tab.wait_for(state="visible", timeout=60000)
            page.wait_for_timeout(1000)
            record_step(results, "Customer page loaded (General tab visible)", "pass", page)
        except Exception as exc:
            record_step(results, "Customer page loaded (General tab visible)", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── SCROLL TO PROJECTS SECTION ─────────────────────────────────────────
        try:
            projects_heading = page.locator('h6:has-text("Projects")').first
            try:
                projects_heading.wait_for(state="visible", timeout=20000)
            except PlaywrightTimeoutError:
                page.wait_for_timeout(60000)
                projects_heading.wait_for(state="visible", timeout=20000)
            projects_heading.scroll_into_view_if_needed()
            page.wait_for_timeout(1000)
            record_step(results, "Scrolled to Projects section", "pass", page)
        except Exception as exc:
            record_step(results, "Scrolled to Projects section", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── EXPAND ALL PROJECTS ────────────────────────────────────────────────
        try:
            show_all_btn = page.locator('div.button-all-show:has-text("Show All Projects")').first
            show_all_btn.wait_for(state="visible", timeout=10000)
            show_all_btn.scroll_into_view_if_needed()
            show_all_btn.click()
            page.wait_for_timeout(5000)
            record_step(results, "Clicked Show All Projects", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Show All Projects", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── FIND AND CLICK FIRST ACTIVE PROJECT ────────────────────────────────
        def click_first_active_project():
            active_row = page.locator('tr.mat-row').filter(
                has=page.locator('td.mat-column-titleState:has-text("Active")')
            ).first
            active_row.wait_for(state="visible", timeout=30000)
            active_row.scroll_into_view_if_needed()
            project_link = active_row.locator('td.mat-column-name a').first
            project_link.wait_for(state="visible", timeout=10000)
            project_name = project_link.inner_text().strip()
            project_link.click()
            page.wait_for_timeout(3000)
            return project_name

        try:
            project_name = retry_step(click_first_active_project)
            record_step(results, f"Opened first Active project: {project_name}", "pass", page)
        except Exception as exc:
            record_step(results, "Opened first Active project", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── NAVIGATE TO COMMENTS TAB ───────────────────────────────────────────
        try:
            # Get current project URL and change navItem to comments
            current_url = page.url
            if "navItem=" in current_url:
                comments_url = current_url.split("navItem=")[0] + "navItem=comments"
            else:
                comments_url = current_url + ("&" if "?" in current_url else "?") + "navItem=comments"
            
            page.goto(comments_url)
            page.wait_for_timeout(2000)
            record_step(results, "Navigated to Comments section", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Comments section", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── GENERATE UNIQUE COMMENT TEXT ───────────────────────────────────────
        comment_text = f"TEST_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"
        record_step(results, f"Generated comment text: {comment_text}", "pass", page)

        # ── FILL SUBJECT ───────────────────────────────────────────────────────
        try:
            subject_input = page.locator('input[formcontrolname="subject"]').first
            subject_input.wait_for(state="visible", timeout=5000)
            subject_input.click()
            subject_input.fill(comment_text)
            page.wait_for_timeout(300)
            record_step(results, "Filled Subject field", "pass", page)
        except Exception as exc:
            record_step(results, "Filled Subject field", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── SELECT TYPE = EVENT ────────────────────────────────────────────────
        try:
            type_select = page.locator('mat-select').filter(
                has=page.locator('span.mat-select-placeholder:has-text("Type")')
            ).first
            type_select.wait_for(state="visible", timeout=5000)
            type_select.click()
            page.wait_for_timeout(700)
            event_option = page.locator('mat-option:has-text("Event")').first
            event_option.wait_for(state="visible", timeout=5000)
            event_option.click()
            page.wait_for_timeout(500)
            record_step(results, "Selected Type = Event", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Type = Event", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── FILL BODY EDITOR ───────────────────────────────────────────────────
        try:
            editor = page.locator('div.angular-editor-textarea[contenteditable="true"]').first
            editor.wait_for(state="visible", timeout=5000)
            editor.click()
            page.keyboard.type(comment_text)
            page.wait_for_timeout(300)
            record_step(results, "Filled body editor", "pass", page)
        except Exception as exc:
            record_step(results, "Filled body editor", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK ADD BUTTON ───────────────────────────────────────────────────
        try:
            add_btn = page.locator('button:has(span.mat-button-wrapper:has-text("add"))').first
            add_btn.wait_for(state="visible", timeout=5000)
            add_btn.click()
            page.wait_for_timeout(2000)
            record_step(results, "Clicked Add button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Add button", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── NAVIGATE BACK TO CUSTOMERS ─────────────────────────────────────────
        try:
            retry_step(click_customers_menu)
            record_step(results, "Navigated back to Customers page", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated back to Customers page", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK FIRST CUSTOMER AGAIN ─────────────────────────────────────────
        try:
            retry_step(click_first_customer)
            record_step(results, f"Re-opened first customer: {customer_name}", "pass", page)
        except Exception as exc:
            record_step(results, f"Re-opened first customer", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── WAIT FOR CUSTOMER PAGE TO LOAD (General tab visible) ───────────────
        try:
            general_tab = page.locator('a.mat-tab-link:has-text("General")').first
            general_tab.wait_for(state="visible", timeout=60000)
            page.wait_for_timeout(1000)
            record_step(results, "Customer page reloaded (General tab visible)", "pass", page)
        except Exception as exc:
            record_step(results, "Customer page reloaded (General tab visible)", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── SCROLL TO COMMENTS / MEETING NOTES SECTION ────────────────────────
        try:
            comments_heading = page.locator('h6:has-text("Comments / Meeting Notes")').first
            try:
                comments_heading.wait_for(state="visible", timeout=20000)
            except PlaywrightTimeoutError:
                page.wait_for_timeout(60000)
                comments_heading.wait_for(state="visible", timeout=20000)
            comments_heading.scroll_into_view_if_needed()
            page.wait_for_timeout(1000)
            record_step(results, "Scrolled to Comments / Meeting Notes section", "pass", page)
        except Exception as exc:
            record_step(results, "Scrolled to Comments / Meeting Notes section", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY COMMENT APPEARS ─────────────────────────────────────────────
        try:
            first_comment = page.locator('div.comments-customer-block').first
            first_comment.wait_for(state="visible", timeout=5000)

            subject_el = first_comment.locator('div.comments-customer-subject').first
            message_el = first_comment.locator('div.comments-customer-message').first

            subject_el.wait_for(state="visible", timeout=5000)
            message_el.wait_for(state="visible", timeout=5000)

            actual_subject = subject_el.inner_text().strip()
            actual_message = message_el.inner_text().strip()

            if actual_subject == comment_text and actual_message == comment_text:
                record_step(
                    results,
                    f"Comment verified - subject and message match '{comment_text}'",
                    "pass", page,
                )
            else:
                record_step(
                    results,
                    f"Comment mismatch - expected '{comment_text}', got subject='{actual_subject}' message='{actual_message}'",
                    "fail", page,
                    f"Expected both subject and message to equal '{comment_text}'",
                )
        except Exception as exc:
            record_step(results, "Verify comment in CRM", "fail", page, str(exc))

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot - CRM comment test complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot", "fail", page, str(exc))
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
                all_passed = all(s.get("status") == "pass" for s in results)
                if all_passed:
                    vp = ARTIFACT_DIR / "videos" / video_filename
                    if vp.exists():
                        os.remove(vp)
                        if "video_file" in test_metadata:
                            del test_metadata["video_file"]
                        write_results(results, test_metadata)

            context.close()
            print(f"Test completed. Results saved to {RESULTS_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run CRM customers comment in project test (SET)")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_crm_customers_comments_test(
        headless=args.headless,
        record_video=args.record_video,
        keep_video=args.keep_video,
    )
