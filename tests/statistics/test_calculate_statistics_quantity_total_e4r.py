"""
Test case: Calculate Statistics Quantity and Total - E4R
Verifies that the sum of quantities and totals for all categories matches the displayed totals.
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

test_name = "Calculate Statistics Quantity and Total - E4R"
test_description = "Verifies that the sum of quantities and totals for all categories matches the displayed totals for E4R tenant."
test_group = "Statistics"
test_slug = "calculate_statistics_quantity_total_e4r"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"
TENANT_NAME = "E4R"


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


def parse_number(text):
    """Parse number from text, handling Swiss formatting (apostrophes and commas)"""
    # Remove apostrophes (thousand separators) and replace comma with dot for decimal
    cleaned = text.strip().replace("'", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def run_statistics_test(headless=True, record_video=False, keep_video=False):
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

        # ── NAVIGATE TO STATISTICS ─────────────────────────────────────────────
        try:
            stats_link = page.locator('a:has(mat-icon:has-text("extension")) span:has-text("Statistics")').first
            stats_link.wait_for(state="visible", timeout=10000)
            stats_link.click()
            page.wait_for_timeout(3000)
            record_step(results, "Navigated to Statistics page", "pass", page)
        except Exception as exc:
            record_step(results, "Navigated to Statistics page", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── GET CATEGORY VALUES ────────────────────────────────────────────────
        categories = {
            "Dehumidification": {"quantity": 0, "total": 0.0},
            "Warm Air": {"quantity": 0, "total": 0.0},
            "Hot Water": {"quantity": 0, "total": 0.0},
            "Sales": {"quantity": 0, "total": 0.0},
            "Cooling": {"quantity": 0, "total": 0.0}
        }

        try:
            # Find all table rows
            rows = page.locator('tr.mat-row')
            row_count = rows.count()
            
            for i in range(row_count):
                row = rows.nth(i)
                cells = row.locator('td.mat-cell')
                
                if cells.count() >= 3:
                    # First cell is category name
                    category_name = cells.first.inner_text().strip()
                    
                    # Check if this is one of our categories
                    if category_name in categories:
                        # Second cell is quantity (align-right)
                        quantity_cell = cells.nth(1)
                        quantity_text = quantity_cell.inner_text().strip()
                        quantity = int(parse_number(quantity_text))
                        
                        # Third cell is total (align-right)
                        total_cell = cells.nth(2)
                        total_text = total_cell.inner_text().strip()
                        total = parse_number(total_text)
                        
                        categories[category_name]["quantity"] = quantity
                        categories[category_name]["total"] = total
            
            # Log all category values
            for cat_name, values in categories.items():
                record_step(
                    results,
                    f"{cat_name}: Quantity={values['quantity']}, Total={values['total']:.2f}",
                    "pass",
                    page
                )
        except Exception as exc:
            record_step(results, "Get category values", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── GET DISPLAYED TOTALS ───────────────────────────────────────────────
        displayed_quantity = 0
        displayed_total = 0.0
        
        try:
            # Find "Quantity: X" heading
            quantity_heading = page.locator('h6:has-text("Quantity:")').first
            quantity_heading.wait_for(state="visible", timeout=5000)
            quantity_text = quantity_heading.inner_text().strip()
            # Extract number after "Quantity: "
            quantity_match = re.search(r'Quantity:\s*([\d\']+)', quantity_text)
            if quantity_match:
                displayed_quantity = int(parse_number(quantity_match.group(1)))
            
            record_step(results, f"Displayed Quantity: {displayed_quantity}", "pass", page)
        except Exception as exc:
            record_step(results, "Get displayed quantity", "fail", page, str(exc))

        try:
            # Find "Total: X" heading
            total_heading = page.locator('h6:has-text("Total:")').first
            total_heading.wait_for(state="visible", timeout=5000)
            total_text = total_heading.inner_text().strip()
            # Extract number after "Total: "
            total_match = re.search(r'Total:\s*([\d\'\.,]+)', total_text)
            if total_match:
                displayed_total = parse_number(total_match.group(1))
            
            record_step(results, f"Displayed Total: {displayed_total:.2f}", "pass", page)
        except Exception as exc:
            record_step(results, "Get displayed total", "fail", page, str(exc))

        # ── CALCULATE SUMS ─────────────────────────────────────────────────────
        calculated_quantity = sum(cat["quantity"] for cat in categories.values())
        calculated_total = sum(cat["total"] for cat in categories.values())
        
        record_step(
            results,
            f"Calculated Quantity: {calculated_quantity}",
            "pass",
            page
        )
        record_step(
            results,
            f"Calculated Total: {calculated_total:.2f}",
            "pass",
            page
        )

        # ── VERIFY QUANTITY MATCH ──────────────────────────────────────────────
        if calculated_quantity == displayed_quantity:
            record_step(
                results,
                f"Quantity matches: {calculated_quantity} = {displayed_quantity}",
                "pass",
                page
            )
        else:
            record_step(
                results,
                "Quantity matches",
                "fail",
                page,
                f"Calculated: {calculated_quantity}, Displayed: {displayed_quantity}"
            )

        # ── VERIFY TOTAL MATCH ─────────────────────────────────────────────────
        # Allow small floating point difference (0.01)
        if abs(calculated_total - displayed_total) < 0.01:
            record_step(
                results,
                f"Total matches: {calculated_total:.2f} ≈ {displayed_total:.2f}",
                "pass",
                page
            )
        else:
            record_step(
                results,
                "Total matches",
                "fail",
                page,
                f"Calculated: {calculated_total:.2f}, Displayed: {displayed_total:.2f}"
            )

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-statistics-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, f"Final screenshot - Statistics test complete for {TENANT_NAME}", "pass", page)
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
    parser = argparse.ArgumentParser(description="Run statistics calculation test for E4R")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_statistics_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
