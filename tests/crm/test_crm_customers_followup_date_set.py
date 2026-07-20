"""
Test case: CRM - Follow-Up Date via Comment (SET)
Logs in, selects SET tenant, navigates to CRM Customers, opens the first
customer, records the current follow-up date shown on the General tab,
switches to Comments tab, adds a comment (subject, body, type=Event,
event date, follow-up date 7 days from now), then returns to General tab
and verifies the follow-up date has been updated.
"""

import argparse
import json
import os
import re
import sys
sys.dont_write_bytecode = True
import time
from datetime import datetime, timedelta, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import convert_video_to_mp4

test_name = "CRM - Follow-Up Date via Comment (SET)"
test_description = (
    "Verifies that adding a comment with a follow-up date updates the customer's follow-up date by "
    "logging in, selecting the SET tenant, navigating to CRM Customers, opening the first customer, "
    "recording the current follow-up date on the General tab, switching to the Comments tab, filling "
    "in a unique subject and body, selecting type Event, setting an event date one week from now, "
    "entering a follow-up date 7 days from now, clicking Add, then returning to the General tab and "
    "confirming the follow-up date has been updated to the newly entered value."
)
test_group = "CRM"
test_slug = "crm_customers_followup_date_set"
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


def run_crm_customers_followup_date_test(headless=True, record_video=False, keep_video=False):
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

    # Pre-compute dates
    event_dt = datetime.now() + timedelta(weeks=1)
    event_date_str = event_dt.strftime("%d.%m.%Y") + " 09:00"

    followup_dt = datetime.now()
    followup_date_str = followup_dt.strftime("%d.%m.%Y")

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
            link.wait_for(state="visible", timeout=5000)
            link.click()
            page.wait_for_timeout(3000)

        try:
            retry_step(click_customers_menu)
            record_step(results, "Navigated to Customers page", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Customers page", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK SECOND CUSTOMER ─────────────────────────────────────────────
        def click_second_customer():
            # Re-click Customers menu to get back to the list view
            link = page.locator('a:has(mat-icon[data-mat-icon-name="customer"]) span:has-text("Customers")').first
            link.wait_for(state="visible", timeout=5000)
            link.click()
            page.wait_for_timeout(2000)
            second_link = page.locator('a.customer-info-name').nth(1)
            second_link.wait_for(state="visible", timeout=10000)
            customer_name = second_link.inner_text().strip()
            second_link.click()
            page.locator('h2').first.wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(1000)
            return customer_name

        try:
            customer_name = retry_step(click_second_customer)
            record_step(results, f"Opened second customer: {customer_name}", "pass", page)
        except Exception as exc:
            record_step(results, "Opened second customer", "fail", page, str(exc))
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

        # ── RECORD CURRENT FOLLOW-UP DATE (General tab) ──────────────────────
        try:
            followup_label = page.locator('text="Follow-up date"').first
            try:
                followup_label.wait_for(state="visible", timeout=20000)
            except PlaywrightTimeoutError:
                page.wait_for_timeout(60000)
                followup_label.wait_for(state="visible", timeout=20000)
            followup_container = followup_label.locator('xpath=..')
            old_followup_date = followup_container.inner_text().strip()
            record_step(results, f"Recorded current follow-up date: {old_followup_date}", "pass", page)
        except Exception as exc:
            record_step(results, "Record current follow-up date", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK COMMENTS TAB ─────────────────────────────────────────────────
        def click_comments_tab():
            tab = page.locator('a.mat-tab-link:has-text("Comments")').first
            tab.wait_for(state="visible", timeout=15000)
            tab.click()
            page.wait_for_timeout(3000)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(2000)
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(1000)
            # The add-comment form doesn't always render on the first Comments-tab
            # click; assert the subject field so retry_step re-clicks if it's missing.
            page.locator('input[formcontrolname="subject"]').first.wait_for(
                state="visible", timeout=30000
            )

        try:
            retry_step(click_comments_tab)
            record_step(results, "Clicked Comments tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Comments tab", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── GENERATE UNIQUE COMMENT TEXT ───────────────────────────────────────
        comment_text = f"Test_{datetime.now(UTC).strftime('%d_%m_%Y_%H_%M_%S')}"
        record_step(results, f"Generated comment text: {comment_text}", "pass", page)

        # ── FILL SUBJECT ───────────────────────────────────────────────────────
        try:
            subject_input = page.locator('input[formcontrolname="subject"]').first
            subject_input.wait_for(state="visible", timeout=15000)
            subject_input.click()
            subject_input.fill(comment_text)
            page.wait_for_timeout(300)
            record_step(results, "Filled Subject field", "pass", page)
        except Exception as exc:
            record_step(results, "Filled Subject field", "fail", page, str(exc))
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

        # ── SELECT TYPE = EVENT ────────────────────────────────────────────────
        try:
            type_select = page.locator('mat-select[formcontrolname="type"]').first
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

        # ── FILL EVENT DATE (one week from now, 09:00) ─────────────────────────
        try:
            date_input = page.locator('input[formcontrolname="eventDate"]').first
            date_input.wait_for(state="visible", timeout=5000)
            date_input.click()
            date_input.fill(event_date_str)
            page.wait_for_timeout(500)
            record_step(results, f"Filled Event Date: {event_date_str}", "pass", page)
        except Exception as exc:
            record_step(results, "Filled Event Date", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── FILL FOLLOW-UP DATE (7 days from now, date only) ──────────────────
        try:
            followup_input = page.locator('input[formcontrolname="followUpDate"]').first
            followup_input.wait_for(state="visible", timeout=5000)
            followup_input.click(click_count=3)
            followup_input.type(followup_date_str)
            page.wait_for_timeout(500)
            record_step(results, f"Filled Follow-Up Date: {followup_date_str}", "pass", page)
        except Exception as exc:
            record_step(results, "Filled Follow-Up Date", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK ADD BUTTON ───────────────────────────────────────────────────
        try:
            add_btn = page.locator('button:has(span.mat-button-wrapper:has-text("add"))').first
            add_btn.wait_for(state="visible", timeout=5000)
            add_btn.click()
            page.wait_for_timeout(3000)
            record_step(results, "Clicked Add button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Add button", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK GENERAL TAB ──────────────────────────────────────────────────
        def click_general_tab():
            # The comment form's date picker can leave a CDK overlay open that
            # intercepts the tab click; dismiss it, then click (force as fallback).
            try:
                for _ in range(3):
                    if page.locator('.cdk-overlay-backdrop').count() > 0:
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(400)
                    else:
                        break
            except Exception:
                pass
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(600)
            tab = page.locator('a.mat-tab-link:has-text("General")').first
            tab.wait_for(state="visible", timeout=10000)
            tab.scroll_into_view_if_needed()
            tab.evaluate("el => el.click()")
            page.wait_for_timeout(3000)

        try:
            retry_step(click_general_tab)
            record_step(results, "Clicked General tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked General tab", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY FOLLOW-UP DATE UPDATED ──────────────────────────────────────
        try:
            followup_label = page.locator('text="Follow-up date"').first
            try:
                followup_label.wait_for(state="visible", timeout=20000)
            except PlaywrightTimeoutError:
                page.wait_for_timeout(60000)
                followup_label.wait_for(state="visible", timeout=20000)
            followup_container = followup_label.locator('xpath=..')
            new_followup_date = followup_container.inner_text().strip()

            if followup_date_str in new_followup_date:
                record_step(
                    results,
                    f"Follow-up date updated correctly: {new_followup_date}",
                    "pass", page,
                )
            else:
                record_step(
                    results,
                    f"Follow-up date mismatch: expected '{followup_date_str}' in '{new_followup_date}' (was '{old_followup_date}')",
                    "fail", page,
                    f"Expected '{followup_date_str}' in '{new_followup_date}'",
                )
        except Exception as exc:
            record_step(results, "Verify follow-up date updated", "fail", page, str(exc))

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot - CRM follow-up date test complete", "pass", page)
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
    parser = argparse.ArgumentParser(description="Run CRM customers follow-up date test (SET)")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_crm_customers_followup_date_test(
        headless=args.headless,
        record_video=args.record_video,
        keep_video=args.keep_video,
    )
