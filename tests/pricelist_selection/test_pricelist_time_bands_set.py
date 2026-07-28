"""
Test case: Working hours applies the correct price tier per time band (SET)

SILO-2039 / SUP-342. A price-list position with graduation `daytime` carries FOUR tiers:
    [0] Mo-Fr 08:00-18:00   [1] Mo-Fr 18:01-07:59   [2] Saturdays   [3] Su & Holidays
Simon (22 May 2026): evening, Saturday and Sunday work must cost more. A working-hours record must
therefore charge the tier matching the booked date and time.

KNOWN TO FAIL AT TIME OF WRITING (2026-07-23): the record always takes tier [0]. Measured on SET
with tiers 110 / 135 / 140 / 150 — evening, Saturday and Sunday all returned 110. Confirmed three
times. This test is the regression guard for that fix; it should go green once the tier lookup is
implemented.

The test reads the position's real tiers from the price list and derives the expectations, so it
keeps working if the prices are re-configured. It only fills and reads the working-hours dialog —
nothing is saved, so no timesheet record is created and no configuration is changed.
"""
import argparse
import json
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

test_name = "Working hours applies the correct price tier per time band (SET)"
test_description = ("A daytime-graduated price-list position holds four tiers (Mo-Fr 08:00-18:00, "
                    "Mo-Fr 18:01-07:59, Saturdays, Su & Holidays). Books working-hours windows "
                    "inside each band and asserts the Price equals that band's tier. Reads the "
                    "tiers from the price list so it survives re-pricing. Read-only on the project.")
test_group = "Price List Selection"
test_slug = "pricelist_time_bands_set"
TENANT = "SET"
POSITION = "Assembly / disassembly WL"      # DE: Montage / Demontage WL
# Windows sit wholly inside one band so the expected tier is unambiguous.
# 23.07.2026 = Thursday, 25.07 = Saturday, 26.07 = Sunday.
BANDS = [("Mo-Fr 08:00-18:00", "23.07.2026", "09:00", "12:00", 0),
         ("Mo-Fr 18:01-07:59", "23.07.2026", "19:00", "21:00", 1),
         ("Mo-Fr before 08:00", "23.07.2026", "05:00", "07:00", 1),
         ("Saturday",          "25.07.2026", "09:00", "12:00", 2),
         ("Su & Holidays",     "26.07.2026", "09:00", "12:00", 3)]
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"


def _slug(v):
    v = re.sub(r"[^a-z0-9]+", "-", (v or "").lower()).strip("-")
    return v or "step"


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page is not None:
        try:
            path = SCREENSHOT_DIR / f"{len(results)+1:02d}-{_slug(name)}.jpeg"
            page.screenshot(path=str(path), full_page=False, type="jpeg", quality=45)
            entry["screenshot"] = str(path)
        except Exception:
            pass
    results.append(entry)


def write_results(results, meta=None):
    ok = all(s.get("status") == "pass" for s in results)
    out = {"overall_status": "pass" if ok else "fail", "steps": results}
    if meta:
        out = {**meta, **out}
    with open(RESULTS_PATH, "w") as f:
        json.dump(out, f, indent=2)


def run(headless=True, record_video=False, keep_video=False):
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    start = datetime.now(UTC)
    meta = {"test_name": test_name, "test_description": test_description, "test_group": test_group,
            "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"),
            "test_case_number": get_test_case_id(__file__)}
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless,
                                    args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()
        try:
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            if not H.select_tenant(page, TENANT):
                raise RuntimeError(f"could not select tenant {TENANT}")
            record_step(results, f"Logged in and selected {TENANT}", "pass", page)

            # --- expected tiers, read from the price list itself ---
            items = H.capture_price_lists(page)
            pos = H.find_position(items, POSITION)
            if not pos:
                raise RuntimeError(f"'{POSITION}' not found in the {TENANT} price list")
            tiers = H.tiers_of(pos)
            grad = str(pos.get("graduation"))
            if grad != "daytime" or len(tiers) < 4:
                record_step(results,
                            f"SKIP - '{POSITION}' is graduation={grad} with {len(tiers)} tier(s); "
                            f"this test needs a daytime position with 4 tiers", "fail", page)
                raise RuntimeError("position not daytime-graduated")
            if not pos.get("timeSheetWork"):
                record_step(results,
                            f"SKIP - '{POSITION}' is not enabled for Time Sheet, so it cannot be "
                            f"selected. Enable its Time Sheet flag first.", "fail", page)
                raise RuntimeError("position not enabled for Time Sheet")
            prices = [str(t[1]) for t in tiers]
            record_step(results, f"'{POSITION}' tiers = {prices} (unit={pos.get('unit')}, "
                                 f"graduation={grad})", "pass")

            project, pname = H.build_fresh_project(page, prefix="Test_PLBands")
            if not project:
                raise RuntimeError("could not build a project to test against")
            record_step(results,
                        f"Built a NEW project {pname} and drove it to Active - the change under "
                        f"test is verified only against post-deploy data (gotcha 7)", "pass", page)

            failures = []
            for band, date, frm, till, idx in BANDS:
                expect = H.norm_price(prices[idx])
                if not H.open_timesheet_dialog(page, project):
                    record_step(results, f"{band}: could not open the working-hours dialog",
                                "fail", page)
                    failures.append(band)
                    continue
                H.fill_timesheet(page, date=date, frm=frm, till=till)
                chosen = H.select_pricelist(page, POSITION)
                got = H.norm_price(H.read_price(page))
                if chosen is None:
                    record_step(results, f"{band}: '{POSITION}' not offered in the dropdown",
                                "fail", page)
                    failures.append(band)
                elif got == expect:
                    record_step(results,
                                f"{band} ({date} {frm}-{till}) -> {got} as expected", "pass", page)
                else:
                    record_step(results,
                                f"FAIL - {band} ({date} {frm}-{till}) charged {got or '(blank)'} "
                                f"but tier {idx} of '{POSITION}' is {expect}. The record is not "
                                f"applying the time-band tier.", "fail", page)
                    failures.append(band)
                H.close_dialog(page)

            if failures:
                record_step(results,
                            f"SUMMARY - {len(failures)}/{len(BANDS)} bands charged the wrong tier: "
                            f"{failures}", "fail")
            else:
                record_step(results, f"SUMMARY - all {len(BANDS)} time bands charged correctly",
                            "pass")
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Unexpected error", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = (f"{int(secs//3600):02d} hr {int((secs%3600)//60):02d} min "
                                f"{int(secs%60):02d} sec")
            write_results(results, meta)
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Working-hours time-band pricing (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
