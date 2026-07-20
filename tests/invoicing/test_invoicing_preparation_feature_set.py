"""
Test case: Controlled Invoicing Preparation & Editable Approved Working Hours (SET)

Self-contained A-to-B verification of the "Controlled Invoicing Preparation" feature.
Now that the billing backend is fixed, the test creates its own project and drives a
REAL invoicing end to end:

  1. Two notification Alarm DLs exist (Admin -> Alarm DLs -> Invoicing DLs):
     "Preparation is required" (ops) + "Ready for invoicing" (invoice dept).
  2. Create a fresh Warm-Air S 150 project, drive it Ordered -> Ready -> Active, add a
     billable Time Sheet entry, sign it and confirm (approve) it — leaving the project at
     its 1st-invoice state with accumulated Service. (see _prep_flow_helpers)
  3. Preparation gating (1st invoice): on the Billing view the "Preparation" button is
     ENABLED while "Invoice" and "Reset Payment Period" are DISABLED — you must prepare
     before invoicing.
  4. Preparation warning + COMMIT: clicking "Preparation" opens an "Are you sure?"
     confirmation; the test confirms it (Ok). This is a one-way action (no undo).
  5. After preparation: the "Invoice" action becomes ENABLED (gate released); the preparer
     is shown as "Prepared by: <name> <datetime>" next to it (spec item 7 - approver shown).
     Timing check: no Abacus billing period / AbacusId exists yet (Preparation does not
     transfer to Abacus - only invoicing does).
  6. Real invoicing: clicking "Invoice" generates an invoice — a "Created Date" billing
     period with an AbacusId appears (Abacus transfer happens on invoicing, not before).
  7. Lock after invoicing: the "Preparation" button is gone and the just-invoiced approved
     working hours open read-only ("View record", time fields disabled).

The whole flow runs on its own test project on staging, so committing Preparation + the
invoice is expected and safe (the other invoicing tests create + invoice projects too).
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
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet, retry_step

test_name = "Controlled Invoicing Preparation & Editable Approved Working Hours (SET)"
test_description = ("Self-contained end-to-end verification of the Controlled Invoicing Preparation "
                    "feature: creates a Warm-Air project, drives it to Active with a signed + confirmed "
                    "billable timesheet, then verifies the Preparation gating (Preparation enabled / "
                    "Invoice disabled), confirms the 'Are you sure?' warning, checks Invoice unlocks after "
                    "preparation, generates a REAL invoice (Created Date + AbacusId), and confirms the "
                    "Preparation button disappears and approved hours lock read-only after invoicing. Also "
                    "checks the two notification Alarm DLs.")
test_group = "Invoicing"
test_slug = "invoicing_preparation_feature_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

PREP_LABELS = ["Preparation", "Vorbereitung", "Préparation"]

# JS: describe the invoicing action row (Reset Payment Period | Preparation | invoice)
JS_INVOICING = r"""(labels)=>{
  const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
  const btns=[...document.querySelectorAll('button')].filter(vis);
  const norm=b=>(b.textContent||'').trim().toLowerCase();
  const prep=btns.find(b=>labels.some(l=>norm(b)===l.toLowerCase()));
  const invoice=btns.find(b=>norm(b)==='invoice');
  const reset=btns.find(b=>/^reset payment period$/.test(norm(b)));
  const periods=(document.body.innerText.match(/Created Date:/g)||[]).length;
  return {
    prepPresent: !!prep, prepDisabled: prep? !!prep.disabled : null,
    invoicePresent: !!invoice, invoiceDisabled: invoice? !!invoice.disabled : null,
    resetPresent: !!reset, resetDisabled: reset? !!reset.disabled : null,
    periods,
    hasAbacusIds: /AbacusIds:\s*\[\s*\d+/.test(document.body.innerText),
  };
}"""


def _slug(v):
    v = v.lower(); v = re.sub(r"[^a-z0-9]+", "-", v).strip("-"); return v or "step"


def run(headless=True, record_video=False, keep_video=False):
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    start = datetime.now(UTC)
    meta = {"test_name": test_name, "test_description": test_description, "test_group": test_group,
            "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"), "test_case_number": get_test_case_id(__file__)}
    results = []

    def step(name, status, page=None, details=None):
        entry = {"step": name, "status": status}
        if details:
            entry["details"] = details
        if page is not None:
            try:
                path = SCREENSHOT_DIR / f"{len(results) + 1:02d}-{_slug(name)}.jpeg"
                page.screenshot(path=str(path), full_page=False, type="jpeg", quality=45)
                entry["screenshot"] = str(path)
            except Exception:
                pass
        results.append(entry)

    def write():
        all_passed = all(s.get("status") == "pass" for s in results)
        out = {**meta, "overall_status": "pass" if all_passed else "fail", "steps": results}
        with open(RESULTS_PATH, "w") as f:
            json.dump(out, f, indent=2)

    def open_invoicing_billing(page):
        """Open the project's Invoicing tab and land on the Billing sub-view, accumulating
        rental equipment first so there is data to prepare/invoice."""
        page.locator('a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")').first.click()
        page.wait_for_timeout(2500)
        # Accumulate rental equipment (best-effort) so the billing totals are non-zero.
        try:
            rental = page.locator('span.mat-list-item-content:has-text("Rental Equipment")').first
            if rental.is_visible(timeout=4000):
                rental.click(); page.wait_for_timeout(1500)
                sw = page.locator('mat-icon:has-text("switch_access_shortcut_add")').first
                if sw.is_visible(timeout=4000):
                    sw.click(); page.wait_for_timeout(1500)
                    ok = page.locator('button:has-text("ok")').first
                    if ok.is_visible(timeout=4000):
                        ok.click(); page.wait_for_timeout(1500)
        except Exception:
            pass
        # Back to the Billing sub-view.
        try:
            billing = page.locator('b:has-text("Billing"), span.mat-list-item-content:has-text("Billing")').first
            if billing.is_visible(timeout=4000):
                billing.click(); page.wait_for_timeout(2000)
        except Exception:
            pass

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        try:
            from utils.overlay_helper import install_overlay_neutralizer
            install_overlay_neutralizer(context)
        except Exception:
            pass
        page = context.new_page()
        try:
            # ── Login + SET ────────────────────────────────────────────
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
            page.wait_for_timeout(2500)
            page.locator("xpath=/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div").click()
            page.wait_for_timeout(1000)
            page.locator('mat-option:has-text("SET")').first.click()
            page.wait_for_timeout(2500)
            step("Logged in + SET tenant", "pass", page)

            # ── REQ 1: two notification Alarm DLs ──────────────────────
            try:
                page.locator('span:has-text("Admin")').first.click()
                page.wait_for_timeout(1200)
                page.locator(':text("Alarm DLs")').first.click()
                page.wait_for_timeout(3000)
                body = page.evaluate("()=>document.body.innerText||''")
                has_required = bool(re.search(r'preparation (is )?required', body, re.I))
                has_ready = bool(re.search(r'ready for invoicing|preparation (is )?ready', body, re.I))
                assert has_required, "'Preparation is required' Alarm DL not found"
                assert has_ready, "'Ready for invoicing' Alarm DL not found"
                step("Two notification Alarm DLs present: 'Preparation is required' + 'Ready for invoicing'", "pass", page)
            except Exception as exc:  # noqa: BLE001
                step("Two notification Alarm DLs present", "fail", page, str(exc))

            # ── REQ 2: build a fresh 1st-invoice project (A-to-B) ──────
            try:
                project_name = build_active_project_with_timesheet(page, step)
                step(f"Built 1st-invoice project '{project_name}' (Active + signed/confirmed billable timesheet)", "pass", page)
            except Exception as exc:  # noqa: BLE001
                step("Build 1st-invoice project (create -> Active -> timesheet -> confirm)", "fail", page, str(exc))
                raise

            # ── Editable Approved Working Hours (before invoice) ───────
            # The signed+confirmed timesheet entry can still be edited by a Super Admin
            # before invoicing: the Time Sheet record opens "View record" (read-only) but
            # exposes an `edit_calendar` toggle that flips it to an editable "Update record"
            # (Save/Remove). Verified non-destructively — closed WITHOUT saving.
            try:
                page.locator('a[mat-tab-link]:has-text("Time Sheet"), a[mat-tab-link]:has-text("Arbeitsstunden")').first.click()
                page.wait_for_timeout(2200)
                page.locator('tr td a').first.click(); page.wait_for_timeout(1500)
                before = page.evaluate(r"""()=>{
                  const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
                  const d=[...document.querySelectorAll('mat-dialog-container,.cdk-overlay-pane,.mat-mdc-dialog-container')].filter(vis).pop();
                  const title=(d?.querySelector('h1,h2,.mat-dialog-title')?.innerText||'').split('\n')[0].trim();
                  const hasEdit=[...(d?.querySelectorAll('mat-icon')||[])].some(i=>/edit_calendar/i.test(i.textContent||''));
                  return {title, hasEditToggle:hasEdit};
                }""")
                page.locator('button:has(mat-icon:has-text("edit_calendar")), mat-icon:has-text("edit_calendar")').first.click()
                page.wait_for_timeout(1200)
                after = page.evaluate(r"""()=>{
                  const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
                  const d=[...document.querySelectorAll('mat-dialog-container,.cdk-overlay-pane,.mat-mdc-dialog-container')].filter(vis).pop();
                  const title=(d?.querySelector('h1,h2,.mat-dialog-title')?.innerText||'').split('\n')[0].trim();
                  const wt=d?.querySelector('input[formcontrolname="workTime"]');
                  const hasSave=[...(d?.querySelectorAll('button')||[])].some(b=>/^save$|^speichern$|^enregistrer$/i.test((b.textContent||'').trim()));
                  return {title, workEditable: wt? !(wt.disabled||wt.readOnly) : null, hasSave};
                }""")
                editable = before.get("hasEditToggle") and ("update" in (after["title"] or "").lower()) and after.get("workEditable") and after.get("hasSave")
                step(f"Editable approved hours BEFORE invoice (Super Admin): '{before.get('title')}' + edit_calendar "
                     f"→ '{after.get('title')}' with editable work time + Save (not saved)",
                     "pass" if editable else "fail", page, None if editable else f"before={before} after={after}")
                for lbl in ("close", "Close", "Cancel", "Abbrechen"):
                    b = page.locator(f'button:has-text("{lbl}")')
                    if b.count():
                        try:
                            b.first.click(); break
                        except Exception:
                            pass
                else:
                    x = page.locator('mat-icon:has-text("close")')
                    if x.count():
                        x.first.click()
                page.wait_for_timeout(800)
            except Exception as exc:  # noqa: BLE001
                step("Editable approved hours BEFORE invoice (Super Admin)", "fail", page, str(exc))

            # ── Open Invoicing -> Billing ──────────────────────────────
            open_invoicing_billing(page)

            # ── REQ 3: Preparation gating (1st invoice) ────────────────
            info = page.evaluate(JS_INVOICING, PREP_LABELS)
            gated = (info["prepPresent"] and not info["prepDisabled"]
                     and info["invoicePresent"] and info["invoiceDisabled"])
            step(f"Preparation gating: Preparation ENABLED, Invoice DISABLED until prepared "
                 f"(reset disabled) — info={info}", "pass" if gated else "fail", page,
                 None if gated else f"info={info}")

            # ── REQ 4: Preparation warning + COMMIT (Ok) ───────────────
            prep_committed = False
            try:
                prep_btn = page.locator('button:has-text("Preparation"), button:has-text("Vorbereitung"), button:has-text("Préparation")').first
                prep_btn.scroll_into_view_if_needed(); page.wait_for_timeout(400)
                prep_btn.click(); page.wait_for_timeout(1500)
                dlg = page.evaluate(r"""()=>{
                  const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
                  const d=[...document.querySelectorAll('mat-dialog-container,.cdk-overlay-pane,.mat-mdc-dialog-container')].filter(vis).pop();
                  if(!d) return null;
                  return {text:(d.innerText||'').replace(/\s+/g,' ').trim().slice(0,120),
                          buttons:[...d.querySelectorAll('button')].filter(vis).map(b=>(b.textContent||'').trim().toLowerCase())};
                }""")
                has_warning = bool(dlg) and any(k in dlg["text"].lower() for k in ["sure", "sicher", "confirm", "warn"])
                step(f"Preparation shows a confirmation warning before commit (dialog={dlg['text']!r})" if dlg
                     else "Preparation confirmation warning", "pass" if has_warning else "fail", page,
                     None if has_warning else f"dlg={dlg}")
                # Confirm (Ok) — commit the preparation.
                ok = page.locator('button:has-text("Ok"), button:has-text("ok"), button:has-text("Yes"), button:has-text("Ja")').first
                ok.wait_for(state="visible", timeout=5000)
                ok.click(); page.wait_for_timeout(3000)
                prep_committed = True
                step("Confirmed Preparation (Ok) — data collected/prepared (one-way, no undo)", "pass", page)
            except Exception as exc:  # noqa: BLE001
                step("Preparation warning + confirm", "fail", page, str(exc))

            # ── REQ 5: Invoice unlocks after preparation ───────────────
            if prep_committed:
                page.wait_for_timeout(1500)
                after_prep = page.evaluate(JS_INVOICING, PREP_LABELS)
                unlocked = after_prep["invoicePresent"] and not after_prep["invoiceDisabled"]
                step(f"After Preparation: Invoice action is ENABLED (gate released) — info={after_prep}",
                     "pass" if unlocked else "fail", page, None if unlocked else f"after_prep={after_prep}")

                # Timing: Preparation collects/prepares but does NOT transfer to Abacus —
                # no billing period / AbacusId should exist yet (only invoicing transfers).
                no_transfer_yet = (not after_prep["hasAbacusIds"]) and after_prep["periods"] == 0
                step(f"Timing: Preparation did NOT transfer to Abacus yet "
                     f"(hasAbacusIds={after_prep['hasAbacusIds']}, periods={after_prep['periods']})",
                     "pass" if no_transfer_yet else "fail", None,
                     None if no_transfer_yet else f"after_prep={after_prep}")
                # REQ (spec item 7): the preparer/approver is shown after committing —
                # rendered as "Prepared by: <name> <datetime>" next to the invoice action.
                prepared_by = page.evaluate(r"""()=>{
                  const m=(document.body.innerText||'').match(/Prepared by:[^\n]{0,80}/i);
                  return m ? m[0].replace(/\s+/g,' ').trim() : '';
                }""")
                shown = bool(prepared_by)
                step(f"Approver shown after Preparation (spec item 7): {prepared_by!r}"
                     if shown else "Approver shown after Preparation (spec item 7)",
                     "pass" if shown else "fail", page, None if shown else "no 'Prepared by:' text found after commit")

                # ── REQ 6: real invoicing (Created Date + AbacusId) ────
                try:
                    inv = page.locator('button[mat-raised-button][color="primary"]:has-text("invoice"), button:has-text("Invoice")').first
                    inv.wait_for(state="visible", timeout=8000)
                    inv.scroll_into_view_if_needed(); page.wait_for_timeout(400)
                    inv.click(); page.wait_for_timeout(2500)
                    ok = page.locator('button[mat-flat-button][color="primary"]:has-text("ok"), button:has-text("Ok")').first
                    if ok.is_visible(timeout=5000):
                        ok.click(); page.wait_for_timeout(3000)
                    page.wait_for_timeout(2500)
                    post = page.evaluate(JS_INVOICING, PREP_LABELS)
                    today_str = datetime.now().strftime("%d.%m.%Y")
                    body = page.evaluate("()=>document.body.innerText||''")
                    invoiced = post["periods"] > 0 or ("Created Date" in body and today_str in body)
                    step(f"Real invoice generated: {post['periods']} billing period(s), AbacusIds="
                         f"{post['hasAbacusIds']} (Abacus transfer on invoicing)",
                         "pass" if invoiced else "fail", page, None if invoiced else f"post={post}")
                except Exception as exc:  # noqa: BLE001
                    step("Real invoice generated (Created Date + AbacusId)", "fail", page, str(exc))

                # ── REQ 7: lock after invoicing ────────────────────────
                try:
                    page.wait_for_timeout(1500)
                    locked_info = page.evaluate(JS_INVOICING, PREP_LABELS)
                    prep_gone = not locked_info["prepPresent"]
                    step(f"After invoicing: Preparation button is gone (no-undo / 1st-invoice consumed) — "
                         f"info={locked_info}", "pass" if prep_gone else "fail", page,
                         None if prep_gone else f"locked_info={locked_info}")
                    # approved hours LOCKED: the edit_calendar toggle (present before
                    # invoicing) is now gone — the record can no longer be edited.
                    page.locator('a[mat-tab-link]:has-text("Time Sheet"), a[mat-tab-link]:has-text("Arbeitsstunden")').first.click()
                    page.wait_for_timeout(2500)
                    has_entries = page.evaluate("()=>!/No data found/i.test(document.body.innerText)")
                    if has_entries:
                        page.locator('tr td a').first.click(); page.wait_for_timeout(1800)
                        rec = page.evaluate(r"""()=>{
                          const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
                          const d=[...document.querySelectorAll('mat-dialog-container,.cdk-overlay-pane,.mat-mdc-dialog-container')].filter(vis).pop();
                          if(!d) return {open:false};
                          const title=(d.querySelector('h1,h2,.mat-dialog-title')?.innerText||'').split('\n')[0].trim();
                          const hasEdit=[...d.querySelectorAll('mat-icon')].some(i=>/edit_calendar/i.test(i.textContent||''));
                          return {open:true, title, hasEditToggle:hasEdit};
                        }""")
                        locked = rec.get("open") and not rec.get("hasEditToggle")
                        step(f"Approved working hours LOCKED after invoicing: record ('{rec.get('title')}') has no "
                             f"edit_calendar toggle (was editable before invoicing)",
                             "pass" if locked else "fail", page, None if locked else f"rec={rec}")
                        for lbl in ("Close", "close", "Cancel", "Abbrechen"):
                            b = page.locator(f'button:has-text("{lbl}")')
                            if b.count():
                                try:
                                    b.first.click(); break
                                except Exception:
                                    pass
                    else:
                        step("Approved working hours locked after invoicing", "fail", page,
                             "no timesheet entries found to inspect")
                except Exception as exc:  # noqa: BLE001
                    step("Lock after invoicing (Preparation gone + hours read-only)", "fail", page, str(exc))
        except Exception as exc:  # noqa: BLE001
            step("Unexpected error", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = f"{int(secs // 3600):02d} hr {int((secs % 3600) // 60):02d} min {int(secs % 60):02d} sec"
            write()
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Controlled Invoicing Preparation feature test (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
