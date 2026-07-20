"""
Test case: Weather Widget Check - SET
Verifies that weather temperatures are displayed for all cities in the dropdown.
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

test_name = "Weather Widget Check - SET"
test_description = "Verifies that weather temperatures are displayed for all cities in the dropdown for SET tenant."
test_group = "Dashboard Functionality"
test_slug = "weather_check_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"
TENANT_NAME = "SET"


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


def extract_temperature(temp_text):
    """Extract numeric temperature from text like '24°' or '7°'"""
    match = re.search(r'(-?\d+)°', temp_text)
    return match.group(1) if match else None


def run_weather_check_test(headless=True, record_video=False, keep_video=False):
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

        # ── VERIFY DASHBOARD LOADED ────────────────────────────────────────────
        try:
            page.wait_for_timeout(2000)
            current_url = page.url
            if "dashboard" in current_url.lower():
                record_step(results, f"Dashboard loaded: {current_url}", "pass", page)
            else:
                record_step(results, "Dashboard loaded", "fail", page, f"Not on dashboard: {current_url}")
        except Exception as exc:
            record_step(results, "Dashboard loaded", "fail", page, str(exc))

        # ── GET ALL CITY OPTIONS ───────────────────────────────────────────────
        city_names = []
        try:
            # Click on the city dropdown to open it (second mat-select on page - weather widget)
            city_dropdown = page.locator('mat-select').nth(1)
            city_dropdown.wait_for(state="visible", timeout=10000)
            city_dropdown.click()
            page.wait_for_timeout(1000)
            
            # Get all city options
            city_options = page.locator('mat-option .mat-option-text')
            city_count = city_options.count()
            
            for i in range(city_count):
                city_name = city_options.nth(i).inner_text().strip()
                city_names.append(city_name)
            
            # Close the dropdown by clicking elsewhere
            page.keyboard.press('Escape')
            page.wait_for_timeout(500)
            
            record_step(
                results,
                f"Found {len(city_names)} cities: {', '.join(city_names[:3])}... {city_names[-1]}",
                "pass",
                page
            )
        except Exception as exc:
            record_step(results, "Get city options", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata)
            raise

        # ── CHECK WEATHER FOR EACH CITY ────────────────────────────────────────
        failed_cities = []
        
        for city_name in city_names:
            try:
                # Open city dropdown (second mat-select - weather widget)
                city_dropdown = page.locator('mat-select').nth(1)
                city_dropdown.click()
                page.wait_for_timeout(800)
                
                # Select the city
                city_option = page.locator(f'mat-option:has-text("{city_name}")').first
                city_option.click()
                page.wait_for_timeout(2000)
                
                # Check warmest day temperature
                warmest_day = page.locator('div.warmest-day div.degree-value').first
                warmest_day.wait_for(state="visible", timeout=5000)
                warmest_temp = warmest_day.inner_text().strip()
                warmest_value = extract_temperature(warmest_temp)
                
                # Check average day temperature
                average_day = page.locator('div.average-day div.degree-value').first
                average_day.wait_for(state="visible", timeout=5000)
                average_temp = average_day.inner_text().strip()
                average_value = extract_temperature(average_temp)
                
                # Check coldest day temperature
                coldest_day = page.locator('div.coldest-day div.degree-value').first
                coldest_day.wait_for(state="visible", timeout=5000)
                coldest_temp = coldest_day.inner_text().strip()
                coldest_value = extract_temperature(coldest_temp)
                
                # Verify all temperatures are present
                if warmest_value and average_value and coldest_value:
                    record_step(
                        results,
                        f"{city_name}: Warmest {warmest_value}°, Average {average_value}°, Coldest {coldest_value}°",
                        "pass",
                        page
                    )
                else:
                    failed_cities.append(city_name)
                    record_step(
                        results,
                        f"{city_name}: Weather data incomplete",
                        "fail",
                        page,
                        f"Warmest: {warmest_value}, Average: {average_value}, Coldest: {coldest_value}"
                    )
                
            except Exception as exc:
                failed_cities.append(city_name)
                record_step(results, f"{city_name}: Weather check failed", "fail", page, str(exc))

        # ── SUMMARY ────────────────────────────────────────────────────────────
        if not failed_cities:
            record_step(
                results,
                f"All {len(city_names)} cities have weather data",
                "pass",
                page
            )
        else:
            record_step(
                results,
                f"Weather check summary",
                "fail",
                page,
                f"Failed cities: {', '.join(failed_cities)}"
            )

        # ── FINAL SCREENSHOT ───────────────────────────────────────────────────
        try:
            page.screenshot(path=str(SCREENSHOT_DIR / "final-weather-check-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, f"Final screenshot - Weather check complete for {TENANT_NAME}", "pass", page)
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
    parser = argparse.ArgumentParser(description="Run weather widget check test for SET")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    parser.add_argument("--keep-video", action="store_true", default=False)
    args = parser.parse_args()
    run_weather_check_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
