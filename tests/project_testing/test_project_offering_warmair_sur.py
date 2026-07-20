"""
Test case: Project Offering - Warm Air / Building (SET)
Creates a new offer with Warm Air application and Building template,
then verifies the project appears in the Offered column on the Kanban
board and that the Building usage is present in the project detail.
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

# ── Configuration ──────────────────────────────────────────────────────────────
TENANT = "SUR"
APPLICATION = "Warm Air"

test_name = f"Project Offering - {APPLICATION} ({TENANT})"
test_description = (
    f"Verifies end-to-end project offering for {APPLICATION} on the {TENANT} tenant by logging in, "
    f"selecting {TENANT}, navigating to Projects > Proposal, choosing {APPLICATION} as the application, "
    f"selecting the first available template and lead source, filling in the project form with postcode, "
    f"town, street, and a timestamped project name, stepping through the wizard pages, selecting a "
    f"customer, clicking Create, waiting for the Offer Number to appear, then navigating back to the "
    f"Kanban board, expanding the Offered column, locating the newly created project by name, opening "
    f"it, and confirming the selected template appears in the Usage section of the project detail."
)
test_group = "Project Testing"
test_slug = f"project_offering_warmair_{TENANT.lower()}"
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


def fail_and_exit(results, test_metadata, test_start_time, exc):
    test_end_time = datetime.now(UTC)
    duration_seconds = (test_end_time - test_start_time).total_seconds()
    hours = int(duration_seconds // 3600)
    minutes = int((duration_seconds % 3600) // 60)
    seconds = int(duration_seconds % 60)
    test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
    write_results(results, test_metadata)
    raise exc


def run_project_offering_test(headless=True, record_video=False, keep_video=False):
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
    project_name = None
    selected_template = None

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
            fail_and_exit(results, test_metadata, test_start_time, exc)

        try:
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            record_step(results, "Filled credentials", "pass", page)
        except Exception as exc:
            record_step(results, "Filled credentials", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        try:
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_timeout(1000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:
            record_step(results, "Submitted login form", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful", "fail", page, f"URL: {page.url}, error: {exc}")
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── SELECT TENANT ──────────────────────────────────────────────────────
        def select_tenant():
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            option = page.locator(f'mat-option:has-text("{TENANT}")').first
            option.wait_for(state="visible", timeout=10000)
            option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_tenant)
            record_step(results, f"Selected {TENANT} from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, f"Selected {TENANT} from dropdown", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── PROJECTS → PROPOSAL ────────────────────────────────────────────────
        def click_projects_menu():
            menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first
            menu.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(click_projects_menu)
            record_step(results, "Clicked Projects menu", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Projects menu", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        def click_proposal_tab():
            tab = page.locator('ul.nav.navbar-nav li a:has-text("Proposal")').first
            tab.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_proposal_tab)
            record_step(results, "Clicked Proposal tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Proposal tab", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── SELECT APPLICATION ─────────────────────────────────────────────────
        def select_application():
            app_dropdown = page.locator('mat-select[formcontrolname="costUnitAbacus"]').first
            app_dropdown.click()
            page.wait_for_timeout(1500)
            option = page.locator(f'mat-option:has-text("{APPLICATION}")').first
            option.wait_for(state="visible", timeout=5000)
            option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_application)
            record_step(results, f"Selected {APPLICATION} from application dropdown", "pass", page)
        except Exception as exc:
            record_step(results, f"Selected {APPLICATION} from application dropdown", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── SELECT TEMPLATE (mainTemplate) — pick top option ──────────────────
        def select_template():
            nonlocal selected_template
            # Heating applications collapse the proposal sidenav holding the template
            # dropdown; expand it (and dismiss any overlay) before interacting.
            try:
                if page.locator('.cdk-overlay-backdrop').count() > 0:
                    page.keyboard.press("Escape"); page.wait_for_timeout(500)
            except Exception:
                pass
            try:
                toggle = page.locator('button:has(mat-icon:text-is("keyboard_arrow_right"))').first
                if toggle.is_visible(timeout=1500):
                    toggle.click(); page.wait_for_timeout(1000)
            except Exception:
                pass
            tmpl_dropdown = page.locator('mat-select[formcontrolname="mainTemplate"]').first
            tmpl_dropdown.wait_for(state="visible", timeout=10000)
            tmpl_dropdown.click()
            page.wait_for_timeout(1500)
            option = page.locator('mat-option').first
            option.wait_for(state="visible", timeout=5000)
            selected_template = option.inner_text().strip()
            option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_template)
            record_step(results, f"Selected template: {selected_template}", "pass", page)
        except Exception as exc:
            record_step(results, "Select template from dropdown", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── SELECT LEAD SOURCE ─────────────────────────────────────────────────
        def select_lead_source():
            dropdown = page.locator('mat-select[formcontrolname="leadSource"]').first
            dropdown.click()
            page.wait_for_timeout(1500)
            option = page.locator('mat-option').first
            option.wait_for(state="visible", timeout=5000)
            option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_lead_source)
            record_step(results, "Selected Lead source", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Lead source", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── FILL PROJECT FORM ──────────────────────────────────────────────────
        def fill_project_form():
            page.locator('input[formcontrolname="postcode"]').first.fill("5242")
            page.wait_for_timeout(500)
            page.locator('input[formcontrolname="town"]').first.fill("Lupfig")
            page.wait_for_timeout(500)

            nonlocal project_name
            timestamp = datetime.now(UTC).strftime("%d_%m_%Y_%H_%M_%S")
            project_name = f"Test_{timestamp}"
            page.locator('input[formcontrolname="subName"]').first.fill(project_name)
            page.wait_for_timeout(500)

            page.locator('input[formcontrolname="street"]').first.fill("Industriestrasse")
            page.wait_for_timeout(500)
            page.locator('input[formcontrolname="nr"]').first.fill("33")
            page.wait_for_timeout(1000)

            try:
                ok_btn = page.locator('button:has-text("ok")').first
                if ok_btn.is_visible(timeout=2000):
                    ok_btn.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)

        try:
            retry_step(fill_project_form)
            record_step(results, f"Filled project form (name: {project_name})", "pass", page)
        except Exception as exc:
            record_step(results, "Filled project form", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── NEXT (step 1) ─────────────────────────────────────────────────────
        def dismiss_overlay():
            """Dismiss any Ok/Error snackbar overlay that may block clicks."""
            for _ in range(3):
                try:
                    ok_btn = page.locator('button:has-text("Ok")').first
                    if ok_btn.is_visible(timeout=2000):
                        ok_btn.click()
                        page.wait_for_timeout(500)
                except Exception:
                    break

        def click_next_1():
            dismiss_overlay()
            btn = page.locator('button[mat-flat-button]:has-text("next")').first
            btn.wait_for(state="visible", timeout=10000)
            btn.click()
            page.wait_for_timeout(2000)
            dismiss_overlay()

        try:
            retry_step(click_next_1)
            record_step(results, "Clicked Next button (step 1)", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Next button (step 1)", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── NEXT (step 2) ─────────────────────────────────────────────────────
        def click_next_2():
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1500)
            btn = page.locator('button[mat-flat-button][color="primary"]:has-text("next")').last
            btn.wait_for(state="visible", timeout=10000)
            btn.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_next_2)
            record_step(results, "Scrolled and clicked Next button (step 2)", "pass", page)
        except Exception as exc:
            record_step(results, "Scrolled and clicked Next button (step 2)", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── SELECT CUSTOMER ────────────────────────────────────────────────────
        def select_customer():
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(1000)
            inp = page.locator('input[aria-label="Project customer"]:visible').first
            inp.scroll_into_view_if_needed()
            page.wait_for_timeout(1000)
            inp.click()
            page.wait_for_timeout(2000)
            option = page.locator('mat-option').first
            option.wait_for(state="visible", timeout=5000)
            option.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(select_customer)
            record_step(results, "Selected customer from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected customer from dropdown", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── CREATE ─────────────────────────────────────────────────────────────
        def click_create():
            btn = page.locator('button[mat-flat-button]:has-text("create")').first
            btn.wait_for(state="visible", timeout=10000)
            btn.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(click_create)
            record_step(results, "Clicked Create button", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Create button", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── WAIT FOR OFFER NUMBER ──────────────────────────────────────────────
        def wait_for_offer():
            offer_nr = page.locator('h3:has-text("Offer Nr.:")').first
            offer_nr.wait_for(state="visible", timeout=30000)
            page.wait_for_timeout(2000)

        try:
            retry_step(wait_for_offer)
            record_step(results, "Offer number appeared", "pass", page)
        except Exception as exc:
            record_step(results, "Offer number appeared", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── NAVIGATE TO KANBAN BOARD ───────────────────────────────────────────
        try:
            retry_step(click_projects_menu)
            page.wait_for_timeout(3000)
            record_step(results, "Navigated back to Projects (Kanban)", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated back to Projects (Kanban)", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── CLICK ALL IN OFFERED COLUMN ────────────────────────────────────────
        def click_offered_all():
            offered_col = page.locator('div.kanbanBoard-block-wrap-title:has(span:has-text("Offered"))').first
            offered_col.wait_for(state="visible", timeout=10000)
            # The All button is a sibling within the same kanban block
            offered_block = offered_col.locator('..')
            all_btn = offered_block.locator('button:has(span:has-text("All"))').first
            all_btn.wait_for(state="visible", timeout=5000)
            all_btn.click()
            page.wait_for_timeout(3000)

        try:
            retry_step(click_offered_all)
            record_step(results, "Clicked All button in Offered column", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked All button in Offered column", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── FIND AND CLICK OUR PROJECT ─────────────────────────────────────────
        def find_and_click_project():
            project_link = page.locator(f'div.kanbanBoard-block-wrap-content a b:has-text("{project_name}")').last
            project_link.wait_for(state="visible", timeout=10000)
            project_link.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            project_link.click()
            page.wait_for_timeout(5000)

        try:
            retry_step(find_and_click_project)
            record_step(results, f"Found and clicked project: {project_name}", "pass", page)
        except Exception as exc:
            record_step(results, f"Find project: {project_name}", "fail", page, str(exc))
            fail_and_exit(results, test_metadata, test_start_time, exc)

        # ── VERIFY TEMPLATE IN USAGE ───────────────────────────────────────────
        try:
            page.locator(f'text="Usage:"').first.wait_for(state="visible", timeout=10000)
            usage_text = page.locator(f'text="{selected_template}"').first
            usage_text.wait_for(state="visible", timeout=10000)
            record_step(results, f"Verified {selected_template} is present in usage", "pass", page)
        except Exception as exc:
            record_step(results, f"Verify {selected_template} in usage", "fail", page, str(exc))

        # ── FINAL ─────────────────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot", "pass", page)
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
    parser = argparse.ArgumentParser(description=f"Run project offering test - {APPLICATION} ({TENANT})")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_project_offering_test(
        headless=args.headless,
        record_video=args.record_video,
        keep_video=args.keep_video,
    )
