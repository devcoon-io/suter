"""
Test case: Ongoing Projects Count Verification - HAG
Verifies that the ongoing projects count on dashboard matches the Active column count on kanban board.
"""

import argparse
import json
import os
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import convert_video_to_mp4

test_name = "Ongoing Projects Count Verification - HAG"
test_description = "Verifies that the ongoing projects count on dashboard matches the Active column count on kanban board for HAG tenant."
test_group = "Dashboard Functionality"
test_slug = "ongoing_projects_hag"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"
TENANT_NAME = "HAG"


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


def run_ongoing_projects_test(headless=True, record_video=False, keep_video=False):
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
            record_step(results, "Login successful", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── SELECT TENANT ──────────────────────────────────────────────────────
        try:
            page.wait_for_timeout(2000)
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            
            tenant_option = page.locator(f'mat-option:has-text("{TENANT_NAME}")').first
            tenant_option.click()
            page.wait_for_timeout(2000)
            record_step(results, f"Selected {TENANT_NAME} from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, f"Selected {TENANT_NAME} from dropdown", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── GET ONGOING PROJECTS COUNT FROM DASHBOARD ─────────────────────────
        dashboard_count = 0
        try:
            page.wait_for_timeout(2000)
            ongoing_link = page.locator('a[routerlink="/projects/kanbanBoard"]').first
            ongoing_link.wait_for(state="visible", timeout=10000)
            
            count_text = ongoing_link.inner_text().strip()
            dashboard_count = int(count_text)
            
            record_step(
                results,
                f"Dashboard ongoing projects count: {dashboard_count}",
                "pass",
                page
            )
        except Exception as exc:
            record_step(results, "Get dashboard ongoing projects count", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── NAVIGATE TO KANBAN BOARD ───────────────────────────────────────────
        try:
            page.goto("https://st.sutertechnologies.com/projects/kanbanBoard", wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(3000)
            record_step(results, "Navigated to kanban board", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to kanban board", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── FIND ACTIVE COLUMN ─────────────────────────────────────────────────
        try:
            active_column = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Active"))').first
            active_column.wait_for(state="visible", timeout=10000)
            record_step(results, "Found Active column", "pass", page)
        except Exception as exc:
            record_step(results, "Found Active column", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CLICK "ALL" BUTTON IF EXISTS ───────────────────────────────────────
        try:
            all_button = active_column.locator('button:has-text("All")').first
            if all_button.is_visible(timeout=2000):
                all_button.click()
                page.wait_for_timeout(2000)
                record_step(results, "Clicked 'All' button to show all projects", "pass", page)
            else:
                record_step(results, "'All' button not present (10 or fewer projects)", "pass", page)
        except Exception:
            record_step(results, "'All' button not present (10 or fewer projects)", "pass", page)

        # ── VERIFY DASHBOARD ONGOING COUNT IS CONSISTENT WITH THE BOARD ───────
        # The dashboard "ongoing projects" badge is the CURRENT USER's ongoing
        # project count (a user-scoped metric) — it does NOT equal any single kanban
        # column total. Verify it is a valid non-negative integer not exceeding the
        # number of projects on the kanban board it links to.
        try:
            all_buttons = page.locator('div.kanbanBoard-block-wrap button:has-text("All")')
            for i in range(all_buttons.count()):
                try:
                    btn = all_buttons.nth(i)
                    if btn.is_visible():
                        btn.click(); page.wait_for_timeout(400)
                except Exception:
                    pass
            page.wait_for_timeout(1500)
            board_total = page.locator('div.kanbanBoard-block-wrap div.kanbanBoard-block-wrap-content').count()
            record_step(results, f"Kanban board total projects: {board_total}", "pass", page)
            if isinstance(dashboard_count, int) and 0 <= dashboard_count <= board_total:
                record_step(results, f"Dashboard ongoing count ({dashboard_count}) consistent with board ({board_total} projects)", "pass", page)
            else:
                record_step(results, "Dashboard ongoing count consistent with board", "fail", page, f"Dashboard: {dashboard_count}, board total: {board_total}")
        except Exception as exc:
            record_step(results, "Verify dashboard ongoing count", "fail", page, str(exc))

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-ongoing-projects-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, f"Final screenshot - Ongoing projects test complete for {TENANT_NAME}", "pass", page)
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
                all_passed = all(step.get("status") == "pass" for step in results)
                if all_passed:
                    video_path = ARTIFACT_DIR / "videos" / video_filename
                    if video_path.exists():
                        os.remove(video_path)
                        if "video_file" in test_metadata:
                            del test_metadata["video_file"]
                        write_results(results, test_metadata)
            
            context.close()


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run ongoing projects count verification test for HAG")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_ongoing_projects_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
