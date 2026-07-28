"""
Test case: Every tenant has usable price-list positions (all tenants)

Guard for the rollout gap behind SUP-433 (Fatos: "Preisliste nicht anwählbar … bei allen
Mandanten"). SILO-2039 made price-list positions opt-in for the project pickers and defaulted them
to OFF, but no back-fill was shipped — so on a tenant where nothing was ticked, the Price List
dropdown is empty and nobody can book against a price list at all.

Measured on staging 2026-07-23: SET 2 enabled of 339, SUD 0 of 184, E4R 0 of 95, HKU 0 of 275.

For each tenant this reports how many positions are enabled per flag and fails any tenant with
zero Time Sheet positions. It also records the position count and companyId so the per-tenant
price lists stay visibly separate.

Read-only: reads the app's own /api/priceLists responses (never a replay — after a tenant switch a
stale token silently returns the previous tenant's list). Changes nothing.
"""
import argparse
import json
import re
import sys
sys.dont_write_bytecode = True
from collections import Counter
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

test_name = "Every tenant has usable price-list positions (all tenants)"
test_description = ("SILO-2039 made price-list positions opt-in and defaulted them off without a "
                    "back-fill, leaving tenants unable to select any price list. Counts the "
                    "positions enabled for Time Sheet / Material List / Additional Services on each "
                    "tenant and fails any tenant with none enabled for Time Sheet. Read-only.")
test_group = "Price List Selection"
test_slug = "pricelist_enabled_coverage_all_tenants"
TENANTS = ["SET", "SUD", "E4R", "HKU"]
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
    summary = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless,
                                    args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()
        try:
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            record_step(results, "Logged in", "pass", page)

            for tenant in TENANTS:
                if not H.select_tenant(page, tenant):
                    record_step(results, f"{tenant}: tenant not selectable for this account", "fail")
                    continue
                items = H.capture_price_lists(page)
                counts = {f: sum(1 for i in items if i.get(f)) for f in H.FLAGS}
                cids = Counter(str(i.get("companyId"))[-6:] for i in items)
                summary[tenant] = {"positions": len(items), **counts, "companyIds": dict(cids)}

                if not items:
                    record_step(results, f"{tenant}: no price-list positions returned — cannot "
                                         f"assess", "fail", page)
                    continue
                line = (f"{tenant}: {len(items)} position(s), companyId(s) {dict(cids)} | "
                        f"TimeSheet={counts['timeSheetWork']} "
                        f"MaterialList={counts['materialListWork']} "
                        f"AdditionalServices={counts['additionalServiceWork']}")
                if counts["timeSheetWork"] == 0:
                    record_step(results,
                                f"FAIL - {line}. No position is enabled for Time Sheet, so the "
                                f"working-hours Price List dropdown is empty on this tenant and no "
                                f"price list can be booked (SUP-433). A back-fill or bulk-enable is "
                                f"needed — {len(items)} positions cannot be ticked by hand.",
                                "fail", page)
                else:
                    record_step(results, line, "pass", page)

            if summary:
                blocked = [t for t, s in summary.items() if s.get("timeSheetWork") == 0]
                record_step(results,
                            f"SUMMARY {json.dumps(summary, ensure_ascii=False)}",
                            "fail" if blocked else "pass")
                if blocked:
                    record_step(results,
                                f"{len(blocked)}/{len(summary)} tenant(s) cannot use price lists in "
                                f"working hours: {blocked}", "fail")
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
    ap = argparse.ArgumentParser(description="Price-list enabled coverage across tenants")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
