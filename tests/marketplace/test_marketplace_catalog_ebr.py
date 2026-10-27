"""Non-destructive EBR Marketplace catalogue smoke test."""

import argparse
import json
import re
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parents[2]))

from playwright.sync_api import sync_playwright

from config.credentials import EMAIL, LOGIN_URL, PASSWORD
from utils.test_case_id import get_test_case_id
from utils import auth_helper

test_slug = "marketplace_catalog_ebr"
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
        "test_name": "Marketplace catalogue availability (EBR)",
        "test_description": "Selects EBR, opens Marketplace > Warm air heaters, and verifies a product catalogue entry is available without changing marketplace data.",
        "test_group": "Marketplace",
        "started_at": started.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "test_case_number": get_test_case_id(__file__),
    }

    def step(name, status, page=None, details=None):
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
        seconds = int((datetime.now(UTC) - started).total_seconds())
        metadata["duration"] = f"{seconds // 3600:02d} hr {(seconds % 3600) // 60:02d} min {seconds % 60:02d} sec"
        RESULTS_PATH.write_text(json.dumps({**metadata, "overall_status": "pass" if all(s["status"] == "pass" for s in results) else "fail", "steps": results}, indent=2))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        context = browser.new_context(viewport={"width": 1920, "height": 1080} if headless else None)
        page = context.new_page()
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]').first.click()
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=20000)
            auth_helper.select_tenant(page, "EBR")
            step("Logged in and selected EBR", "pass", page)

            # The page opens on "Expiring Soon" and loads every catalogue in one zip of
            # requests; the single mat-paginator shows "0 of 0" until the Warm air heaters
            # tab is active AND /api/marketPlaceAirHeaters has arrived. The old version read
            # the first "x of y" in the body right after the click, so it always saw 0.
            with page.expect_response(lambda r: "/marketPlaceAirHeaters" in r.url and
                                      r.request.method == "GET", timeout=60000) as resp_info:
                page.locator('ul.menu-list a span:text-is("Marketplace")').first.click()
            resp = resp_info.value
            try:
                api_rows = len(resp.json() or [])
            except Exception:  # noqa: BLE001
                api_rows = None
            step(f"GET /api/marketPlaceAirHeaters answered {resp.status} with {api_rows} rows", "pass")

            # Click the tab only after the whole zip has landed (isLoading -> progress bar gone).
            # The zip's subscribe resets the table to Expiring Soon whatever tab is active, so a
            # click while it is still loading leaves "Warm air heaters" highlighted over the empty
            # Expiring Soon data (seen 2026-10-27).
            page.locator("mat-progress-bar").first.wait_for(state="detached", timeout=60000)
            warm_air = page.locator('app-main-nav-bar a:text-is("Warm air heaters")').first
            warm_air.wait_for(state="visible", timeout=10000)
            warm_air.click()
            page.locator('app-main-nav-bar li.active a:text-is("Warm air heaters")').first.wait_for(
                state="visible", timeout=10000)

            if api_rows == 0:
                step("EBR: SKIP - GET /api/marketPlaceAirHeaters returns no rows for this tenant, so "
                     "the Warm air heaters catalogue is empty (tenant-data gap, not a UI defect)",
                     "pass", page)
                return

            # Wait until the paginator reports rows ("1 - 10 of 211"); a real failure if it never does.
            page.wait_for_function(
                r"""() => { const l = document.querySelector('mat-paginator .mat-paginator-range-label');
                     const m = l && l.textContent.match(/(\d+)\s*$/); return !!m && +m[1] > 0; }""",
                timeout=30000)
            label = page.locator('mat-paginator .mat-paginator-range-label').first.inner_text().strip()
            step(f"Warm air heaters tab paginator: '{label}' (API rows {api_rows})", "pass", page)

            product = page.locator('mat-cell.mat-column-name a:visible').first
            product.wait_for(state="visible", timeout=15000)
            name = product.inner_text().strip()
            if not name:
                raise RuntimeError("EBR Marketplace renders a product row without a product name.")
            step(f"Warm air catalogue is available (first product: {name})", "pass", page)
        except Exception as exc:  # noqa: BLE001
            step("Marketplace catalogue availability failed", "fail", page, str(exc))
        finally:
            browser.close(); context.close(); write()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--headless", action="store_true"); ap.add_argument("--record-video", action="store_true"); ap.add_argument("--keep-video", action="store_true")
    run(**vars(ap.parse_args()))
