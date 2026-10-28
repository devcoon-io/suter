"""
Test case: Rental stop dialog estimate in the SUD control tenant (SILO-2156)

SUD (EUR, German number format, other day prices) is the control for the dialog estimate fixed on
27.10: estimate = days x sum(dayPrice x percent) over the heater's price lines (S 150 + silo
connection), shown as "435,00", not "435.00". No stop is saved and no invoice is created.

Steps (SUD, super_user):
1. Fresh Warm Air S 150 project started 28 days ago, delivered 25 days ago (heater + its silo, transport
   not billable), Rental Equipment Auto create; day prices from GET /api/rentalSchedule pricing.
2. Overview toggle on, read back.
3. Tab > select the heater > Add rental stop, 50 %, 10 days: the heater card's estimate equals the
   computed amount and is written in German format; Cancel; no stop stored.
4. Overview toggle off, read back; tab gone.

Not covered: saving or invoicing a stop in SUD (SET tests 17-01 and 17-02), peripherals (no SUD stock).
"""

import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
from tests.rental_stop import _rental_stop_helpers as H

TENANT = "SUD"
PREFIX = "QA_2156D"
PCT = 50
GERMAN = re.compile(r"^\d{1,3}(\.\d{3})*,\d{2}$")

test_name = "Rental stop dialog estimate in SUD (SILO-2156)"
test_description = ("Builds a delivered SUD project, switches rental stop on and checks the Add dialog "
                    "estimate (S 150 + silo connection, 50 %, 10 days) against the template day prices in "
                    "German number format; cancels, switches off.")
test_group = "Rental Stop"
test_slug = "silo2156_rental_stop_estimate_sud"


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        today = date.today()
        d0 = today - timedelta(days=25)
        a, b = d0 + timedelta(days=10), d0 + timedelta(days=19)
        days = (b - a).days + 1
        left = {}

        def note_left():
            s.step(f"Left on staging: project {left.get('name')} id {left.get('id')} (Active, delivered, rental "
                   f"stop {left.get('switch', 'unknown')}, no stops). No invoice.", "pass")

        try:
            H.sign_in(page, TENANT, context=s.context)
            built = H.build_delivered_project(page, H.builder_step(s), prefix=PREFIX,
                                              start=today - timedelta(days=28), delivery=d0, with_peripheral=False)
            left.update(built)
            pid = built["id"]
            H.auto_create_rental_template(page, pid)
            sched = H.schedule(page, pid)
            heater = H.device_rows(sched)["heater"][0]
            hp = H.day_prices(sched, heater["_id"])
            assert len(hp) == 2 and all(hp), f"heater price lines {hp} (expected S 150 + silo connection)"
            s.step(f"Project {built['name']} delivered {H.dmy(d0)}: {heater['serial']} day prices {hp}",
                   "pass", page=page)
        except Exception as exc:
            s.fail_step("Build, deliver and Auto create the SUD project", exc)
            if left:
                note_left()
            return

        try:
            assert H.toggle_rental_stop_ui(page, pid, True) == 200
            assert H.status(page, pid).get("rentalStopEnabled") is True
            left["switch"] = "on"
            s.step("Overview toggle on: rentalStopEnabled true", "pass", page=page)
        except Exception as exc:
            s.fail_step("Switch rental stop on", exc, page=page)
            note_left()
            return

        try:
            H.open_rental_tab(page, pid)
            dialog = H.open_add_dialog(page, [heater["serial"]])
            H.fill_dialog(dialog, a, b, PCT)
            label, value = H.read_estimate(page, dialog, heater["serial"], days)
            want = H.expected_estimate(sched, heater["_id"], days, PCT)
            assert GERMAN.match(value), f"estimate '{value}' is not in German number format"
            assert H.parse_amount(value) == want, (f"'{label} {value}', expected {want:.2f} = {days} x "
                                                   f"({' + '.join(map(str, hp))}) x {PCT} %")
            card = H.price_card(page, dialog, heater["serial"]).inner_text()
            s.step(f"Add dialog {H.dmy(a)}-{H.dmy(b)} {PCT} %: '{label}' {value} = {days} x "
                   f"({' + '.join(f'{p:.2f}' for p in hp)}) x {PCT} % (pre-27.10 without the connection line: "
                   f"{days * hp[0] * PCT / 100:.2f}); card: {' | '.join(card.splitlines()[:6])}", "pass", page=page)
            H.cancel_dialog(dialog)
            assert not H.schedule(page, pid).get("pauses"), "Cancel stored a stop"
            s.step("Cancel: no stop stored", "pass")
        except Exception as exc:
            s.fail_step("Dialog estimate in German format", exc, page=page)

        try:
            for p in H.schedule(page, pid).get("pauses") or []:
                H.delete_pause(page, p["_id"])
            assert H.toggle_rental_stop_ui(page, pid, False) == 200
            assert H.status(page, pid).get("rentalStopEnabled") is False
            page.wait_for_function("() => ![...document.querySelectorAll('a[mat-tab-link]')]"
                                   ".some(a => a.innerText.trim() === 'Rental stop')", timeout=15000)
            left["switch"] = "off"
            s.step("Overview toggle off: rentalStopEnabled false, tab gone", "pass", page=page)
        except Exception as exc:
            s.fail_step("Switch rental stop off", exc, page=page)

        note_left()


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
