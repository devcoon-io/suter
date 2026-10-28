"""
Test case: Key User and BL Betrieb correct or delete delivery notes until the transport is invoiced (SILO-2332)

SILO-2332: roles 1, 2, 3 (Key User) and 7 (Head of Operations / BL Betrieb) see the delete button and
the API lets them delete; other roles get 403 "Your role is not allowed to delete a delivery or
return.". After approval the transport (price list, count, Billable) stays editable until it is
invoiced; then only the billing date can change, delete is disabled and the API answers 409.

Steps (SET):
1. super_user builds a fresh Warm Air project to Active and makes five approved deliveries, each with
   1 QA peripheral and billable transport "Transport costs for heating, silo" x 2 (the first also has
   the project's heater and silo).
2. key_user: corrects delivery B (count 2 -> 1, Save posts /api/materialListUpdate 200, read back
   countToPay 1) and deletes delivery C (row delete + Ok: DELETE 200, the log is gone).
3. head_of_operations: same on deliveries D and E.
4. super_user invoices the project once (the transport of A, B, D is billed): A, B, D read back
   isInvoiced.
5. Per role (super_user, key_user, head_of_operations) on delivery A: delete button disabled; API
   DELETE 409 "Cannot delete a delivery or return that has already been invoiced."; approved edit
   mode has only Billing date enabled; POST /api/materialListUpdate with another countToPay answers
   200 and the stored count stays the same.
6. sales and project_lead: no delete button; API DELETE 403 (the role check comes before the
   invoiced check, so this is the role rule).

On the old bug (before d668ec87e / 37e7f266e) step 2 found no delete button for key_user and the API
answered 403.

Not tested on purpose: a delivery whose rental was invoiced but whose transport is not billable.
Largo found the lock is checked against the delivery's transport (isInvoiced), not the rental, so
such a delivery stays deletable; Roman has not decided which rule is correct. This test keeps the
transport billable so it asserts only the agreed rule.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
from utils import delivery_flow as D
from tests.delivery_notes._delivery_notes_helpers import (
    TRANSPORT, build_project, close_dialog, delete_row_ui, invoice_once, open_row_dialog, qa_peripheral_stock,
    row_delete_state, save_approved_edit, sign_in, start_approved_edit, transport_controls_state, update_api,
)

TENANT = "SET"
INVOICED_MSG = "Cannot delete a delivery or return that has already been invoiced."
ROLE_MSG = "Your role is not allowed to delete a delivery or return."
test_name = "Key User and BL Betrieb correct or delete deliveries until invoiced (SILO-2332)"
test_description = ("Five approved SET deliveries with billable transport; key_user and head_of_operations each "
                    "correct one and delete one, super_user invoices once, then every role is locked out; sales "
                    "and project_lead never get delete.")
test_group = "Delivery Notes"
test_slug = "silo2332_correct_delete_delivery_until_invoiced"


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        left = {"billing": None}
        start = date.today() - timedelta(days=12)
        days = {k: date.today() - timedelta(days=n) for k, n in zip("ABCDE", (10, 9, 8, 7, 6))}
        logs = {}

        def note_left():
            b = left.get("billing") or {}
            s.step(f"Left on staging: project {left.get('name')} id {left.get('id')} with deliveries "
                   f"{', '.join(f'{k} {v}' for k, v in logs.items())} (C and E deleted when their steps passed); "
                   f"billing {b.get('_id')} abacusIds {b.get('abacusIds')}.", "pass")

        try:
            sign_in(s, TENANT)
            built = build_project(s, "QA_2332", start)
            left.update(built)
            pid = built["id"]
            s.step(f"super_user: project {built['name']} ({pid}) Active, start {start:%d.%m.%Y}", "pass")
        except Exception as exc:
            s.fail_step("super_user: log in and build a fresh Active project", exc)
            if left.get("id"):
                note_left()
            return

        try:
            for key, day in days.items():
                stock = qa_peripheral_stock(page)
                log = D.deliver_and_approve(page, pid, on_date=day, peripherals=[(stock, 1)],
                                            transport=(TRANSPORT, 2, True))
                logs[key] = log["_id"]
                assert log.get("countToPay") == 2 and log.get("billable"), \
                    f"delivery {key}: countToPay {log.get('countToPay')}, billable {log.get('billable')}"
            s.step("Five approved deliveries " + ", ".join(f"{k} {d:%d.%m}" for k, d in days.items())
                   + f" with billable transport {TRANSPORT!r} x 2 and 1 QA peripheral each", "pass")
        except Exception as exc:
            s.fail_step("Create and approve five deliveries with billable transport", exc)
            note_left()
            return

        # ── correct and delete before invoicing ──
        for role, fix, drop in (("key_user", "B", "C"), ("head_of_operations", "D", "E")):
            try:
                sign_in(s, TENANT, role, first=False)
                dialog = open_row_dialog(page, pid, days[fix])
                start_approved_edit(dialog)
                state = transport_controls_state(dialog)
                assert all(state.values()), f"approved edit controls before invoicing: {state}"
                cnt = dialog.locator('input[formcontrolname="countToPay"]').first
                cnt.fill("1")
                cnt.press("Tab")
                status = save_approved_edit(page, dialog)
                assert status == 200, f"POST /api/materialListUpdate answered {status}"
                stored = D.log_by_id(page, pid, logs[fix])
                assert stored and stored.get("countToPay") == 1, f"countToPay read back {stored and stored.get('countToPay')}"
                assert stored.get("approval") == "approved", stored.get("approval")
                s.step(f"{role}: corrected delivery {fix} transport 2 -> 1 (all transport fields editable), "
                       f"/api/materialListUpdate 200, read back countToPay 1", "pass")
            except Exception as exc:
                s.fail_step(f"{role}: correct delivery {fix} before invoicing", exc)
            try:
                assert row_delete_state(page, pid, days[drop]) == "enabled", "the delete button is not enabled"
                status = delete_row_ui(page, pid, days[drop])
                assert status == 200, f"DELETE answered {status}"
                assert not D.log_by_id(page, pid, logs[drop]), "the log is still in /api/materialListLogs"
                s.step(f"{role}: deleted delivery {drop} from the row (DELETE 200), log gone", "pass")
            except Exception as exc:
                s.fail_step(f"{role}: delete delivery {drop} before invoicing", exc)

        # ── invoice once ──
        try:
            sign_in(s, TENANT, "super_user", first=False)
            billing = invoice_once(page, pid)
            left["billing"] = {"_id": billing.get("_id"), "abacusIds": billing.get("abacusIds")}
            kept = [k for k in ("A", "B", "D")]
            for _ in range(20):
                flags = {k: (D.log_by_id(page, pid, logs[k]) or {}).get("isInvoiced") for k in kept}
                if all(flags.values()):
                    break
                page.wait_for_timeout(1000)
            assert all(flags.values()), f"isInvoiced after the invoice: {flags}"
            s.step(f"super_user invoiced once: billing {billing.get('_id')} abacusIds {billing.get('abacusIds')}; "
                   f"deliveries A, B, D isInvoiced", "pass")
        except Exception as exc:
            s.fail_step("super_user: invoice the project once (transport included)", exc)
            note_left()
            return

        # ── locked for every allowed role ──
        for i, role in enumerate(("super_user", "key_user", "head_of_operations")):
            try:
                if i:
                    sign_in(s, TENANT, role, first=False)
                before = D.log_by_id(page, pid, logs["A"])
                assert row_delete_state(page, pid, days["A"]) == "disabled", "the delete button is not disabled"
                r = D.delete_log_api(page, logs["A"])
                msg = (r.get("json") or {}).get("message")
                assert r["status"] == 409 and msg == INVOICED_MSG, f"DELETE answered {r['status']} {msg!r}"
                dialog = open_row_dialog(page, pid, days["A"])
                try:
                    start_approved_edit(dialog)
                    state = transport_controls_state(dialog)
                finally:
                    close_dialog(dialog)
                # None = the control is not rendered (the price list select is gone once invoiced)
                locked = {k: v for k, v in state.items() if k != "billingDate"}
                assert state["billingDate"] is True and not any(locked.values()), \
                    f"approved edit controls after invoicing: {state}"
                r = update_api(page, logs["A"], countToPay=before["countToPay"] + 3)
                after = D.log_by_id(page, pid, logs["A"])
                assert r["status"] == 200, f"POST /api/materialListUpdate answered {r['status']}"
                assert after.get("countToPay") == before["countToPay"], \
                    f"countToPay changed {before['countToPay']} -> {after.get('countToPay')} on an invoiced delivery"
                assert D.log_by_id(page, pid, logs["A"]), "delivery A is gone"
                s.step(f"{role}: invoiced delivery A: delete disabled, API DELETE 409, only Billing date editable "
                       f"({state}; None = not shown), "
                       f"/api/materialListUpdate countToPay +3 -> 200 and stored count stays {after['countToPay']}", "pass")
            except Exception as exc:
                s.fail_step(f"{role}: invoiced delivery A is locked", exc)

        # ── roles without delete ──
        for role in ("sales", "project_lead"):
            try:
                sign_in(s, TENANT, role, first=False)
                state = row_delete_state(page, pid, days["A"])
                assert state == "missing", f"delete button is {state}"
                r = D.delete_log_api(page, logs["B"])
                msg = (r.get("json") or {}).get("message")
                assert r["status"] == 403 and msg == ROLE_MSG, f"DELETE answered {r['status']} {msg!r}"
                s.step(f"{role}: no delete button; API DELETE 403 {msg!r}", "pass")
            except Exception as exc:
                s.fail_step(f"{role}: cannot delete deliveries", exc)

        note_left()
        s.step("Not tested on purpose: a delivery whose rental is invoiced but whose transport is not billable "
               "(the lock follows the transport, not the rental; Roman has not decided which rule is correct).", "pass")


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
