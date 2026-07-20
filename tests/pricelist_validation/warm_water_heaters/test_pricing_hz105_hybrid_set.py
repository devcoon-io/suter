"""
Test case: Pricing Test for HZ 105 / Hybrid (GEN3) (Warm Water Heaters)
Creates a project in SET with Sales application and Test template,
then adds HZ 105 / Hybrid items to verify pricing at different rental period boundaries.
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

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import get_timestamp, convert_video_to_mp4

test_name = "Pricing Test - HZ 105 / Hybrid (GEN3) Warm Water (SET)"
test_description = "Validates HZ 105 Hybrid (GEN3) warm water heater rental pricing on SET tenant by creating a Sales project with Test template, adding the HZ 105 Hybrid equipment, then iterating through rental period boundary days and comparing the displayed CHF/day rate against expected values from the pricing data file to ensure each pricing tier transition is correct."
test_group = "Pricelist Validation"
test_slug = "pricing_hz105_hybrid_ww_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

PRICING_DATA_PATH = Path(__file__).parent.parent / "validation" / "pricing_data.json"
DEVICE_KEY = "HZ105_HYBRID_WW"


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


def load_pricing_data():
    with open(PRICING_DATA_PATH) as f:
        all_data = json.load(f)
    return all_data["devices"][DEVICE_KEY]


def run_pricing_test(headless=True, record_video=False, keep_video=False):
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
    pricing_data = load_pricing_data()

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

        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
            record_step(results, "Login page loaded", "pass", page)
        except PlaywrightTimeoutError as exc:
            record_step(results, "Login page loaded", "fail", page, f"Timeout: {exc}")
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        try:
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            record_step(results, "Filled credentials", "pass", page)
        except Exception as exc:
            record_step(results, "Filled credentials", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        try:
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_timeout(1000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:
            record_step(results, "Submitted login form", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:
            record_step(results, "Login successful", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def select_set_dropdown():
            dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
            page.locator(f"xpath={dropdown_xpath}").click()
            page.wait_for_timeout(1000)
            page.locator('mat-option:has-text("SET")').first.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_set_dropdown)
            record_step(results, "Selected SET from dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected SET from dropdown", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def click_projects_menu():
            page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(click_projects_menu)
            record_step(results, "Clicked Projects menu", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Projects menu", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def click_proposal_tab():
            page.locator('ul.nav.navbar-nav li a:has-text("Proposal")').first.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_proposal_tab)
            record_step(results, "Clicked Proposal tab", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Proposal tab", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def select_application():
            page.locator('mat-select[formcontrolname="costUnitAbacus"]').first.click()
            page.wait_for_timeout(1500)
            page.locator('mat-option:has-text("Sales")').first.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_application)
            record_step(results, "Selected Sales from application dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Sales from application dropdown", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def select_lead_source():
            page.locator('mat-select[formcontrolname="leadSource"]').first.click()
            page.wait_for_timeout(1500)
            page.locator('mat-option').first.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_lead_source)
            record_step(results, "Selected Lead source", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Lead source", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def select_test_template():
            page.locator('mat-select[formcontrolname="mainTemplate"]').first.click()
            page.wait_for_timeout(1500)
            page.locator('mat-option:has-text("Dehumidifier")').first.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_test_template)
            record_step(results, "Selected Dehumidifier from template dropdown", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Dehumidifier from template dropdown", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def fill_project_form():
            page.locator('input[formcontrolname="postcode"]').first.fill("5242")
            page.locator('input[formcontrolname="town"]').first.fill("Birr")
            timestamp = datetime.now(UTC).strftime("%d_%m_%Y_%H_%M_%S")
            page.locator('input[formcontrolname="subName"]').first.fill(f"Testing_HZ105_Hybrid_WW_{timestamp}")
            page.locator('input[formcontrolname="street"]').first.fill("Street")
            page.wait_for_timeout(1000)
            try:
                ok = page.locator('button:has-text("ok")').first
                if ok.is_visible(timeout=2000):
                    ok.click()
            except Exception:
                pass
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
        
        try:
            retry_step(fill_project_form)
            record_step(results, "Filled project form fields", "pass", page)
        except Exception as exc:
            record_step(results, "Filled project form fields", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def click_next_button():
            page.locator('button[mat-flat-button]:has-text("next")').first.click()
            page.wait_for_timeout(2000)
            try:
                ok = page.locator('button:has-text("Ok")').first
                if ok.is_visible(timeout=3000):
                    ok.click()
            except Exception:
                pass
        
        try:
            retry_step(click_next_button)
            record_step(results, "Clicked Next button (step 1)", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Next button (step 1)", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def click_add_circle_button():
            page.wait_for_timeout(3000)
            page.evaluate("window.scrollTo(0, 400)")
            page.wait_for_timeout(1000)
            
            add_circle_selectors = [
                'mat-icon:text("add_circle")',
                'mat-icon:has-text("add_circle")',
                'mat-icon.cursor-pointer:has-text("add_circle")',
                'mat-icon[mattooltipposition="above"]:has-text("add_circle")',
                'mat-icon.mat-tooltip-trigger:has-text("add_circle")',
            ]
            
            for selector in add_circle_selectors:
                try:
                    add_button = page.locator(selector).first
                    add_button.wait_for(state="visible", timeout=5000)
                    add_button.scroll_into_view_if_needed()
                    page.wait_for_timeout(500)
                    add_button.click()
                    page.wait_for_timeout(2000)
                    return
                except Exception:
                    continue
            
            clicked = page.evaluate('''
                const icons = document.querySelectorAll('mat-icon');
                for (const icon of icons) {
                    if (icon.textContent.trim() === 'add_circle') {
                        icon.click();
                        return true;
                    }
                }
                return false;
            ''')
            if not clicked:
                raise RuntimeError("Could not find or click add_circle button")
            page.wait_for_timeout(2000)
        
        # Snapshot the template's pre-loaded item rows BEFORE adding our device, so we
        # can identify OUR added row afterwards by difference (device descriptions
        # render in German, so we cannot match by the English price-class name).
        pre_add_row_sigs = set(page.evaluate(
            r"""() => [...document.querySelectorAll('tr, mat-row')]
                   .filter(r => r.querySelector('input'))
                   .map(r => (r.innerText || '').replace(/\s+/g, ' ').trim())"""))

        try:
            retry_step(click_add_circle_button)
            record_step(results, "Clicked add_circle button to add items", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked add_circle button to add items", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def select_category():
            page.wait_for_timeout(1000)
            page.locator('mat-select[formcontrolname="class"]').first.click()
            page.wait_for_timeout(1000)
            page.locator('mat-option:has-text("Warm water heaters")').first.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_category)
            record_step(results, "Selected Category: Warm water heaters", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Category: Warm water heaters", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def select_group():
            page.locator('mat-select[formcontrolname="group"]').first.click()
            page.wait_for_timeout(1000)
            # Select HZ105 / Hybrid (GEN3) group
            page.locator('mat-option:has-text("HZ105 / Hybrid")').first.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_group)
            record_step(results, "Selected Group: HZ105 / Hybrid (GEN3)", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Group: HZ105 / Hybrid (GEN3)", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def select_price_class():
            page.wait_for_timeout(2000)
            try:
                page.locator('.cdk-overlay-backdrop').wait_for(state="hidden", timeout=3000)
            except Exception:
                pass
            dialog = page.locator('mat-dialog-container').first
            dialog.evaluate('el => el.scrollTop = el.scrollHeight')
            page.wait_for_timeout(500)
            pf = page.locator('mat-form-field:has(mat-label:text("Price Class"))').first
            pf.scroll_into_view_if_needed()
            pf.locator('mat-select').first.click(force=True)
            page.wait_for_timeout(1000)
            # Select HZ 105 / Hybrid (GEN3) price class
            page.locator('mat-option:has-text("HZ 105 / Hybrid")').first.click()
            page.wait_for_timeout(1000)
        
        try:
            retry_step(select_price_class)
            record_step(results, "Selected Price Class: HZ 105 / Hybrid (GEN3)", "pass", page)
        except Exception as exc:
            record_step(results, "Selected Price Class: HZ 105 / Hybrid (GEN3)", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def click_ok_button():
            page.locator('button:has-text("ok")').first.click()
            page.wait_for_timeout(2000)
        
        try:
            retry_step(click_ok_button)
            record_step(results, "Clicked Ok button to add item", "pass", page)
        except Exception as exc:
            record_step(results, "Clicked Ok button to add item", "fail", page, str(exc))
            write_results(results, test_metadata)
            raise

        def get_expected_price(days):
            for tier in pricing_data["price_classes"][0]["price_tiers"]:
                if tier["to_day"] is None:
                    if days >= tier["from_day"]:
                        return tier["price"]
                elif tier["from_day"] <= days <= tier["to_day"]:
                    return tier["price"]
            return None

        def get_all_boundary_days():
            all_days = set()
            for tier in pricing_data["price_classes"][0]["price_tiers"]:
                for day in tier["boundary_tests"]:
                    all_days.add(day)
            return sorted(all_days)

        def find_added_row():
            # Our added row is the input-bearing row that did NOT exist before the add
            # (and is not a subtotal line, whose text also changes when totals update).
            rows = page.locator('tr:has(input), mat-row:has(input)')
            for i in range(rows.count()):
                r = rows.nth(i)
                txt = " ".join((r.inner_text() or "").split())
                if not txt or txt in pre_add_row_sigs:
                    continue
                if "Subtotal" in txt or "Zwischensumme" in txt or "Object" in txt:
                    continue
                return r
            return None

        def test_price_for_days(days):
            """Set rental days on OUR added device row and read its displayed price."""
            device_row = None
            for _ in range(8):
                device_row = find_added_row()
                if device_row is not None:
                    break
                page.wait_for_timeout(500)
            if device_row is None:
                raise RuntimeError("Could not locate the added device row after add")
            device_row.scroll_into_view_if_needed()

            # Input index 1 in the row is the rental-days field (index 0 is Qty).
            days_input = device_row.locator('input').nth(1)
            days_input.wait_for(state="visible", timeout=5000)
            days_input.click(click_count=3)
            page.wait_for_timeout(200)
            days_input.fill(str(days))
            days_input.press("Tab")
            page.wait_for_timeout(1500)

            # Read the CHF/Unit price from THIS row's price column.
            actual_price = None
            cell = device_row.locator('td.mat-column-price, [class*="column-price"]').first
            if cell.count():
                for el in cell.locator('p, span').all():
                    t = (el.text_content() or "").strip().replace(",", ".")
                    try:
                        actual_price = round(float(t), 2)
                        break
                    except ValueError:
                        continue
            if actual_price is None:
                # Fallback: scan the row's cells for a parseable price.
                for c in device_row.locator('td, mat-cell').all():
                    t = (c.text_content() or "").strip().replace(",", ".")
                    try:
                        actual_price = round(float(t), 2)
                        break
                    except ValueError:
                        continue

            expected_price = get_expected_price(days)
            return actual_price, expected_price

        for days in get_all_boundary_days():
            try:
                actual, expected = test_price_for_days(days)
                if abs(actual - expected) < 0.01:
                    record_step(results, f"Price test: {days} days = {actual} CHF (expected {expected})", "pass", page)
                else:
                    record_step(results, f"Price test: {days} days = {actual} CHF (expected {expected})", "fail", page, f"Mismatch")
            except Exception as exc:
                record_step(results, f"Price test: {days} days", "fail", page, str(exc))

        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-pricing-test-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - Pricing test complete", "pass", page)
        except Exception as exc:
            record_step(results, "Final screenshot captured", "fail", page, str(exc))
        finally:
            video_path_obj = None
            if record_video and not headless:
                page.close()
                video_path = page.video.path()
                video_filename = Path(video_path).name
                video_path = convert_video_to_mp4(video_path)
                video_filename = Path(video_path).name
                video_path_obj = Path(video_path)
            
            browser.close()
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            test_metadata["duration"] = f"{int(duration_seconds // 3600):02d} hr {int((duration_seconds % 3600) // 60):02d} min {int(duration_seconds % 60):02d} sec"
            
            all_passed = all(step.get("status") == "pass" for step in results)
            
            if video_filename:
                if all_passed and not keep_video:
                    if video_path_obj and video_path_obj.exists():
                        video_path_obj.unlink()
                else:
                    test_metadata["video_file"] = video_filename
            
            write_results(results, test_metadata)
            context.close()


def write_results(results, test_metadata=None):
    all_passed = all(step.get("status") == "pass" for step in results)
    output = {"overall_status": "pass" if all_passed else "fail", "steps": results}
    if test_metadata:
        output = {**test_metadata, **output}
    with open(RESULTS_PATH, "w") as f:
        json.dump(output, f, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_pricing_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
