"""
Test case: SILO-2242 / SUP-512 — manual invoice change takes effect, including
a manual FULL DELETE (SET)

WHAT THE TICKET ASKS FOR
  A manual change made on the invoice must apply. Roman's comment 48268 adds the
  case that actually broke: "Manual full delete doesn't work", meaning removing
  every position from a section.

THE BUG, AND WHY IT WAS INVISIBLE
  api/app/controllers/billing.js, applyBillingCopy(), before the fix:
      if (priceWork && copy.work?.records?.length) { ...mark applied... }
  and in project-invoice-billing.component.ts:
      getReplacedAmount(replaced, billed) { if (!replaced) return null; ... }

  Both are falsy checks on values where 0 and [] are meaningful:
    · a manual price of 0        -> `!0` is true  -> the change was dropped
    · an emptied section ([])    -> `[].length` is 0, falsy -> never applied
  So a full delete left the billing copy pending FOREVER, and every later
  invoice kept being re-zeroed by it. Nothing errored; the money was just wrong.

  After the fix:
      if (typeof priceWork === 'number' && Array.isArray(copy.work?.records))
      getReplacedAmount(r, billed) { return r === null ? null : r + billed; }
      isSectionReplaced(s) { return !!s?.records && !s.applied; }

WHAT THIS TEST DOES
  Drives the real UI on a postProcessing project: opens the manual change
  dialog, removes every position, approves, saves, and then re-reads the STORED
  billing copy from the API to assert `records` is an EMPTY ARRAY rather than
  absent. An empty array is the precise shape the old code threw away.

GOTCHAS BAKED IN (each of these cost a wrong verdict during investigation)
  1. The manual change control only exists when the project is in state
     'postProcessing' AND the user owns it or holds manualInvoicingChange:
        isManualChangeAvailable = (u._id === project.employee._id
                                   || u.manualInvoicingChange)
                                  && 'postProcessing' === project.state
     On an 'active' project the button is simply absent. That is NOT a defect.
  2. The control is the 'pan_tool' icon (tooltip billing.manualInvoiceChange).
     'switch_access_shortcut_add' is initTemplate() and opens an unrelated
     "Are you sure?" confirm whose Ok closes with FALSE, which the
     filter(Boolean) in initManualChangeDialog() then drops silently.
  3. A row's 'delete' raises its OWN Cancel/Ok confirm STACKED on the change
     dialog. It must be answered with Ok. Leaving it open makes the next click
     land on its backdrop and RESTORES the row, which looks exactly like
     "Approve does nothing on a full delete".
  4. Approve advances the same dialog to a reason step (close/Back/Save).
     Save is what persists. Stopping at Approve saves nothing.
  5. Read the result from the API, not the screen. The screen can show a value
     that was never stored.

SAFETY
  Writes a billing copy on staging, which is reversible. It NEVER completes an
  invoice, so nothing is submitted to Abacus.
"""
import argparse
import json
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.sync_api import sync_playwright

from config.credentials import LOGIN_URL, load_role_credentials
from utils import auth_helper as A
from utils.test_case_id import get_test_case_id

test_name = "SILO-2242 manual invoice change and full delete take effect (SET)"
test_description = (
    "On a postProcessing SET project, opens the manual invoice change dialog, removes every "
    "position, approves and saves, then re-reads the stored billing copy from the API and "
    "asserts the section's records array is stored EMPTY. An empty array is the exact shape "
    "the pre-fix build discarded via `records?.length`, leaving the copy pending forever and "
    "re-zeroing every later invoice.")
test_group = "Invoicing"
test_slug = "silo2242_manual_invoice_change"
TENANT = "SET"

BASE = "https://st.sutertechnologies.com"
PID = "6a779cfa1d83bfb565d5c0b9"          # QA2046B, postProcessing, 15'999.84 billed
SECTION = "Rental Equipment"
COPY_KEY = "equipments"
DIALOG_COMPONENT = "APP-MANUAL-INVOICE-EQUIPMENT-CHANGE-DIALOG"
DATE = "2026-09-01"

ARTIFACT_DIR = Path("docs") / "artifacts" / "silo2242_regression"
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

DIALOG_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open: false};
  return {open: true,
    component: d.firstElementChild ? d.firstElementChild.tagName : '',
    inputs: d.querySelectorAll('input').length,
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
             .filter(Boolean)};
}"""

API_JS = """async ({path}) => {
  const raw = localStorage.getItem('token-staging') || '';
  const r = await fetch(path, {headers: {'Authorization':
      'Bearer ' + raw.replace(/^"|"$/g, '')}});
  const t = await r.text();
  try { return {status: r.status, json: JSON.parse(t)}; }
  catch (e) { return {status: r.status, json: null}; }
}"""


def _slug(v):
    v = re.sub(r"[^a-z0-9]+", "-", (v or "").lower()).strip("-")
    return v or "step"


def record_step(results, name, status, page=None):
    entry = {"step": name, "status": status}
    if page is not None:
        try:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            path = SCREENSHOT_DIR / f"{len(results)+1:02d}-{_slug(name)[:70]}.jpeg"
            page.screenshot(path=str(path), type="jpeg", quality=70)
            entry["screenshot"] = str(path)
        except Exception:  # noqa: BLE001
            pass
    results.append(entry)


def write_results(results, meta=None):
    ok = all(s.get("status") == "pass" for s in results)
    out = {"overall_status": "pass" if ok else "fail", "steps": results}
    if meta:
        out = {**meta, **out}
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(RESULTS_PATH, "w") as f:
        json.dump(out, f, indent=2)


def api(page, path):
    return page.evaluate(API_JS, {"path": path})


def billing_copy_section(page, section):
    r = api(page, f"/api/billingByProject?id={PID}&date={DATE}")
    bt = (r.get("json") or {}).get("billingTemplate") or {}
    return (bt.get("billingCopy") or {}).get(section) or {}


def run(headless=True):
    results = []
    meta = {
        "test_case_id": get_test_case_id(__file__),
        "test_name": test_name,
        "test_description": test_description,
        "test_group": test_group,
        "started_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }
    email, password = load_role_credentials("super_user")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = context.new_page()
        try:
            A.goto_login(page, LOGIN_URL)
            A.fill_credentials(page, email, password)
            A.click_login(page)
            A.assert_url_left_login(page)
            A.assert_logout_visible(page)

            page.locator(A.TENANT_SELECT_TRIGGER).first.click()
            page.wait_for_timeout(1000)
            page.locator(f"mat-option:has-text('{TENANT}')").first.click(force=True)
            page.wait_for_timeout(3000)
            record_step(results, f"Signed in and switched to {TENANT}", "pass")

            proj = api(page, f"/api/project?id={PID}").get("json") or {}
            proj = proj[0] if isinstance(proj, list) else proj
            state = proj.get("state")
            record_step(results,
                        f"Fixture project state is {state!r} - the manual change control "
                        f"only exists in 'postProcessing'",
                        "pass" if state == "postProcessing" else "fail")
            if state != "postProcessing":
                raise RuntimeError(f"fixture is {state}, not postProcessing")

            page.goto(f"{BASE}/projects/kanbanBoard/{PID}",
                      wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(6000)
            page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
            page.wait_for_timeout(6000)
            page.locator(f"*:text-is('{SECTION}')").first.click(force=True)
            page.wait_for_timeout(5000)

            pan = page.locator("button:has(mat-icon:text-is('pan_tool'))").first
            pan.wait_for(state="visible", timeout=10000)
            pan.click(force=True)
            page.wait_for_timeout(5000)

            d = page.evaluate(DIALOG_JS)
            opened = d.get("component") == DIALOG_COMPONENT
            record_step(results,
                        f"pan_tool opened {d.get('component')} with {d.get('inputs')} "
                        f"inputs (the 'switch_access_shortcut_add' icon is initTemplate() "
                        f"and opens an unrelated confirm)",
                        "pass" if opened else "fail", page)

            # SELF-SEEDING. Once a full delete has been saved, the stored copy
            # holds records: [] and the dialog re-opens EMPTY, so a re-run would
            # have nothing to delete. The Equipment dialog carries an 'add'
            # control (the Energy one does not), so seed a position here and the
            # test stays repeatable instead of being one-shot.
            start_inputs = d.get("inputs") or 0
            if start_inputs == 0:
                add = page.locator(
                    "mat-dialog-container button:has(mat-icon:text-is('add'))").first
                if add.count():
                    add.click(force=True)
                    page.wait_for_timeout(3000)
                    for fc, val in (("description", "QA SILO-2242 seeded position"),
                                    ("price", "100"), ("qty", "1")):
                        f = page.locator(
                            f"mat-dialog-container input[formcontrolname='{fc}']").first
                        if f.count():
                            f.fill(val)
                            page.wait_for_timeout(400)
                    start_inputs = page.evaluate(DIALOG_JS).get("inputs") or 0
                record_step(results,
                            f"Section was empty (a previous full delete), so a position "
                            f"was seeded via 'add' to keep the test repeatable: now "
                            f"{start_inputs} inputs",
                            "pass" if start_inputs else "fail", page)
            if start_inputs == 0:
                record_step(results,
                            "No position could be added, so a full delete cannot be "
                            "exercised on this fixture", "fail")
                raise RuntimeError("no rows to delete")

            page.locator("mat-dialog-container button:has(mat-icon:text-is('delete'))"
                         ).first.click(force=True)
            page.wait_for_timeout(2500)

            st = page.evaluate(DIALOG_JS)
            if "Ok" in (st.get("buttons") or []):
                page.locator("mat-dialog-container button:has-text('Ok')").last.click(
                    force=True)
                page.wait_for_timeout(2500)
                st = page.evaluate(DIALOG_JS)
            record_step(results,
                        f"Removed every position: inputs {start_inputs} -> "
                        f"{st.get('inputs')}. The row delete raises its own Cancel/Ok "
                        f"confirm which must be answered or the row is restored",
                        "pass" if st.get("inputs") == 0 else "fail", page)

            page.locator("mat-dialog-container button:has-text('Approve')"
                         ).first.click(force=True)
            page.wait_for_timeout(4000)
            st = page.evaluate(DIALOG_JS)
            advanced = "Save" in (st.get("buttons") or [])
            record_step(results,
                        f"Approve on an EMPTY section advanced to the reason step "
                        f"{st.get('buttons')}",
                        "pass" if advanced else "fail", page)
            if not advanced:
                raise RuntimeError("Approve did not advance on a full delete")

            reason = page.locator(
                "mat-dialog-container textarea, "
                "mat-dialog-container input[formcontrolname='reason']").first
            if reason.count():
                reason.fill("QA SILO-2242 regression: manual full delete")
                page.wait_for_timeout(700)

            page.locator("mat-dialog-container button:has-text('Save')"
                         ).first.click(force=True)
            page.wait_for_timeout(8000)

            after = billing_copy_section(page, COPY_KEY)
            recs = after.get("records")
            empty_array = isinstance(recs, list) and len(recs) == 0
            record_step(results,
                        f"Stored billing copy records = {recs!r}. An EMPTY ARRAY is "
                        f"required: the old `records?.length` reads 0 and drops the "
                        f"change, the fixed `Array.isArray(records)` keeps it",
                        "pass" if empty_array else "fail", page)

        except Exception as exc:  # noqa: BLE001
            record_step(results, f"ERROR: {type(exc).__name__}: {str(exc)[:300]}",
                        "fail", page)
        finally:
            meta["finished_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
            write_results(results, meta)
            context.close()
            browser.close()

    for s in results:
        print(f"[{s['status']:4s}] {s['step']}")
    return all(s["status"] == "pass" for s in results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--headed", action="store_true")
    # run_suite.py drives every test with the same contract: --headless, and
    # --record-video when recording. This file predates being wired into a
    # suite and only understood --headed, so the runner's --headless made it
    # exit 2 on "unrecognized arguments" before a single assertion ran. Accept
    # both spellings; --headed still wins so a human debugging session behaves
    # as before.
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--record-video", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if run(headless=not a.headed) else 1)
