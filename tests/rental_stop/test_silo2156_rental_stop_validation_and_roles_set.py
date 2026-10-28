"""
Test case: Rental stop switch, validation, dialog estimate and roles (SILO-2156, SET)

SILO-2156 lets a project lead or key user pause the rent of delivered equipment ("Rental stop") with
a charge percent. This test covers everything except the invoice (see the _invoice_set test).

Steps (SET, super_user builds):
1. Fresh Warm Air S 150 project (with a QA-PERI-1 day price line on the offer) started 28 days ago,
   delivered 25 days ago (heater, its silo, 1 QA-PERI-1; transport not billable), Rental Equipment
   Auto create. Day prices read from GET /api/rentalSchedule pricing, never hard-coded.
2. Overview toggle on (PUT /api/rentalSchedule/<pid>/enabled), read back; "Rental stop" tab right
   after Overview.
3. API validation: 400 errorEndBeforeStart, errorChargePercent (101 and -5), errorNotOnSite (before the
   delivery), errorNoEquipment (no materials).
4. Tab > select heater + peripheral > Add rental stop, 50 %, 10 days: each card's estimate equals
   days x sum(dayPrice x 50 %) over the device's price lines (heater: S 150 + silo connection). Save,
   read both stops back through the API; same estimate in the Edit dialog.
5. 409 errorOverlap for an overlapping stop on the heater; the switch is disabled and
   PUT enabled=false answers 409 errorSwitchOffWithPauses while stops exist.
6. Roles: key_user and accounting each create (200) and delete one stop; sales, head_of_operations
   and project_lead (not this project's lead) see .read-only-hint, no Add button, and get 403
   rentalPause.errorForbidden on create and on the switch.
7. Cleanup: delete the stops (one through the tab's delete button), switch off in the UI, read back.

Not covered: the invoice (test 17-02), SUD number format (test 17-03), the board filter and marks.
No invoice is created.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, build_context_options, parse_test_args
from tests.rental_stop import _rental_stop_helpers as H

TENANT = "SET"
PREFIX = "QA_2156V"
EDITORS = ("key_user", "accounting")
READ_ONLY = ("sales", "head_of_operations", "project_lead")

test_name = "Rental stop switch, validation, estimate and roles (SILO-2156, SET)"
test_description = ("Builds a delivered SET project, switches rental stop on, checks the API validation, "
                    "the dialog estimate against the template day prices, overlap and switch-off guards, "
                    "and who may write; cleans up. No invoice.")
test_group = "Rental Stop"
test_slug = "silo2156_rental_stop_validation_and_roles_set"


def _expect(resp, status, msg=None):
    got = (resp.get("status"), H.message(resp))
    if got[0] != status or (msg and got[1] != msg):
        raise AssertionError(f"expected {status} {msg or ''}, got {got[0]} {got[1] or resp.get('text')}")
    return f"{got[0]} {got[1] or ''}".strip()


def _role_page(s, role):
    ctx = s.browser.new_context(**build_context_options(False, None, browser=s.browser))
    ctx.route("**://bt.sutertechnologies.com/**", lambda route: route.abort())
    page = ctx.new_page()
    H.sign_in(page, TENANT, role=role, context=ctx)
    return ctx, page


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        today = date.today()
        d0 = today - timedelta(days=25)
        a, b = d0 + timedelta(days=5), d0 + timedelta(days=14)        # 10 days, both on site
        days = (b - a).days + 1
        left = {}

        def note_left():
            s.step(f"Left on staging: project {left.get('name')} id {left.get('id')} (Active, delivered, "
                   f"1 {H.PERIPHERAL} on site, rental stop {left.get('switch', 'unknown')}, "
                   f"stops left {left.get('pauses_left', 'unknown')}). No invoice.", "pass")

        try:
            H.sign_in(page, TENANT, context=s.context)
            s.step(f"Logged in as super_user, tenant {TENANT}", "pass")
            built = H.build_delivered_project(page, H.builder_step(s), prefix=PREFIX,
                                              start=today - timedelta(days=28), delivery=d0)
            left.update(built)
            pid = built["id"]
            H.auto_create_rental_template(page, pid)
            sched = H.schedule(page, pid)
            rows = H.device_rows(sched)
            heater, peri = rows["heater"][0], rows["peripheral"][0]
            hp, pp = H.day_prices(sched, heater["_id"]), H.day_prices(sched, peri["_id"])
            assert len(hp) == 2 and all(hp), f"heater price lines {hp} (expected S 150 + silo connection)"
            assert len(pp) == 1 and pp[0], f"peripheral price lines {pp}"
            assert H.day_of(heater["startDate"]) == d0, f"heater on site from {heater['startDate']}, delivered {d0}"
            s.step(f"Project {built['name']} delivered {H.dmy(d0)}: {heater['serial']} day prices {hp}, "
                   f"{peri['serial']} {pp} (GET /api/rentalSchedule pricing after Auto create)", "pass", page=page)
        except Exception as exc:
            s.fail_step("Build, deliver and Auto create the SET project", exc)
            if left:
                note_left()
            return

        try:
            assert H.toggle_rental_stop_ui(page, pid, True) == 200
            st = H.status(page, pid)
            assert st.get("rentalStopEnabled") is True and st.get("isEditable") is True, st
            tabs = [t.strip() for t in page.locator("a[mat-tab-link]").all_inner_texts()]
            assert tabs[:2] == ["Overview", "Rental stop"], f"tabs {tabs[:4]}"
            left["switch"] = "on"
            s.step(f"Overview toggle on: GET /api/rentalStopStatus rentalStopEnabled true; tabs {tabs[:3]}",
                   "pass", page=page)
        except Exception as exc:
            s.fail_step("Switch rental stop on in the Overview", exc, page=page)
            note_left()
            return

        hm = [{"heater": heater["_id"]}]
        try:
            res = [
                "end before start " + _expect(H.create_pause(page, pid, hm, b, a, 50), 400,
                                              "rentalPause.errorEndBeforeStart"),
                "charge 101 " + _expect(H.create_pause(page, pid, hm, a, b, 101), 400, "rentalPause.errorChargePercent"),
                "charge -5 " + _expect(H.create_pause(page, pid, hm, a, b, -5), 400, "rentalPause.errorChargePercent"),
                "before delivery " + _expect(H.create_pause(page, pid, hm, d0 - timedelta(days=3),
                                                            d0 - timedelta(days=1), 50), 400,
                                             "rentalPause.errorNotOnSite"),
                "no materials " + _expect(H.create_pause(page, pid, [], a, b, 50), 400, "rentalPause.errorNoEquipment"),
            ]
            assert not H.schedule(page, pid).get("pauses"), "a refused request still stored a stop"
            s.step("POST /api/rentalPause refused: " + "; ".join(res) + "; no stop stored", "pass")
        except Exception as exc:
            s.fail_step("API validation of a new rental stop", exc)

        estimates = {}
        try:
            H.open_rental_tab(page, pid)
            dialog = H.open_add_dialog(page, [heater["serial"], peri["serial"]])
            H.fill_dialog(dialog, a, b, 50)
            for dev in (heater, peri):
                label, value = H.read_estimate(page, dialog, dev["serial"], days)
                want = H.expected_estimate(sched, dev["_id"], days, 50)
                got = H.parse_amount(value)
                assert got == want, (f"{dev['serial']} '{label} {value}', expected {want:.2f} = {days} x "
                                     f"sum({H.day_prices(sched, dev['_id'])} x 50 %)")
                estimates[dev["serial"]] = value
            s.step(f"Add dialog {H.dmy(a)}-{H.dmy(b)} 50 %: {heater['serial']} 'Estimate for {days} days' "
                   f"{estimates[heater['serial']]} = {days} x ({' + '.join(f'{p:.2f}' for p in hp)}) x 50 % "
                   f"(the pre-27.10 estimate without the connection line would be "
                   f"{days * hp[0] * 0.5:.2f}); {peri['serial']} {estimates[peri['serial']]}", "pass", page=page)
            assert H.save_dialog(page, dialog) == 200
            pauses = H.schedule(page, pid).get("pauses") or []
            by_dev = {str((p.get("material") or {}).get("heater") or (p.get("material") or {}).get("peripheral")): p
                      for p in pauses}
            for dev in (heater, peri):
                p = by_dev.get(str(dev["_id"]))
                assert p, f"no stop stored for {dev['serial']}: {pauses}"
                assert (H.day_of(p["startDate"]), H.day_of(p["endDate"]), p.get("chargePercent"), p.get("comment")) == \
                    (a, b, 50, "QA_2156"), p
            assert len(pauses) == 2, f"{len(pauses)} stops stored, expected 2"
            s.step(f"Save: GET /api/rentalSchedule has 2 stops (heater, peripheral) {H.dmy(a)}-{H.dmy(b)}, "
                   f"chargePercent 50, comment QA_2156", "pass")
        except Exception as exc:
            s.fail_step("Add a 50 % stop in the dialog: estimate and saved values", exc, page=page)

        try:
            H.open_rental_tab(page, pid)
            row = page.locator("table.pause-table tr.mat-row").filter(
                has=page.locator(".serial", has_text=heater["serial"])).first
            row.locator("button.edit-pause").click()
            dialog = page.locator("mat-dialog-container:has(input[formcontrolname='startDate'])").first
            dialog.wait_for(state="visible", timeout=15000)
            _, value = H.read_estimate(page, dialog, heater["serial"], days)
            assert value == estimates.get(heater["serial"]), f"Edit shows {value}, Add showed {estimates}"
            s.step(f"Edit dialog of the heater stop shows the same estimate {value}", "pass", page=page)
            H.cancel_dialog(dialog)
        except Exception as exc:
            s.fail_step("Edit dialog shows the same estimate", exc, page=page)

        try:
            ov = _expect(H.create_pause(page, pid, hm, a + timedelta(days=2), b + timedelta(days=2), 0), 409,
                         "rentalPause.errorOverlap")
            off = _expect(H.set_enabled_api(page, pid, False), 409, "rentalPause.errorSwitchOffWithPauses")
            page.goto(f"{H.BASE}/projects/kanbanBoard/{pid}?navItem=overview", wait_until="domcontentloaded")
            toggle = page.locator(".rental-stop-management mat-slide-toggle").first
            toggle.wait_for(state="visible", timeout=45000)
            page.wait_for_function("el => el.classList.contains('mat-disabled')", arg=toggle.element_handle(),
                                   timeout=15000)
            assert H.status(page, pid).get("rentalStopEnabled") is True
            s.step(f"Overlapping heater stop: {ov}; PUT enabled=false: {off}; Overview switch disabled, "
                   f"still on", "pass", page=page)
        except Exception as exc:
            s.fail_step("Overlap and switch-off guards while stops exist", exc, page=page)

        for i, role in enumerate(EDITORS):
            ctx = None
            try:
                ctx, rp = _role_page(s, role)
                H.open_rental_tab(rp, pid)
                assert rp.locator("p.read-only-hint").count() == 0
                assert rp.locator("button.add-pause").count() == 1
                start = d0 + timedelta(days=16 + 2 * i)
                r = H.create_pause(rp, pid, hm, start, start + timedelta(days=1), 0, comment=f"QA_2156 {role}")
                _expect(r, 200)
                new_id = r["json"][0]["_id"]
                stored = [p for p in H.schedule(rp, pid)["pauses"] if p["_id"] == new_id]
                assert stored and H.day_of(stored[0]["startDate"]) == start, stored
                _expect(H.delete_pause(rp, new_id), 200)
                assert not [p for p in H.schedule(page, pid)["pauses"] if p["_id"] == new_id], "stop not deleted"
                s.step(f"{role}: tab editable (Add button, no read-only hint), created stop {H.dmy(start)} (200, "
                       f"read back), deleted it (200, gone)", "pass", page=rp)
            except Exception as exc:
                s.fail_step(f"{role} can write rental stops", exc)
            finally:
                if ctx:
                    ctx.close()

        for role in READ_ONLY:
            ctx = None
            try:
                ctx, rp = _role_page(s, role)
                H.open_rental_tab(rp, pid)
                hint = rp.locator("p.read-only-hint").first
                hint.wait_for(state="visible", timeout=15000)
                assert rp.locator("button.add-pause").count() == 0, "Add button shown to a read-only role"
                assert rp.locator("button.edit-pause, button.delete-pause").count() == 0
                c = _expect(H.create_pause(rp, pid, hm, d0 + timedelta(days=16), d0 + timedelta(days=17), 0),
                            403, "rentalPause.errorForbidden")
                w = _expect(H.set_enabled_api(rp, pid, False), 403, "rentalPause.errorForbidden")
                s.step(f"{role}: '{hint.inner_text().strip()}', no Add/edit/delete; create {c}; switch {w}",
                       "pass", page=rp)
            except Exception as exc:
                s.fail_step(f"{role} is read only", exc)
            finally:
                if ctx:
                    ctx.close()

        try:
            pauses = H.schedule(page, pid).get("pauses") or []
            assert len(pauses) == 2, f"{len(pauses)} stops before cleanup, expected 2"
            H.open_rental_tab(page, pid)
            row = page.locator("table.pause-table tr.mat-row").filter(
                has=page.locator(".serial", has_text=heater["serial"])).first
            row.locator("button.delete-pause").click()
            with page.expect_response(lambda r: "/api/rentalPause/" in r.url and r.request.method == "DELETE",
                                      timeout=30000) as rd:
                H._confirm_ok(page).click()
            assert rd.value.status == 200, rd.value.status
            for p in H.schedule(page, pid).get("pauses") or []:
                _expect(H.delete_pause(page, p["_id"]), 200)
            assert H.schedule(page, pid).get("pauses") == []
            left["pauses_left"] = "none"
            assert H.toggle_rental_stop_ui(page, pid, False) == 200
            st = H.status(page, pid)
            assert st.get("rentalStopEnabled") is False, st
            page.wait_for_function("() => ![...document.querySelectorAll('a[mat-tab-link]')]"
                                   ".some(a => a.innerText.trim() === 'Rental stop')", timeout=15000)
            left["switch"] = "off"
            s.step("Cleanup: heater stop deleted in the tab (DELETE 200), peripheral stop via API, no stops "
                   "left; switched off in the Overview, rentalStopEnabled false, tab gone", "pass", page=page)
        except Exception as exc:
            s.fail_step("Cleanup: delete stops and switch off", exc, page=page)

        note_left()


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
