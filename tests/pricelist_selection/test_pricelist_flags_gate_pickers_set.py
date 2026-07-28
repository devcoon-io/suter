"""
Test case: Price-list flags gate the project pickers (SET)

SILO-2039 / SUP-342 core contract. Each price-list position has three flags —
Time Sheet (timeSheetWork) / Material List (materialListWork) / Additional Services
(additionalServiceWork) — and a position must be selectable in the matching project screen ONLY
when its flag is on. Positions default to OFF.

This is the "does the delivered feature actually work" guard:
  1. read the position's current flags
  2. force Time Sheet OFF  -> it must NOT appear in the working-hours Price List dropdown
  3. force Time Sheet ON   -> it MUST appear
  4. restore the original flags (always, in `finally`)

The working-hours dialog is only opened and read; nothing is saved, so no timesheet record is
created. The only mutation is the position's own flag, which is reverted.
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

test_name = "Price-list flags gate the project pickers (SET)"
test_description = ("A price-list position must be selectable under Time Sheet only when its "
                    "Time Sheet flag is set. Forces the flag off (position must be absent from the "
                    "working-hours Price List dropdown), then on (must be present), then restores "
                    "the original flags. No timesheet record is saved.")
test_group = "Price List Selection"
test_slug = "pricelist_flags_gate_pickers_set"
TENANT = "SET"
POSITION = "Assembly / disassembly WL"      # DE: Montage / Demontage WL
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


def offered(page, project, position_id):
    """Is the position offered in the working-hours Price List?

    Matches on the position's `_id` from /api/priceListsTimeSheetWork, not on the label — a
    tenant's own position and a foreign one can render under identical text, so a label check
    would give a false 'offered'.
    """
    opened, options = H.open_timesheet_and_capture(page, project)
    labels = H.pricelist_options(page) if opened else []
    H.close_dialog(page)
    if not opened:
        return None, labels
    return any(str(o.get("_id")) == str(position_id) for o in options), labels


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
    original = None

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

            items = H.capture_price_lists(page)
            pos = H.find_position(items, POSITION)
            if not pos:
                raise RuntimeError(f"'{POSITION}' not found in the {TENANT} price list")
            position_id = pos.get("_id")
            record_step(results, f"Target position: {H.describe(pos)}", "pass")

            project, pname = H.build_fresh_project(page, prefix="Test_PLFlags")
            if not project:
                raise RuntimeError("could not build a project to test against")
            record_step(results,
                        f"Built a NEW project {pname} and drove it to Active - the change under "
                        f"test is verified only against post-deploy data (gotcha 7)", "pass", page)

            if not H.open_position(page, POSITION):
                raise RuntimeError(f"could not open price-list position '{POSITION}'")
            original = H.read_flags(page)
            record_step(results, f"Read original flags of '{POSITION}': {original}", "pass", page)

            # ---- flag OFF -> must NOT be offered ----
            H.set_flags(page, timeSheetWork=False)
            is_offered, opts = offered(page, project, position_id)
            if is_offered is None:
                record_step(results, "Could not open the working-hours dialog", "fail", page)
            elif is_offered:
                record_step(results,
                            f"FAIL - '{POSITION}' is still offered in the Time Sheet Price List "
                            f"dropdown while its Time Sheet flag is OFF. Options: {opts}",
                            "fail", page)
            else:
                record_step(results,
                            f"Flag OFF -> position correctly absent from the dropdown "
                            f"({len(opts)} other option(s) offered)", "pass", page)

            # ---- flag ON -> must be offered ----
            if not H.open_position(page, POSITION):
                raise RuntimeError("could not reopen the position")
            H.set_flags(page, timeSheetWork=True)
            is_offered, opts = offered(page, project, position_id)
            if is_offered is None:
                record_step(results, "Could not open the working-hours dialog", "fail", page)
            elif is_offered:
                record_step(results,
                            f"Flag ON -> position correctly offered in the dropdown "
                            f"({len(opts)} option(s))", "pass", page)
            else:
                record_step(results,
                            f"FAIL - '{POSITION}' has its Time Sheet flag ON but is NOT offered in "
                            f"the working-hours Price List dropdown. Options: {opts}", "fail", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Unexpected error", "fail", page, str(exc))
        finally:
            # restore the position exactly as found
            if original:
                try:
                    if H.open_position(page, POSITION):
                        H.set_flags(page, **{k: v for k, v in original.items() if v is not None})
                        now = H.read_flags(page) if H.open_position(page, POSITION) else None
                        page.keyboard.press("Escape")
                        record_step(results, f"Restored original flags {original} (now {now})",
                                    "pass" if now in (None, original) else "fail", page)
                except Exception as exc:  # noqa: BLE001
                    record_step(results, f"CLEANUP FAILED - restore '{POSITION}' flags to "
                                         f"{original} by hand", "fail", page, str(exc))
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = (f"{int(secs//3600):02d} hr {int((secs%3600)//60):02d} min "
                                f"{int(secs%60):02d} sec")
            write_results(results, meta)
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Price-list flags gate the project pickers (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
