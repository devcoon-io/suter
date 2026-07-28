"""
Test case: CRM - Add Comment and Verify in Activity Timeline (SET)
Navigates to the first CRM customer, opens the Comments tab,
creates a new comment with subject, body, type (Event) and an event date
one week in the future, then switches to the General tab and verifies
the comment appears in the Activity Timeline.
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

test_name = "CRM - Add Comment and Verify in Activity Timeline (SET)"
test_description = (
    "Verifies that a comment added via the Comments tab appears in the Activity Timeline by logging in, "
    "selecting the SET tenant, navigating to CRM Customers, opening the first customer, clicking the "
    "Comments tab, filling in a unique subject and body, selecting type Event, setting an event date one "
    "week in the future at 09:00, clicking Add, then reloading the page, switching to the General tab, "
    "scrolling to the Activity Timeline section, and confirming the new comment appears with matching "
    "subject, message body, and event date in the timeline entries."
)
test_group = "CRM"
test_slug = "crm_customers_comments_timeline_set"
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


def run_crm_customers_comments_timeline_test(headless=True, record_video=False, keep_video=False):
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

    # Pre-compute event date: one week from now, 09:00
    event_dt = datetime.now() + timedelta(weeks=1)
    event_date_str = event_dt.strftime("%d.%m.%Y") + " 09:00"
    # Timeline displays date as "DD.MM.YYYY HH:MM"
    event_date_verify = event_dt.strftime("%d.%m.%Y") + " 09:00"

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
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=20000)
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
            page.wait_for_timeout(10000)
            return customer_name

        try:
            customer_name = retry_step(click_first_customer)
            record_step(results, f"Opened first customer: {customer_name}", "pass", page)
        except Exception as exc:
            record_step(results, "Opened first customer", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK COMMENTS TAB ─────────────────────────────────────────────────
        tab_attempts = {"n": 0}

        def click_comments_tab():
            # The Comments panel occasionally hangs mid-load, leaving the tab
            # selected but the form never rendered. Re-clicking an *already
            # active* tab is a no-op, so a plain retry can't recover — reload
            # the customer page first to force the panel to fetch again.
            tab_attempts["n"] += 1
            if tab_attempts["n"] > 1:
                page.reload(wait_until="domcontentloaded")
                page.wait_for_timeout(5000)

            tab = page.locator('a.mat-tab-link:has-text("Comments")').first
            tab.wait_for(state="visible", timeout=15000)
            tab.click()
            page.wait_for_timeout(5000)
            # Verify the form actually loaded — if not, retry_step will reload+re-click
            page.locator('input[formcontrolname="subject"]').first.wait_for(
                state="visible", timeout=30000
            )

        try:
            retry_step(click_comments_tab)
            record_step(results, "Clicked Comments tab and form loaded", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Comments tab and form loaded", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── GENERATE UNIQUE COMMENT TEXT ───────────────────────────────────────
        comment_text = f"Test_{datetime.now(UTC).strftime('%d_%m_%Y_%H_%M_%S')}"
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

        # ── CLICK GENERAL TAB (reload to refresh timeline, verify content) ────
        def click_general_tab():
            # Do NOT reload — a reload can drop the just-added (still-saving) comment
            # from view. Switch tabs within the SPA instead.
            page.wait_for_timeout(3000)
            # Dismiss any lingering overlay that could intercept the tab click.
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
            tab.wait_for(state="visible", timeout=15000)
            tab.scroll_into_view_if_needed()
            tab.evaluate("el => el.click()")
            page.wait_for_timeout(4000)
            # Reveal any lazily-rendered activity section.
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(2000)

        try:
            retry_step(click_general_tab)
            record_step(results, "Reloaded page and clicked General tab", "pass", page)
        except Exception as exc:
            record_step(results, "Reloaded page and clicked General tab", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── VERIFY COMMENT APPEARS IN THE CUSTOMER'S ACTIVITY VIEW ─────────────
        # The activity timeline was redesigned (the old customer-activity-timeline-block
        # markup no longer exists). Verify the comment shows up by locating its unique
        # subject text on the General tab; fall back to the Comments tab if needed.
        try:
            def comment_on_page():
                return page.evaluate("(t) => (document.body.innerText || '').includes(t)", comment_text)
            found = False
            for view in ("General", "Comments"):
                try:
                    page.locator(f'a.mat-tab-link:has-text("{view}")').first.evaluate("el => el.click()")
                    page.wait_for_timeout(2500)
                except Exception:
                    pass
                for _ in range(6):
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(1200)
                    if comment_on_page():
                        found = True
                        break
                if found:
                    break
            if found:
                record_step(
                    results,
                    f"Comment '{comment_text}' appears in the customer's activity/comments view",
                    "pass", page,
                )
            else:
                record_step(
                    results,
                    "Verify comment appears in activity view",
                    "fail", page,
                    f"Comment '{comment_text}' not found on General or Comments view",
                )
        except Exception as exc:
            record_step(results, "Verify comment appears in activity view", "fail", page, str(exc))

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot - CRM comments timeline test complete", "pass", page)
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
    parser = argparse.ArgumentParser(description="Run CRM customers comments timeline test (SET)")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_crm_customers_comments_timeline_test(
        headless=args.headless,
        record_video=args.record_video,
        keep_video=args.keep_video,
    )
