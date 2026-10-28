"""
Test case: The project's billing address reaches the Abacus project and stays in step (SILO-2313)

SILO-2313: the invoice must go to the billing address, not the customer. The app maps
CustomerAddressNumber = project billing address and InvoiceAddress = project customer (the rest is
Abacus form configuration). This test guards the app side: both address numbers reach the Abacus
project and follow a change of the billing address.

Steps (SET, super_user):
1. Build a fresh Warm Air project for customer 'Abacus Test Person' up to Ordered (Ordered creates
   the Abacus project). Read the Abacus project back via GET /api/projectAbacusFindOne: billing and
   customer address = the person's Abacus address number; the Overview refresh button is disabled.
2. Overview edit: billing address -> 'Abacus Test Company', Save (PUT /api/project). The project now
   stores the company's abacusId, the "ABACUS data is outdated" snackbar shows, refresh is enabled,
   and Abacus still has the old billing address (proves the read-back is live, not an echo).
3. Refresh: POST /api/projectAbacusSynchronizeOne 200 "updateProject done"; Abacus now returns
   billingAddress = company, customerAddress = person; refresh disabled again.
4. Cleanup: billing address back to the person, Save, refresh, both addresses = person again.

Not covered: what the Abacus invoice form prints (Abacus UI only). No invoice is created.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet
from tests.abacus_transfer._abacus_helpers import (
    OUTDATED_TEXT, abacus_find_one, builder_step, click_refresh, customer_by_name, open_edit, open_overview,
    project, save_edit, set_billing_address, sign_in, snackbar_text, wait_refresh_state,
)

TENANT = "SET"
PERSON = "'Abacus Test Person'"    # SET customer with an address in SET staging Abacus
COMPANY = "'Abacus Test Company'"  # second SET address in Abacus (RED, irrelevant for a billing address)
test_name = "Billing address change reaches the Abacus project (SILO-2313)"
test_description = ("Builds a SET project to Ordered, changes its billing address, and reads the Abacus "
                    "project back before and after the Overview refresh; restores the address.")
test_group = "Abacus Transfer"
test_slug = "silo2313_billing_address_abacus_sync_set"


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        created = {}

        def note_created():
            s.step(f"Left on staging: project {created.get('name')} id {created.get('id')}, Abacus project "
                   f"{created.get('abacusId')} (billing address restored to {PERSON}). No invoice.", "pass")

        try:
            sign_in(s, TENANT)
            person = customer_by_name(page, PERSON)
            company = customer_by_name(page, COMPANY)
            p_no, c_no = str(person["abacusId"]), str(company["abacusId"])
            s.step(f"Logged in, SET; Abacus address numbers: {PERSON} {p_no}, {COMPANY} {c_no}", "pass")
        except Exception as exc:
            s.fail_step("Log in, SET, read both customers", exc)
            return

        try:
            built = build_active_project_with_timesheet(page, builder_step(s), project_prefix="QA_2313", customer=PERSON,
                                                        stop_after="ordered", return_ids=True)
            created.update(built)
            pj = project(page, built["id"])
            created["abacusId"] = pj.get("abacusId")
            assert pj.get("abacusId"), f"no Abacus project after Ordered (abacusId {pj.get('abacusId')!r})"
            assert str((pj.get("customer") or {}).get("abacusId")) == p_no, pj.get("customer")
            s.step(f"Project {built['name']} at Ordered, Abacus project {pj['abacusId']}, customer abacusId {p_no}", "pass")
        except Exception as exc:
            s.fail_step("Build the project up to Ordered", exc)
            if created:
                note_created()
            return

        aid = created["abacusId"]
        pid = created["id"]
        try:
            ab = abacus_find_one(page, aid, wait_s=120)
            assert ab.get("customerAddress") == p_no and ab.get("billingAddress") == p_no, ab
            open_overview(page, pid)
            wait_refresh_state(page, enabled=False)
            s.step(f"Abacus read-back before the change: billingAddress {ab['billingAddress']}, customerAddress "
                   f"{ab['customerAddress']}; Overview refresh disabled (in sync)", "pass")
        except Exception as exc:
            s.fail_step("Abacus project starts with the person's address as billing and customer", exc)
            note_created()
            return

        try:
            open_edit(page)
            set_billing_address(page, COMPANY)
            save_edit(page)
            pj = project(page, pid)
            assert str((pj.get("billingAddress") or {}).get("abacusId")) == c_no, pj.get("billingAddress")
            assert str((pj.get("customer") or {}).get("abacusId")) == p_no, pj.get("customer")
            s.step(f"Saved billing address {COMPANY}: GET /api/project billingAddress.abacusId {c_no}, "
                   f"customer.abacusId {p_no}", "pass")
        except Exception as exc:
            s.fail_step("Change the billing address to the company", exc)
            note_created()
            return

        try:
            # The overview compares once on load; when projectAbacusFindOne fails (staging Abacus answers
            # 500 "Project fail" for a while after an update) it only logs and leaves refresh disabled.
            ab = abacus_find_one(page, aid, wait_s=180)
            open_overview(page, pid)
            text = snackbar_text(page, OUTDATED_TEXT, timeout=30000)
            wait_refresh_state(page, enabled=True)
            assert ab.get("billingAddress") == p_no, f"Abacus already has billingAddress {ab.get('billingAddress')} before refresh"
            s.step(f"Before refresh: snackbar '{text}', refresh enabled, Abacus still billingAddress {p_no}", "pass")
        except Exception as exc:
            s.fail_step("Save alone does not push the address; the overview reports Abacus as outdated", exc)

        try:
            status, body = click_refresh(page)
            assert status == 200 and "updateProject done" in body, (status, body[:200])
            # Staging Abacus answers 500 "Project fail" for a while right after an update.
            ab = abacus_find_one(page, aid, wait_s=180)
            assert ab.get("billingAddress") == c_no, f"Abacus billingAddress {ab.get('billingAddress')}, expected {c_no}"
            assert ab.get("customerAddress") == p_no, f"Abacus customerAddress {ab.get('customerAddress')}, expected {p_no}"
            open_overview(page, pid)
            wait_refresh_state(page, enabled=False)
            s.step(f"Refresh: POST /api/projectAbacusSynchronizeOne 200 {body.strip()!r}; Abacus billingAddress "
                   f"{c_no}, customerAddress {p_no}; refresh disabled again", "pass")
        except Exception as exc:
            s.fail_step("Refresh pushes the new billing address to Abacus", exc)

        try:
            open_overview(page, pid)
            open_edit(page)
            set_billing_address(page, PERSON)
            save_edit(page)
            open_overview(page, pid)
            abacus_find_one(page, aid, wait_s=180)  # readable again before the overview compares
            open_overview(page, pid)
            wait_refresh_state(page, enabled=True)
            status, body = click_refresh(page)
            assert status == 200 and "updateProject done" in body, (status, body[:200])
            ab = abacus_find_one(page, aid, wait_s=180)
            assert ab.get("billingAddress") == p_no and ab.get("customerAddress") == p_no, ab
            s.step(f"Cleanup: billing address back to {PERSON}, Abacus billing and customer address {p_no}", "pass")
        except Exception as exc:
            s.fail_step("Cleanup: restore the billing address", exc)

        note_created()
        s.step("Not covered: the address the Abacus invoice form prints (Abacus UI only).", "pass")


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
