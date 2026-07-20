"""
Test case: CRM Customers - Filter Functionality FR (SET)
Verifies that each filter dropdown on the Clients page actually changes
the displayed customer count when an option is applied, then restores to default.
Default state: Statut=Actif, Région de vente=Tous, Blacklist=Non, Projet disponible=Tous,
               Gestionnaire de compte=Tous, Taper=Tous, Rabais=Tous, Client=Tous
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

test_name = "CRM Customers - Filter Functionality FR (SET)"
test_description = "Logs in, switches to French language, navigates to CRM > Clients on SET tenant, applies each filter dropdown one by one, and validates that the customer count changes after each filter is applied, then restores the default state"
test_group = "CRM"
test_slug = "crm_customers_filters_functionality_set_fr"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

FILTERS = [
    {
        "label": "Statut", "mat_label": "Statut",
        "defaults": ["Actif"],
        "test_options": ["Inactif"],
    },
    {
        "label": "Région de vente", "mat_label": "Région de vente",
        "defaults": ["Tous"],
        "test_options": ["11", "12", "13", "16", "20"],
    },
    {
        "label": "Blacklist", "mat_label": "Blacklist",
        "defaults": ["Non"],
        "test_options": ["Oui"],
    },
    {
        "label": "Projet disponible", "mat_label": "Projet disponible",
        "defaults": ["Tous"],
        "test_options": ["Potentiel", "Offert", "Actif", "A facturer"],
    },
    {
        "label": "Gestionnaire de compte", "mat_label": "Gestionnaire de compte",
        "defaults": [],
        "test_options": ["Aucun compte clé"],
    },
    {
        "label": "Taper", "mat_label": "Taper",
        "defaults": ["Tous"],
        "test_options": [
            "Aucune valeur",
            "Entreprises de construction",
            "Architecte / Urbaniste",
            "Coopérative de logement",
            "Services du bâtiment",
            "Fourniture d'énergie",
            "Gestion immobilière",
            "Secteur public / Fondation",
            "Gestion des déchets",
            "Agriculture",
            "Industrie (autre)",
            "Organisateur / Événement",
            "Propriétaire",
        ],
    },
    {
        "label": "Rabais", "mat_label": "Rabais",
        "defaults": ["Tous"],
        "test_options": ["Remise disponible", "Remise non disponible"],
    },
    {
        "label": "Client", "mat_label": "Client",
        "defaults": ["Tous"],
        "test_options": ["Le client est une personne privée", "Société"],
    },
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


def get_customer_count(page):
    try:
        el = page.locator("div.current-pages").first
        el.wait_for(state="visible", timeout=5000)
        text = el.inner_text().strip()
        numbers = re.findall(r"\d+", text)
        return int(numbers[-1]) if numbers else None
    except Exception:
        return None


def run_crm_customers_filters_functionality_fr_test(headless=True, record_video=False, keep_video=False):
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

        # ── SET LANGUAGE TO FR ─────────────────────────────────────────────────
        def set_language_to_fr():
            page.locator('a.nav-link-icon mat-icon:has-text("account_circle")').first.click()
            page.wait_for_timeout(1500)
            lang_dropdown = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
            lang_dropdown.wait_for(state="visible", timeout=5000)
            lang_dropdown.click()
            page.wait_for_timeout(1000)
            page.locator('mat-option:has-text("FR")').first.click()
            page.wait_for_timeout(500)
            update_button = page.locator(
                'button:has(span.mat-button-wrapper:has-text("update")), '
                'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                'button:has(span.mat-button-wrapper:has-text("Mettre à jour"))'
            ).first
            update_button.wait_for(state="visible", timeout=5000)
            # The Update button only enables when the language actually changes.
            # If the account is already in the target language it stays disabled —
            # that's fine, the language is already correct, so skip the click.
            if update_button.is_enabled():
                update_button.click()
                page.wait_for_timeout(2000)
            else:
                page.keyboard.press("Escape")
                page.wait_for_timeout(500)

        try:
            retry_step(set_language_to_fr)
            record_step(results, "Set language to FR", "pass", page)
        except Exception as exc:
            record_step(results, "Set language to FR", "fail", page, str(exc))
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

        # ── NAVIGATE TO CLIENTS ────────────────────────────────────────────────
        def click_clients_menu():
            link = page.locator('a:has(mat-icon[data-mat-icon-name="customer"]) span:has-text("Clients")').first
            link.wait_for(state="visible", timeout=5000)
            link.click()
            page.wait_for_timeout(3000)

        try:
            retry_step(click_clients_menu)
            record_step(results, "Navigated to Clients page", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Clients page", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── FILTER HELPERS ─────────────────────────────────────────────────────
        def ensure_deselected(opt):
            opt.wait_for(state="visible", timeout=5000)
            if opt.get_attribute("aria-selected") == "true":
                opt.click()
                page.wait_for_timeout(200)

        def ensure_selected(opt):
            opt.wait_for(state="visible", timeout=5000)
            if opt.get_attribute("aria-selected") != "true":
                opt.click()
                page.wait_for_timeout(200)

        def click_apply_filters():
            btn = page.locator('button[aria-label="Close"]').first
            btn.wait_for(state="visible", timeout=5000)
            btn.click()
            page.wait_for_timeout(2500)

        # ── RECORD INITIAL COUNT ───────────────────────────────────────────────
        initial_count = get_customer_count(page)
        record_step(results, f"Initial customer count: {initial_count}", "pass", page)

        # ── TEST EACH FILTER ───────────────────────────────────────────────────
        for f in FILTERS:
            label = f["label"]
            mat_label = f["mat_label"]
            defaults = f["defaults"]
            test_options = f["test_options"]

            for test_option in test_options:
                try:
                    select = page.locator(
                        f'mat-form-field:has(mat-label:has-text("{mat_label}")) mat-select'
                    ).first

                    # Open dropdown, deselect defaults, select test option, apply
                    select.wait_for(state="visible", timeout=5000)
                    select.click()
                    page.wait_for_timeout(700)
                    for default in defaults:
                        ensure_deselected(page.locator(f'mat-option:has-text("{default}")').first)
                    ensure_selected(page.locator(f'mat-option:has-text("{test_option}")').first)
                    click_apply_filters()

                    count_after = get_customer_count(page)

                    if count_after is not None and initial_count is not None and count_after != initial_count:
                        record_step(results, f"{label} - '{test_option}' changes count ({initial_count} → {count_after})", "pass", page)
                    else:
                        record_step(results, f"{label} - '{test_option}' count unchanged ({initial_count})", "fail", page,
                                    "Applying filter did not change customer count")

                    # Restore: deselect test option, reselect defaults, apply
                    select.click()
                    page.wait_for_timeout(700)
                    ensure_deselected(page.locator(f'mat-option:has-text("{test_option}")').first)
                    for default in defaults:
                        ensure_selected(page.locator(f'mat-option:has-text("{default}")').first)
                    click_apply_filters()
                    record_step(results, f"{label} - '{test_option}' restored to default", "pass", page)

                except Exception as exc:
                    try:
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(500)
                    except Exception:
                        pass
                    record_step(results, f"{label} - '{test_option}' error", "fail", page, str(exc))

        # ── RESTORE LANGUAGE TO EN ─────────────────────────────────────────────
        def restore_language_to_en():
            page.locator('a.nav-link-icon mat-icon:has-text("account_circle")').first.click()
            page.wait_for_timeout(1500)
            lang_dropdown = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
            lang_dropdown.wait_for(state="visible", timeout=5000)
            lang_dropdown.click()
            page.wait_for_timeout(1000)
            page.locator('mat-option:has-text("EN")').first.click()
            page.wait_for_timeout(500)
            # After selecting EN the UI re-renders immediately, button reverts to "update"
            update_button = page.locator(
                'button:has(span.mat-button-wrapper:has-text("update")), '
                'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                'button:has(span.mat-button-wrapper:has-text("Mettre à jour"))'
            ).first
            update_button.wait_for(state="visible", timeout=5000)
            # The Update button only enables when the language actually changes.
            # If the account is already in the target language it stays disabled —
            # that's fine, the language is already correct, so skip the click.
            if update_button.is_enabled():
                update_button.click()
                page.wait_for_timeout(2000)
            else:
                page.keyboard.press("Escape")
                page.wait_for_timeout(500)

        try:
            retry_step(restore_language_to_en)
            record_step(results, "Restored language to EN", "pass", page)
        except Exception as exc:
            record_step(results, "Restored language to EN", "fail", page, str(exc))

        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot - FR filter functionality test complete", "pass", page)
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
    parser = argparse.ArgumentParser(description="Run CRM customers filter functionality test (French)")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_crm_customers_filters_functionality_fr_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
