"""
Test case: each price-list flag gates only its own picker (SET)

SILO-2039's whole premise: "If the position is selected, it can also be selected in the equipment
list; if not, then it cannot. **By default, it should not be possible.**" Three flags, three
screens:

    timeSheetWork        -> Time Sheet > add record        > `priceList`
    materialListWork     -> Material List > delivery       > `staticWork`
    additionalServiceWork-> Invoicing > Additional Services > `priceList`

The existing `test_pricelist_flags_gate_pickers_set` covers the Time Sheet leg only, because the
other two pickers were long believed unreachable — they are not opened by an add button and do not
live behind a `?navItem=` key. They are: the Material List picker opens from the **delivery
(local_shipping) action** and is named `staticWork`; the Additional Services picker is behind the
Invoicing tab's Additional Services sub-nav.

Two things are asserted per screen:
  1. a position flagged for that screen IS offered there;
  2. a position NOT flagged for that screen is NOT offered there — the half that actually protects
     the "default: not possible" requirement, and the half a picker that ignores its flag fails.

Read-only with respect to the price list: flags are read, never written. Runs against a project
this test creates, so the picker contents reflect the deployed build (gotcha 7).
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

test_name = "Each price-list flag gates only its own picker (SET)"
test_description = ("Every price-list position carries three independent opt-in flags. This checks "
                    "all three pickers - Time Sheet, Material List delivery and Additional "
                    "Services - offer exactly the positions flagged for them, and in particular "
                    "that an unflagged position is NOT offered, which is the 'by default it should "
                    "not be possible' half of SILO-2039.")
test_group = "Price List Selection"
test_slug = "pricelist_flags_gate_all_pickers_set"
TENANT = "SET"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

# (flag, human name, opener, dropdown formcontrolname)
SCREENS = [
    ("timeSheetWork", "Time Sheet",
     lambda page, proj: H.open_timesheet_dialog(page, proj), "priceList"),
    ("materialListWork", "Material List delivery",
     lambda page, proj: H.open_equipment_list_picker(page, proj), "staticWork"),
    ("additionalServiceWork", "Additional Services",
     lambda page, proj: H.open_additional_service_picker(page, proj), "priceList"),
]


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


def offered(item, labels):
    """True when `item` is one of the rendered dropdown `labels` (de/en/fr tolerant)."""
    d = item.get("description") if isinstance(item.get("description"), dict) else {}
    names = [v for v in (d.get("de"), d.get("en"), d.get("fr")) if v] or [H.txt(item.get("description"))]
    return any(H.matches_label(n, lbl) or H.matches_label(lbl, n)
               for n in names for lbl in labels)


def offered_by_condition(item, conditions):
    """True when the position appears in the project's offer, matched on its invoice text.

    Conditions rows render `invoiceText`, the pickers render `description`, so this has to compare
    against a different field than `offered` does.
    """
    inv = item.get("invoiceText") if isinstance(item.get("invoiceText"), dict) else {}
    desc = item.get("description") if isinstance(item.get("description"), dict) else {}
    names = [v for v in (*inv.values(), *desc.values()) if v]
    return any(H.matches_label(n, c) or H.matches_label(c, n)
               for n in names for c in conditions)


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

            positions = H.capture_price_lists(page)
            counts = {f: sum(1 for i in positions if i.get(f)) for f, _, _, _ in SCREENS}
            record_step(results,
                        f"Read {len(positions)} {TENANT} price-list positions; flagged: {counts}",
                        "pass")

            project, pname = H.build_fresh_project(page, prefix="Test_PLGate")
            if not project:
                raise RuntimeError("could not build a project to test against")
            record_step(results,
                        f"Built a NEW project {pname} and drove it to Active (gotcha 7)",
                        "pass", page)

            # The Material List picker is deliberately scoped to what the OFFER agreed (#47693), so
            # a position reaching it via the offer is not a flag leak. Read the offer first.
            conditions = H.condition_descriptions(page, project)
            record_step(results,
                        f"Project offer (Invoicing > Conditions) agreed {len(conditions)} "
                        f"position(s): {conditions[:10]}", "pass", page)

            for flag, screen, opener, fc in SCREENS:
                flagged = [i for i in positions if i.get(flag)]
                unflagged = [i for i in positions if not i.get(flag)]
                if not opener(page, project):
                    record_step(results,
                                f"{screen}: could not open the picker, so the {flag} flag could not "
                                f"be assessed on this screen.", "fail", page)
                    continue
                labels = H.options_of(page, fc) or []
                H.close_dialog(page)
                record_step(results,
                            f"{screen}: picker offers {labels}", "pass", page)

                missing = [H.describe(i) for i in flagged if not offered(i, labels)]
                if flagged and missing:
                    record_step(results,
                                f"FAIL - {screen}: position(s) flagged `{flag}` are NOT offered: "
                                f"{missing}. Ticking the box must make the position selectable.",
                                "fail")
                elif flagged:
                    record_step(results,
                                f"{screen}: all {len(flagged)} position(s) flagged `{flag}` are "
                                f"offered", "pass")
                else:
                    record_step(results,
                                f"{screen}: SKIP - no {TENANT} position carries `{flag}`, so the "
                                f"positive half is untested. Tick one and re-run.", "fail")

                # `None` is the picker's own empty choice, not a position.
                real = [l for l in labels if l.lower() not in ("none", "keine", "aucun")]
                via_offer, leaked = [], []
                for i in unflagged:
                    if not offered(i, real):
                        continue
                    (via_offer if offered_by_condition(i, conditions) else leaked).append(
                        H.describe(i))
                if leaked:
                    record_step(results,
                                f"FAIL - {screen}: position(s) with neither the `{flag}` flag nor a "
                                f"place in this project's offer are offered anyway: {leaked}. "
                                f"SILO-2039 requires that such a position cannot be selected here "
                                f"('by default it should not be possible').", "fail")
                else:
                    note = (f" ({len(via_offer)} unflagged position(s) are offered because the "
                            f"project's offer agreed them, which #47693 asks for: {via_offer})"
                            if via_offer else "")
                    record_step(results,
                                f"{screen}: no unflagged position leaks into the picker{note}",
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
    ap = argparse.ArgumentParser(description="Price-list flags gate all three pickers (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
