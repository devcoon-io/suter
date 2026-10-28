"""
Test case: Start date reaches Abacus; lines before the project start are refused before anything is
booked; a valid invoice books each line once (SILO-2327, partly)

SILO-2327: a failed Abacus transfer booked part of the lines and a retry booked them twice. The fix:
(1) a start date change is pushed to Abacus (PUT /api/project carries `abacusStartDateSyncError` when
Abacus refuses it); (2) lines dated before the project start are refused up front: POST /api/billing
answers the error object {status: 400, code: "billingBeforeProjectStart"} (as HTTP 500, like every
createBilling error of this controller), nothing sent, nothing saved; (3) a mid-batch Abacus rejection
deletes the lines already booked.

Steps (SET, super_user):
1. Build a fresh Active Warm Air project with a signed, approved time sheet line (Reto Kaeser) today.
2. (1) Overview edit: start date -> yesterday, Save: no abacusStartDateSyncError, GET /api/project
   startDate = yesterday. Back to today, same checks.
3. (2) Start date -> tomorrow, Save. Invoicing -> Billing -> Preparation -> invoice -> Ok: POST
   /api/billing refused with body status 400 and code billingBeforeProjectStart, the message names the start date and lists the lines; the number
   of billings is unchanged.
4. Start date back to today, Save (no sync error). Invoice again (one invoice, SET staging Abacus):
   200; one Abacus booking per line; no line dated before the start; every (section, priceList,
   startDate, endDate) appears once across the project's billings (the customer's duplicate symptom).

On the old bug step 3 would answer 200 or an Abacus error after booking some lines, and the billing
count or Abacus bookings would grow.
The builder's Time Sheet tab is opened by its URL (?navItem=timeSheet) to avoid a known, unrelated
app race on the tab click (see _direct_time_sheet).
Not covered: (3) the rollback after a mid-batch Abacus rejection (needs a forced Abacus failure; API
unit tests abacusBookingRollback.test.js cover it) and the Abacus "Rapportieren" date in the Abacus UI.
"""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
import tests.invoicing._prep_flow_helpers as prep
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet
from tests.abacus_transfer._abacus_helpers import (
    billings, builder_step, invoice_once, iso_day, open_billing, open_edit, open_overview, project,
    save_edit, set_start_date, sign_in,
)

TENANT = "SET"
PERSON = "'Abacus Test Person'"
test_name = "Start date sync and before-start refusal (SILO-2327)"
test_description = ("Builds an Active SET project with a time sheet, checks the start date sync to Abacus, "
                    "checks that an invoice with lines before the start is refused before booking, then "
                    "invoices once and checks one booking per line and no duplicates.")
test_group = "Abacus Transfer"
test_slug = "silo2327_start_date_sync_and_refusal_set"


def _direct_time_sheet(original):
    """Open the Time Sheet tab by its own URL before the builder clicks it.

    Known app race, not part of SILO-2327 (Q-20261027-3, draft bug in reports/2026-10-27-bug-drafts.md):
    clicking the tab right after the project page loads can crash it ("reading 'locations'") and the
    progress bar stays up. Seen on both first runs of this test. Opening ?navItem=timeSheet directly
    did not hit it in 15 of 15 tries (Largo, 2026-10-27). Only this test's builder call is patched."""
    def opener(page, timeout=30000):
        base = page.url.split("?")[0]
        page.goto(f"{base}?navItem=timeSheet", wait_until="domcontentloaded")
        return original(page, timeout=timeout)
    return opener


def ddmmyyyy(d):
    return d.strftime("%d.%m.%Y")


def ref(v):
    return (v or {}).get("_id") if isinstance(v, dict) else v


def change_start(page, pid, day):
    """Edit + Save the start date; returns (PUT body, stored start day)."""
    open_overview(page, pid)
    open_edit(page)
    set_start_date(page, ddmmyyyy(day))
    body = save_edit(page) or {}
    err = body.get("abacusStartDateSyncError") if isinstance(body, dict) else None
    assert not err, f"PUT /api/project abacusStartDateSyncError: {err}"
    stored = iso_day(project(page, pid).get("startDate"))
    assert stored == day.strftime("%Y-%m-%d"), f"GET /api/project startDate {stored}, expected {day:%Y-%m-%d}"
    return stored


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        created = {"billings": []}
        today = datetime.now().date()
        yesterday, tomorrow = today - timedelta(days=1), today + timedelta(days=1)

        def note_created():
            s.step(f"Left on staging: project {created.get('name')} id {created.get('id')}, Abacus project "
                   f"{created.get('abacusId')}, start date {created.get('start')}, billings "
                   f"{created['billings'] or 'none'}.", "pass")

        try:
            sign_in(s, TENANT)
            s.step("Logged in as super_user, tenant SET (/api/company alias checked)", "pass")
        except Exception as exc:
            s.fail_step("Log in and switch to SET", exc)
            return

        try:
            original = prep.open_time_sheet_tab
            prep.open_time_sheet_tab = _direct_time_sheet(original)
            try:
                built = build_active_project_with_timesheet(page, builder_step(s), project_prefix="QA_2327",
                                                            customer=PERSON, return_ids=True)
            finally:
                prep.open_time_sheet_tab = original
            created.update(built)
            pid = built["id"]
            pj = project(page, pid)
            created["abacusId"] = pj.get("abacusId")
            created["start"] = iso_day(pj.get("startDate"))
            assert pj.get("abacusId"), "no Abacus project"
            assert pj.get("state") == "active", f"project state {pj.get('state')}"
            assert created["start"] == f"{today:%Y-%m-%d}", f"start {created['start']}, expected today"
            s.step(f"Project {built['name']} Active, Abacus project {pj['abacusId']}, start {created['start']}", "pass")
        except Exception as exc:
            s.fail_step("Build an Active project with an approved time sheet", exc)
            if created.get("id"):
                note_created()
            return

        try:
            created["start"] = change_start(page, pid, yesterday)
            s.step(f"Start date -> {ddmmyyyy(yesterday)}: PUT /api/project without abacusStartDateSyncError, "
                   f"stored {created['start']}", "pass")
            created["start"] = change_start(page, pid, today)
            s.step(f"Start date back to {ddmmyyyy(today)}: no abacusStartDateSyncError, stored {created['start']}", "pass")
        except Exception as exc:
            s.fail_step("(1) A start date change is accepted by Abacus", exc)

        refused = False
        try:
            created["start"] = change_start(page, pid, tomorrow)
            open_billing(page, pid)
            prep.commit_preparation_if_present(page)  # first invoice gate; count billings after it
            open_billing(page, pid)
            n0 = len(billings(page, pid))
            status, body, text = invoice_once(page)
            # The billing controller answers every createBilling error as HTTP 500 with the error object
            # JSON-encoded a second time (res.status(500).json(JSON.stringify(err))); the refusal itself
            # carries status 400 and its code inside.
            if isinstance(body, str):
                try:
                    body = json.loads(body)
                except ValueError:
                    body = {}
            body = body if isinstance(body, dict) else {}
            n1 = len(billings(page, pid))
            msg = " ".join(str(body.get("message") or text).split())
            assert status in (400, 500), f"POST /api/billing answered {status}: {text[:400]}"
            assert body.get("code") == "billingBeforeProjectStart" and body.get("status") == 400, \
                f"refusal body status {body.get('status')} code {body.get('code')!r}: {text[:400]}"
            assert ddmmyyyy(tomorrow) in text or f"{tomorrow:%Y-%m-%d}" in text, f"start date not named: {msg[:400]}"
            assert "- " in text, f"no line listed in the refusal: {msg[:400]}"
            assert n1 == n0, f"billings went from {n0} to {n1} although the invoice was refused"
            refused = True
            s.step(f"Start {ddmmyyyy(tomorrow)}, invoice: POST /api/billing HTTP {status}, body status 400 "
                   f"code billingBeforeProjectStart, "
                   f"billings {n0} -> {n1}; message: {msg[:500]}", "pass")
        except Exception as exc:
            s.fail_step("(2) Lines before the project start are refused before anything is booked", exc)

        try:
            created["start"] = change_start(page, pid, today)
            s.step(f"Start date back to {ddmmyyyy(today)}: no abacusStartDateSyncError", "pass")
        except Exception as exc:
            s.fail_step("Restore the start date", exc)
            note_created()
            return

        if not refused:
            s.step("Second invoice not attempted: the refusal check did not pass, so the project state is unclear.", "fail")
            note_created()
            return

        try:
            before = {b.get("_id") for b in billings(page, pid)}
            open_billing(page, pid)
            status, body, text = invoice_once(page)
            assert status == 200, f"POST /api/billing answered {status}: {text[:400]}"
            bills = billings(page, pid)
            new = [b for b in bills if b.get("_id") not in before]
            created["billings"] = [f"{b.get('_id')} abacusIds {b.get('abacusIds')}" for b in bills]
            assert len(new) == 1, f"expected one new billing, found {len(new)}"
            b = new[0]
            recs = b.get("records") or []
            assert recs, "the new billing has no lines"
            assert len(b.get("abacusIds") or []) == len(recs), \
                f"{len(recs)} lines but abacusIds {b.get('abacusIds')}"
            # record.date is already the Abacus day ("YYYY-MM-DD"), the server compares it as text
            early = [(r.get("text"), r.get("date")) for r in recs
                     if r.get("date") and str(r.get("date"))[:10] < created["start"]]
            assert not early, f"lines dated before the start {created['start']}: {early}"
            keys = {}
            for bb in bills:
                for r in bb.get("records") or []:
                    k = (r.get("section"), ref(r.get("priceList")), r.get("startDate"), r.get("endDate"))
                    keys.setdefault(k, []).append(bb.get("_id"))
            dup = {k: v for k, v in keys.items() if len(v) > 1}
            assert not dup, f"lines booked more than once (section, priceList, start, end -> billings): {dup}"
            s.step(f"Invoice: POST /api/billing 200, billing {b.get('_id')} with {len(recs)} line(s) and abacusIds "
                   f"{b.get('abacusIds')}; no line before {created['start']}; no duplicate line across "
                   f"{len(bills)} billing(s)", "pass")
        except Exception as exc:
            s.fail_step("A valid invoice books each line once", exc)

        note_created()
        s.step("Not covered: the rollback after a mid-batch Abacus rejection (needs a forced Abacus failure; "
               "API unit tests cover it) and the Rapportieren date shown in the Abacus UI.", "pass")


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
