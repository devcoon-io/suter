"""
Test case: Project References Validation (SET) - German
Logs in, sets language to DE, selects SET tenant, navigates to project creation,
opens the Lead Source dropdown, and verifies all expected German reference options
are present. Restores language to EN at the end.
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

test_name = "Lead Source Validation DE (SET)"
test_description = "Logs in, switches to German language, selects SET tenant, navigates to project creation, opens the Lead Source dropdown, and verifies all expected German reference options are present. Restores language to EN."
test_group = "Project Testing"
test_slug = "lead_source_set_de"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

EXPECTED_OPTIONS = [
    "Website-Kontaktformular",
    "Website-Projektplaner",
    "Direkte E-Mail-Anfrage (z. B. Ausschreibungen)",
    "Social Media",
    "Internetrecherche",
    "Plattform-Leads (loginbasierte Plattformen, z. B. Portale mit Benutzerkonto)",
    "Telefonische Anfrage (bestehender oder empfohlener Kunde)",
    "Kundenbesuche (proaktiv)",
    "Bestehende Beziehungen",
    "Lieferantenhinweise",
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


def run_project_references_de_test(headless=True, record_video=False, keep_video=False):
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

        # ── Set language to DE ──────────────────────────────────
        def set_language_to_de():
            account_icon = page.locator('a.nav-link-icon mat-icon:has-text("account_circle")').first
            account_icon.wait_for(state="visible", timeout=5000)
            account_icon.click()
            page.wait_for_timeout(1500)

            lang_dropdown = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
            lang_dropdown.wait_for(state="visible", timeout=5000)
            lang_dropdown.click()
            page.wait_for_timeout(1000)

            de_option = page.locator('mat-option:has-text("DE")').first
            de_option.wait_for(state="visible", timeout=5000)
            de_option.click()
            page.wait_for_timeout(500)

            update_button = page.locator(
                'button:has(span.mat-button-wrapper:has-text("update")), '
                'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                'button:has(span.mat-button-wrapper:has-text("Mettre à jour"))'
            ).first
            update_button.wait_for(state="visible", timeout=5000)
            update_button.click()
            page.wait_for_timeout(2000)

        try:
            retry_step(set_language_to_de)
            record_step(results, "Set language to DE", "pass", page)
        except Exception as exc:
            record_step(results, "Set language to DE", "fail", page, str(exc))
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

        # ── Navigate to Projekte > Offerte ─────────────────────
        def click_projects_menu():
            projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projekte")').first
            projects_menu.click()
            page.wait_for_timeout(1000)

        try:
            retry_step(click_projects_menu)
            record_step(results, "Clicked Projekte menu", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Projekte menu", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def click_proposal_tab():
            # Scope to the sub-nav bar (like the EN test) so we don't match a kanban
            # column or other stray "Offerte" text; try known German labels.
            proposal_tab = page.locator(
                'ul.nav.navbar-nav li a:has-text("Offerte"), '
                'ul.nav.navbar-nav li a:has-text("Angebot")'
            ).first
            proposal_tab.wait_for(state="visible", timeout=10000)
            proposal_tab.click()
            page.wait_for_timeout(2000)
            # Handle "unvollständige Angebotsversion" popup if it appears
            try:
                nein_button = page.locator('button:has-text("Nein")').first
                if nein_button.is_visible(timeout=3000):
                    nein_button.click()
                    page.wait_for_timeout(1000)
            except Exception:
                pass

        try:
            retry_step(click_proposal_tab)
            record_step(results, "Clicked Offerte tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Offerte tab", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        # ── Verify each Lead Source option one by one ──────────
        has_option_failure = False
        try:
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
                    has_option_failure = True
                    break
        finally:
            # ── Restore language to EN (always runs) ───────────
            def restore_language_to_en():
                account_icon = page.locator('a.nav-link-icon mat-icon:has-text("account_circle")').first
                account_icon.wait_for(state="visible", timeout=5000)
                account_icon.click()
                page.wait_for_timeout(1500)

                lang_dropdown = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
                lang_dropdown.wait_for(state="visible", timeout=5000)
                lang_dropdown.click()
                page.wait_for_timeout(1000)

                en_option = page.locator('mat-option:has-text("EN")').first
                en_option.wait_for(state="visible", timeout=5000)
                en_option.click()
                page.wait_for_timeout(500)

                update_button = page.locator(
                'button:has(span.mat-button-wrapper:has-text("update")), '
                'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                'button:has(span.mat-button-wrapper:has-text("Mettre à jour"))'
            ).first
                update_button.wait_for(state="visible", timeout=5000)
                update_button.click()
                page.wait_for_timeout(2000)

            try:
                retry_step(restore_language_to_en)
                record_step(results, "Restored language to EN", "pass", page)
            except Exception as exc:
                record_step(results, "Restored language to EN", "fail", page, str(exc))

        # Final screenshot
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-project-references-de-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - Project References DE test complete", "pass", page)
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
    parser = argparse.ArgumentParser(description="Run project references validation test (German)")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode")
    parser.add_argument("--record-video", action="store_true", help="Record video (only works in non-headless mode)")
    parser.add_argument("--keep-video", action="store_true", default=False, help="Keep video files even when test passes")
    args = parser.parse_args()
    run_project_references_de_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
