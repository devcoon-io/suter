"""
Test case: Profit Center is offered in every phase transition up to Active (E4R)

SILO-2179 / SUP-449: the Profit Center must be changeable **until phase READY**. Simon confirmed in
SUP-449 that "Ready" is included, so the control has to appear in every forward transition:

    Offered -> Ordered   (Angebote -> AVOR)
    Ordered -> Ready     (AVOR -> Bereit)
    Ready   -> Active

The Profit Center lives inside the phase-transition **Checklist** dialog — NOT the project edit form
and NOT the Proposal tab. Roman's comment 47801 reported it missing on Ordered -> Ready; this test is
the regression guard for that, and it checks all three transitions rather than only the reported one.

Runs GROUND UP: it creates its own project through the proposal wizard, so it never depends on
pre-existing board data (which on staging is archived/recycled constantly). For each transition it
opens the checklist, asserts the Profit Center select is present, records its options, then completes
the transition and verifies the project really advanced.

The second point of comment 47801 (changing the Profit Center clears "Proposal Unit") is deliberately
NOT asserted — Roman confirmed on 28.07.2026 that it does not matter for this ticket.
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
from utils.data_gaps import TenantDataGap
from tests.project_lifecycle import _profit_center_helpers as PC

TENANT = "E4R"
APPLICATION = "Dehumidification"
DEVICE = "S 150"

test_name = f"Profit Center offered in every phase transition ({TENANT})"
test_description = ("SILO-2179: the Profit Center must be changeable until phase Ready. Creates its "
                    "own project, then for Offered->Ordered, Ordered->Ready and Ready->Active opens "
                    "the transition Checklist and asserts the Profit Center select is offered "
                    "(recording its options), completing each transition in turn.")
test_group = "Project Lifecycle"
test_slug = f"profit_center_transitions_{TENANT.lower()}"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

TRANSITIONS = [("Offered", "Ordered"), ("Ordered", "Ready"), ("Ready", "Active")]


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
            page.screenshot(path=str(path), full_page=False, type="jpeg", quality=50)
            entry["screenshot"] = str(path)
        except Exception:  # noqa: BLE001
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

            project = PC.create_offer_project(page, prefix="Test_PC",
                                              application=APPLICATION, device_name=DEVICE)
            project_url = page.url.split("?")[0]
            record_step(results, f"Created project {project} from scratch (ground-up, no reliance "
                                 f"on existing board data)", "pass", page)

            PC.set_invoice_issuer(page)
            record_step(results, "Set the invoice issuer (required before leaving Offered)", "pass")

            missing = []
            checked = []
            for frm, to in TRANSITIONS:
                phase = PC.current_phase(page)
                if phase and phase != frm:
                    record_step(results,
                                f"{frm} -> {to}: SKIPPED - the project is in '{phase}', not '{frm}', "
                                f"so this transition could not be reached.", "fail", page)
                    missing.append(f"{frm}->{to} (unreachable)")
                    continue

                if not PC.open_transition(page, to):
                    record_step(results,
                                f"FAIL - {frm} -> {to}: no transition Checklist dialog opened, so the "
                                f"Profit Center cannot be offered there.", "fail", page)
                    missing.append(f"{frm}->{to}")
                    continue

                checklist = PC.read_checklist(page)
                present, value = PC.profit_center_in_checklist(checklist)
                labels = [s["label"] for s in (checklist or {}).get("selects", [])]
                if present:
                    checked.append(f"{frm}->{to}")
                    options = PC.profit_center_options(page)
                    record_step(results,
                                f"{frm} -> {to}: Profit Center IS offered (current {value!r}, "
                                f"options {options}); checklist selects: {labels}", "pass", page)
                else:
                    record_step(results,
                                f"FAIL - {frm} -> {to}: the Checklist does NOT offer a Profit Center. "
                                f"SILO-2179 requires it up to and including Ready. Checklist selects: "
                                f"{labels or 'none'}", "fail", page)
                    missing.append(f"{frm}->{to}")

                PC.complete_transition(page, to, tenant=TENANT)
                PC.reopen(page, project_url)          # the app returns to the board after a transition
                now = PC.current_phase(page)
                if now == to:
                    record_step(results, f"Project advanced {frm} -> {to}", "pass", page)
                else:
                    record_step(results,
                                f"{frm} -> {to}: the transition did not complete (project is in "
                                f"{now!r}); later transitions cannot be checked on this run.",
                                "fail", page)
                    break

            if missing or len(checked) < len(TRANSITIONS):
                unreached = [f"{a}->{b}" for a, b in TRANSITIONS
                             if f"{a}->{b}" not in checked and f"{a}->{b}" not in missing]
                record_step(results,
                            f"SUMMARY - {len(checked)}/{len(TRANSITIONS)} transitions verified "
                            f"{checked}; Profit Center MISSING in {missing or 'none'}; not reached "
                            f"{unreached or 'none'} (a transition the project could not complete is a "
                            f"data prerequisite, e.g. Ready needs an assigned device - not a "
                            f"Profit Center defect)", "fail")
            else:
                record_step(results,
                            "SUMMARY - the Profit Center is offered in every transition up to Active",
                            "pass")
        except TenantDataGap as gap:
            record_step(results, f"{TENANT}: SKIP - {gap} (tenant-data gap, not a UI defect)", "pass", page)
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
    ap = argparse.ArgumentParser(description=f"Profit Center transitions ({TENANT})")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
