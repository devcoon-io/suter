"""SET-parity dashboard health check for the EBR tenant."""

import argparse
import json
import re
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.sync_api import sync_playwright

from config.credentials import EMAIL, LOGIN_URL, PASSWORD
from utils.test_case_id import get_test_case_id

test_slug = "dashboard_health_ebr"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"


def run(headless=True, record_video=False, keep_video=False):
    del record_video, keep_video
    if ARTIFACT_DIR.exists():
        shutil.rmtree(ARTIFACT_DIR)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    started = datetime.now(UTC)
    results = []
    metadata = {
        "test_name": "Dashboard health (EBR)",
        "test_description": "Checks EBR dashboard ongoing-projects metric, Kanban navigation, and weather widget data.",
        "test_group": "Dashboard Functionality",
        "started_at": started.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "test_case_number": get_test_case_id(__file__),
    }

    def record(name, status, page=None, details=None):
        entry = {"step": name, "status": status}
        if details:
            entry["details"] = details
        if page:
            try:
                image = SCREENSHOT_DIR / f"{len(results)+1:02d}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}.jpeg"
                page.screenshot(path=str(image), full_page=False, type="jpeg", quality=50)
                entry["screenshot"] = str(image)
            except Exception:
                pass
        results.append(entry)

    def write():
        elapsed = int((datetime.now(UTC) - started).total_seconds())
        metadata["duration"] = f"{elapsed // 3600:02d} hr {(elapsed % 3600) // 60:02d} min {elapsed % 60:02d} sec"
        RESULTS_PATH.write_text(json.dumps({**metadata, "overall_status": "pass" if all(x["status"] == "pass" for x in results) else "fail", "steps": results}, indent=2))

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        context = browser.new_context(viewport={"width": 1920, "height": 1080} if headless else None)
        page = context.new_page()
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]').first.click()
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=20000)
            record("Logged in", "pass", page)

            page.locator("xpath=/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div").click()
            page.get_by_role("option", name="EBR", exact=True).click()
            page.wait_for_timeout(1500)
            record("Selected EBR tenant", "pass", page)

            ongoing = page.locator('a[routerlink="/projects/kanbanBoard"]').first
            ongoing.wait_for(state="visible", timeout=10000)
            count = int(ongoing.inner_text().strip())
            if count < 0:
                raise RuntimeError(f"Invalid ongoing-project count: {count}")
            record(f"Dashboard ongoing-projects count is valid ({count})", "pass", page)

            page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first.click()
            page.locator('div.kanbanBoard-block-wrap').first.wait_for(state="visible", timeout=20000)
            record("Kanban board is available", "pass", page)

            page.goto(LOGIN_URL.replace("/login", "/dashboard"), wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(1500)
            city_select = page.locator('mat-select').nth(1)
            city_select.wait_for(state="visible", timeout=10000)
            city_select.click()
            cities = page.locator('mat-option .mat-option-text')
            city_count = cities.count()
            if city_count == 0:
                raise RuntimeError("EBR dashboard weather widget has no city options.")
            first_city = cities.first.inner_text().strip()
            page.keyboard.press("Escape")
            record(f"Weather widget exposes {city_count} city option(s); first is {first_city}", "pass", page)

            for selector in ('div.warmest-day div.degree-value', 'div.average-day div.degree-value', 'div.coldest-day div.degree-value'):
                value = page.locator(selector).first
                value.wait_for(state="visible", timeout=8000)
                if not re.search(r"-?\d+°", value.inner_text()):
                    raise RuntimeError(f"Weather widget returned no temperature for {selector}: {value.inner_text()!r}")
            record("Weather widget shows warmest, average, and coldest temperatures", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record("Dashboard health failed", "fail", page, str(exc))
        finally:
            try:
                page.screenshot(path=str(SCREENSHOT_DIR / "final-state.jpeg"), full_page=False, type="jpeg", quality=50)
            except Exception:
                pass
            browser.close()
            context.close()
            write()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--record-video", action="store_true")
    parser.add_argument("--keep-video", action="store_true")
    args = parser.parse_args()
    run(**vars(args))
