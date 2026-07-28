"""
Test case: Working-hours Price List dropdown is tenant-scoped (SET)

Root cause of SUP-342's "where does the 110 come from?": the working-hours Price List dropdown
lists positions belonging to OTHER tenants. On prod two entries appeared under the same name
`Montage / Demontage WL` — one from another tenant priced 110 and the tenant's own priced 80 —
with no way for the user to tell them apart, so the wrong one was picked. Reproduced on staging:
the SET dropdown offered BOTH `Assembly / disassembly WL` (SET's) and `Montage / Demontage WL`
(SUD's). Ivan is adding the tenant filter.

This test asserts every option in the dropdown belongs to the current tenant, by matching each
option label against the current tenant's own price list (read from the app's own /api/priceLists
response, never a replay — a stale token silently returns another tenant's list).

Also flags duplicate labels, since two identically named options are unusable even if both were
somehow legitimate.

Read-only: opens the dialog, reads the dropdown, saves nothing.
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

test_name = "Working-hours Price List dropdown is tenant-scoped (SET)"
test_description = ("The Price List dropdown in a working-hours record must offer only positions "
                    "belonging to the current tenant. Compares every dropdown option against the "
                    "tenant's own price list and fails on any foreign or duplicated entry. "
                    "Read-only.")
test_group = "Price List Selection"
test_slug = "pricelist_dropdown_tenant_scope_set"
TENANT = "SET"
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
            company = H.watch_company(page)          # attach BEFORE switching tenant
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            if not H.select_tenant(page, TENANT):
                raise RuntimeError(f"could not select tenant {TENANT}")
            if not company["id"]:
                raise RuntimeError("could not capture the current companyId from /api/reLogin")
            record_step(results,
                        f"Logged in and selected {TENANT} (companyId {company['id']})", "pass", page)

            project, pname = H.build_fresh_project(page, prefix="Test_PLScope")
            if not project:
                raise RuntimeError("could not build a project to test against")
            record_step(results,
                        f"Built a NEW project {pname} and drove it to Active - the change under "
                        f"test is verified only against post-deploy data (gotcha 7)", "pass", page)

            opened, options = H.open_timesheet_and_capture(page, project)
            labels = H.pricelist_options(page) if opened else []
            H.close_dialog(page)
            if not opened:
                raise RuntimeError("could not open the working-hours dialog")
            record_step(results,
                        f"/api/priceListsTimeSheetWork returned {len(options)} option(s); "
                        f"dropdown rendered {labels}", "pass", page)

            if not options:
                record_step(results,
                            "No options returned — cannot assess scoping. Enable at least one "
                            "position for Time Sheet first.", "fail", page)
            else:
                cid = company["id"]
                foreign = [o for o in options if str(o.get("companyId")) != str(cid)]
                if foreign:
                    record_step(results,
                                f"FAIL - {len(foreign)} of {len(options)} option(s) offered in the "
                                f"working-hours Price List belong to ANOTHER tenant "
                                f"(current companyId {cid}): "
                                + "; ".join(H.describe(o) for o in foreign)
                                + ". Users cannot distinguish them and may book a foreign rate.",
                                "fail", page)
                else:
                    record_step(results,
                                f"All {len(options)} option(s) carry companyId {cid} — the "
                                f"dropdown is tenant-scoped", "pass", page)

                seen, dupes = set(), []
                for lbl in labels:
                    key = re.sub(r"[^a-z0-9]+", " ", lbl.lower()).strip()
                    if key in seen:
                        dupes.append(lbl)
                    seen.add(key)
                if dupes:
                    record_step(results,
                                f"FAIL - duplicate option label(s) rendered: {dupes}. Identical "
                                f"names are indistinguishable to the user.", "fail", page)
                else:
                    record_step(results, "No duplicate option labels rendered", "pass")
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
    ap = argparse.ArgumentParser(description="Price List dropdown tenant scoping (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
