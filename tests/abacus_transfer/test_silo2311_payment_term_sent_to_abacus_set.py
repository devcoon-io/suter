"""
Test case: The offer's payment term is stored and sent to Abacus without error (SILO-2311, partly)

SILO-2311: the offer's payment term must reach the Abacus project, also after it changes. The API sends
PaymentTermNumber = latest offer version paymentTerm.abacusId on Ordered (createProject), on the
Overview refresh (updateProject) and, fire-and-forget, when a new offer version is saved (only with an
abacusId and dontUseAbacus false; errors there are only logged on the server).

Steps (SET, super_user):
1. Wizard step 2: pick payment term "10 Tage netto" (abacusId 2), build to Ordered. The latest offer
   version stores abacusId 2 and Ordered created the Abacus project (createProject accepted term 2).
2. Proposal tab: pick "60 Tage netto" (abacusId 3), Save. A new offer version stores abacusId 3.
3. Overview refresh: POST /api/projectAbacusSynchronizeOne 200 "updateProject done" (Abacus accepted
   PaymentTermNumber 3; an unknown number fails the whole update). The refresh button is enabled only
   while the project's addresses differ from Abacus, so when it is disabled the test sets the billing
   address to 'Abacus Test Company' first and restores it (second refresh) afterwards.

Old bug: the term was simply not sent, which no app-side read can see; this test guards that the term
is stored per version and that Ordered and refresh succeed with it (an unknown number makes Abacus fail).
Not covered: the payment term that Abacus shows (projectAbacusFindOne has no term field; Abacus UI only).
No invoice is created.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet
from tests.abacus_transfer._abacus_helpers import (
    REFRESH, abacus_find_one, builder_step, click_refresh, customer_by_name, j, latest_proposal, open_edit,
    open_overview, open_proposal_tab, pick_payment_term, project, proposals, save_edit, save_proposal,
    set_billing_address, sign_in, wait_refresh_state,
)

TENANT = "SET"
PERSON = "'Abacus Test Person'"
COMPANY = "'Abacus Test Company'"
TERM_1 = "10 Tage netto"
TERM_2 = "60 Tage netto"
test_name = "Payment term stored and sent to Abacus (SILO-2311)"
test_description = ("Builds a SET project to Ordered with a picked payment term, changes the term on a new "
                    "offer version and sends it with the Overview refresh; checks storage and that Abacus accepts it.")
test_group = "Abacus Transfer"
test_slug = "silo2311_payment_term_sent_to_abacus_set"


def term_name(term):
    name = (term or {}).get("name")
    if isinstance(name, dict):
        return name.get("en") or name.get("de") or next(iter(name.values()), "")
    return name or ""


def refresh_state(page, timeout=60000):
    """Wait until the overview has compared with Abacus; return True when the refresh is enabled."""
    page.wait_for_function(
        """() => { const s = document.querySelector('simple-snack-bar, snack-bar-container');
            const i = [...document.querySelectorAll('button mat-icon')].find(m => m.textContent.trim() === 'autorenew');
            return !!i && (i.closest('button').disabled || !!s); }""", timeout=timeout)
    return not page.locator(REFRESH).first.is_disabled()


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        created = {}

        def note_created():
            s.step(f"Left on staging: project {created.get('name')} id {created.get('id')}, Abacus project "
                   f"{created.get('abacusId')}, offer versions {created.get('versions')}, billing address "
                   f"{created.get('billing', PERSON)}. No invoice.", "pass")

        try:
            sign_in(s, TENANT)
            terms = {term_name(t): t for t in (j(page, "/api/company") or {}).get("paymentTerms") or []}
            t1, t2 = terms.get(TERM_1), terms.get(TERM_2)
            assert t1 and t2, f"payment terms {TERM_1!r}/{TERM_2!r} not in /api/company: {sorted(terms)}"
            a1, a2 = str(t1.get("abacusId")), str(t2.get("abacusId"))
            assert a1 and a2 and a1 != a2, (a1, a2)
            s.step(f"Logged in, SET; payment terms {TERM_1} abacusId {a1}, {TERM_2} abacusId {a2}", "pass")
        except Exception as exc:
            s.fail_step("Log in, SET, read the payment terms", exc)
            return

        try:
            built = build_active_project_with_timesheet(
                page, builder_step(s), project_prefix="QA_2311", customer=PERSON, stop_after="ordered",
                return_ids=True, on_step_two=lambda p: pick_payment_term(p, TERM_1))
            created.update(built)
            pid = built["id"]
            pj = project(page, pid)
            created["abacusId"] = pj.get("abacusId")
            latest = latest_proposal(page, pid)
            created["versions"] = [p.get("version") for p in proposals(page, pid)]
            got = str((latest.get("paymentTerm") or {}).get("abacusId"))
            assert got == a1, f"latest offer version {latest.get('version')} paymentTerm abacusId {got}, expected {a1}"
            assert pj.get("abacusId"), f"Ordered did not create the Abacus project (abacusId {pj.get('abacusId')!r})"
            assert not pj.get("dontUseAbacus"), "project has dontUseAbacus true; offer saves would not send"
            s.step(f"Project {built['name']} at Ordered: offer v{latest.get('version')} paymentTerm abacusId {got} "
                   f"({TERM_1}); Abacus project {pj['abacusId']} created; dontUseAbacus false", "pass")
        except Exception as exc:
            s.fail_step(f"Pick {TERM_1} on the wizard and build to Ordered", exc)
            if created:
                note_created()
            return

        aid = created["abacusId"]
        try:
            before = max(created["versions"] or [0])
            open_proposal_tab(page, pid)
            pick_payment_term(page, TERM_2, scope="app-project-proposal")
            save_proposal(page)
            latest = latest_proposal(page, pid)
            created["versions"] = [p.get("version") for p in proposals(page, pid)]
            got = str((latest.get("paymentTerm") or {}).get("abacusId"))
            assert (latest.get("version") or 0) > before, f"no new offer version (latest {latest.get('version')}, before {before})"
            assert got == a2, f"new offer version {latest.get('version')} paymentTerm abacusId {got}, expected {a2}"
            s.step(f"Proposal tab Save: new offer v{latest.get('version')} stores paymentTerm abacusId {got} ({TERM_2})", "pass")
        except Exception as exc:
            s.fail_step(f"Change the payment term to {TERM_2} on a new offer version", exc)
            note_created()
            return

        toggled = False
        try:
            abacus_find_one(page, aid, wait_s=180)  # the overview compares against this read
            open_overview(page, pid)
            if not refresh_state(page):
                open_edit(page)
                set_billing_address(page, COMPANY)
                save_edit(page)
                toggled = True
                created["billing"] = COMPANY
                abacus_find_one(page, aid, wait_s=180)
                open_overview(page, pid)
                wait_refresh_state(page, enabled=True, timeout=60000)
                s.step("Refresh was disabled (addresses in sync with Abacus); billing address set to "
                       f"{COMPANY} to enable it", "pass")
            status, body = click_refresh(page)
            assert status == 200 and "updateProject done" in body, (status, body[:300])
            s.step(f"Overview refresh with offer v{latest.get('version')} ({TERM_2}): POST "
                   f"/api/projectAbacusSynchronizeOne {status} {body.strip()!r}", "pass")
        except Exception as exc:
            s.fail_step("The Overview refresh sends the new payment term and Abacus accepts it", exc)

        if toggled:
            try:
                abacus_find_one(page, aid, wait_s=180)
                open_overview(page, pid)
                open_edit(page)
                set_billing_address(page, PERSON)
                save_edit(page)
                abacus_find_one(page, aid, wait_s=180)
                open_overview(page, pid)
                wait_refresh_state(page, enabled=True, timeout=60000)
                status, body = click_refresh(page)
                assert status == 200 and "updateProject done" in body, (status, body[:300])
                person = customer_by_name(page, PERSON)
                ab = abacus_find_one(page, aid, wait_s=180)
                assert ab.get("billingAddress") == str(person["abacusId"]), ab
                created["billing"] = PERSON
                s.step(f"Cleanup: billing address back to {PERSON}, refreshed, Abacus billingAddress {ab['billingAddress']}", "pass")
            except Exception as exc:
                s.fail_step("Cleanup: restore the billing address", exc)

        note_created()
        s.step("Not covered: the payment term Abacus shows (no term field in projectAbacusFindOne; Abacus UI "
               "only) and the fire-and-forget send on offer save (errors only in the server log).", "pass")


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
