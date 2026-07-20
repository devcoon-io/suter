"""
Test case: CRM - Export (Paperclip) Button Visibility per Role (SET)
Logs in with the primary account and verifies the paperclip/export button
is visible on the CRM Customers page, then logs in with a restricted
account and verifies the button is NOT visible.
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

# Restricted account that should NOT see the button
RESTRICTED_EMAIL = "testaccounting@email.com"
RESTRICTED_PASSWORD = "romanklymch@protonmail.com!Q1"

test_name = "CRM - Export (Paperclip) Button Visibility per Role (SET)"
test_description = (
    "Verifies role-based visibility of the paperclip/export button on the CRM Customers page by first "
    "logging in with the primary account, selecting the SET tenant, navigating to CRM Customers, and "
    "confirming the paperclip export button is visible, then logging in with a restricted account and "
    "confirming the same button is hidden or absent from the DOM for that role."
)
test_group = "CRM"
test_slug = "crm_customers_export_button_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

PAPERCLIP_SELECTOR = 'button.mat-mini-fab:has(mat-icon[svgicon="paperclip"])'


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


def login_select_tenant_and_go_to_customers(page, email, password, results, test_metadata, label):
    """Login, select SET tenant, navigate to Customers. Returns True on success."""

    # ── LOGIN ──────────────────────────────────────────────────────────────
    try:
        page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
        record_step(results, f"[{label}] Login page loaded", "pass", page)
    except PlaywrightTimeoutError as exc:
        record_step(results, f"[{label}] Login page loaded", "fail", page, str(exc))
        test_metadata["duration"] = "00 hr 00 min 00 sec"
        write_results(results, test_metadata)
        raise

    try:
        page.locator('input[formcontrolname="username"]').first.fill(email)
        page.locator('input[formcontrolname="password"]').first.fill(password)
        record_step(results, f"[{label}] Filled credentials", "pass", page)
    except Exception as exc:
        record_step(results, f"[{label}] Filled credentials", "fail", page, str(exc))
        test_metadata["duration"] = "00 hr 00 min 00 sec"
        write_results(results, test_metadata)
        raise

    try:
        page.locator('button[type="submit"]:has-text("login")').first.click()
        page.wait_for_timeout(1000)
        record_step(results, f"[{label}] Submitted login form", "pass", page)
    except Exception as exc:
        record_step(results, f"[{label}] Submitted login form", "fail", page, str(exc))
        test_metadata["duration"] = "00 hr 00 min 00 sec"
        write_results(results, test_metadata)
        raise

    try:
        page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
        record_step(results, f"[{label}] Login successful", "pass", page)
    except Exception as exc:
        record_step(results, f"[{label}] Login successful", "fail", page, f"URL: {page.url}, error: {exc}")
        test_metadata["duration"] = "00 hr 00 min 00 sec"
        write_results(results, test_metadata)
        raise

    # ── SELECT SET TENANT (skip if dropdown not present) ─────────────────
    dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
    page.wait_for_timeout(2000)
    if page.locator(f"xpath={dropdown_xpath}").count() > 0:
        def select_set_dropdown():
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            set_option = page.locator('mat-option:has-text("SET")').first
            set_option.wait_for(state="visible", timeout=10000)
            set_option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_set_dropdown)
            record_step(results, f"[{label}] Selected SET from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, f"[{label}] Selected SET from dropdown", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise
    else:
        record_step(results, f"[{label}] Tenant dropdown not present (single-tenant account)", "pass", page)

    # ── NAVIGATE TO CUSTOMERS ──────────────────────────────────────────────
    def click_customers_menu():
        link = page.locator('a:has(mat-icon[data-mat-icon-name="customer"]) span:has-text("Customers")').first
        link.wait_for(state="visible", timeout=5000)
        link.click()
        page.wait_for_timeout(3000)

    try:
        retry_step(click_customers_menu)
        record_step(results, f"[{label}] Navigated to Customers page", "pass", page)
    except Exception as exc:
        record_step(results, f"[{label}] Navigated to Customers page", "fail", page, str(exc))
        test_metadata["duration"] = "00 hr 00 min 00 sec"
        write_results(results, test_metadata)
        raise


def run_crm_customers_export_button_test(headless=True, record_video=False, keep_video=False):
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

        # ================================================================
        # PART 1 — Primary account: button SHOULD be visible
        # ================================================================
        context_options = {"viewport": {"width": 1920, "height": 1080}}
        if record_video and not headless:
            video_dir = ARTIFACT_DIR / "videos"
            video_dir.mkdir(parents=True, exist_ok=True)
            context_options["record_video_dir"] = str(video_dir)
            context_options["record_video_size"] = {"width": 1280, "height": 720}
        context1 = browser.new_context(**context_options)
        page1 = context1.new_page()

        zoom_level = os.environ.get('PLAYWRIGHT_ZOOM')
        if zoom_level:
            def apply_zoom_1():
                try:
                    page1.evaluate(f"document.body.style.zoom = '{zoom_level}'")
                except Exception:
                    pass
            page1.on("load", lambda: apply_zoom_1())

        login_select_tenant_and_go_to_customers(
            page1, EMAIL, PASSWORD, results, test_metadata, "Primary"
        )

        # Check paperclip button is VISIBLE
        try:
            btn = page1.locator(PAPERCLIP_SELECTOR).first
            btn.wait_for(state="visible", timeout=10000)
            record_step(results, "[Primary] Paperclip button is visible", "pass", page1)
        except Exception as exc:
            record_step(results, "[Primary] Paperclip button is visible", "fail", page1, str(exc))

        # Close first session
        if record_video and not headless:
            page1.close()
            video_path = page1.video.path()
            video_filename = Path(video_path).name
        context1.close()

        # ================================================================
        # PART 2 — Restricted account: button should NOT be visible
        # ================================================================
        context_options_2 = {"viewport": {"width": 1920, "height": 1080}}
        if record_video and not headless:
            video_dir = ARTIFACT_DIR / "videos"
            video_dir.mkdir(parents=True, exist_ok=True)
            context_options_2["record_video_dir"] = str(video_dir)
            context_options_2["record_video_size"] = {"width": 1280, "height": 720}
        context2 = browser.new_context(**context_options_2)
        page2 = context2.new_page()

        if zoom_level:
            def apply_zoom_2():
                try:
                    page2.evaluate(f"document.body.style.zoom = '{zoom_level}'")
                except Exception:
                    pass
            page2.on("load", lambda: apply_zoom_2())

        login_select_tenant_and_go_to_customers(
            page2, RESTRICTED_EMAIL, RESTRICTED_PASSWORD, results, test_metadata, "Restricted"
        )

        # Check paperclip button is NOT visible
        try:
            count = page2.locator(PAPERCLIP_SELECTOR).count()
            if count == 0:
                record_step(results, "[Restricted] Paperclip button is hidden", "pass", page2)
            else:
                # Element exists in DOM — check it's not actually visible
                is_visible = page2.locator(PAPERCLIP_SELECTOR).first.is_visible()
                if not is_visible:
                    record_step(results, "[Restricted] Paperclip button is hidden", "pass", page2)
                else:
                    record_step(
                        results,
                        "[Restricted] Paperclip button is hidden",
                        "fail", page2,
                        "Paperclip button is visible but should be hidden for restricted account",
                    )
        except Exception as exc:
            record_step(results, "[Restricted] Paperclip button is hidden", "fail", page2, str(exc))

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────
        try:
            page2.screenshot(path=str(SCREENSHOT_DIR / "final.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot", "pass", page2)
        except Exception as exc:
            record_step(results, "Final screenshot", "fail", page2, str(exc))
        finally:
            if record_video and not headless:
                page2.close()
                video_path2 = page2.video.path()
                video_filename = Path(video_path2).name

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

            context2.close()
            print(f"Test completed. Results saved to {RESULTS_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run CRM customers export button visibility test (SET)")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_crm_customers_export_button_test(
        headless=args.headless,
        record_video=args.record_video,
        keep_video=args.keep_video,
    )
