"""
Test case: Rental stop lines on the invoice and the invoiced lock (SILO-2156, SET)

Creates exactly ONE invoice (staging Abacus) on a fresh project.

Steps (SET, super_user):
1. Fresh Warm Air S 150 project (QA-PERI-1 day price line on the offer) started 28 days ago, delivered
   25 days ago (d0) with heater, silo and 1 QA-PERI-1, transport not billable; Auto create; day prices
   P from GET /api/rentalSchedule pricing.
2. Rental stop on (API, read back). Stops via API: heater 50 % from d0+10 to E = d0+19 (10 days);
   QA-PERI-1 open-ended 0 % from d0+15.
3. Billing date E: GET /api/billingByProject and the Rental Equipment row show the expected amount
   heater 10 x P + 10 x P/2, connection the same, peripheral 15 x P (its stopped days cost 0).
4. Preparation + Invoice (one invoice). GET /api/billings: per price line a normal line (quantity 10 or
   15, price P, start d0, end E) and a stop line (quantity 10, price P x 50 %, start d0+10, end E, text
   "Rental stop dd.mm.-dd.mm.yy (10 d.)" and "Rental stop discount 50 %: x instead of P per day");
   sum of quantity x count x price = expected = Billed amount in the UI; abacusIds present;
   billedUntil of heater and peripheral = E.
5. Lock: the heater stop row shows the lock icon and a disabled delete button; DELETE, a changed
   charge percent and a new stop starting inside the invoiced period answer 409 errorInvoiced;
   giving the open peripheral stop an end date after E answers 200 (read back).

Not covered: Abacus side of the invoice (read back only via abacusIds), SUD, roles (test 17-01).
Left on staging: the project, its invoice and both stops (an invoiced stop cannot be deleted).
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
from utils.silo_qa import api
from tests.rental_stop import _rental_stop_helpers as H

TENANT = "SET"
PREFIX = "QA_2156I"
PCT = 50

test_name = "Rental stop lines on the invoice and the invoiced lock (SILO-2156, SET)"
test_description = ("Builds a delivered SET project with a 50 % heater stop and an open 0 % peripheral stop, "
                    "invoices once until the stop end and checks the billed lines, the total, billedUntil "
                    "and the invoiced lock.")
test_group = "Rental Stop"
test_slug = "silo2156_rental_stop_invoice_set"


def _expect(resp, status, msg=None):
    got = (resp.get("status"), H.message(resp))
    if got[0] != status or (msg and got[1] != msg):
        raise AssertionError(f"expected {status} {msg or ''}, got {got[0]} {got[1] or resp.get('text')}")
    return f"{got[0]} {got[1] or ''}".strip()


def _short(d: date) -> str:
    return d.strftime("%d.%m.")


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        today = date.today()
        d0 = today - timedelta(days=25)
        stop_from, end = d0 + timedelta(days=10), d0 + timedelta(days=19)
        peri_from = d0 + timedelta(days=15)
        left = {}

        def note_left():
            s.step(f"Left on staging: project {left.get('name')} id {left.get('id')} (Active, 1 {H.PERIPHERAL} on "
                   f"site), stops {left.get('pauses', 'unknown')}, invoice {left.get('billing', 'none')} "
                   f"amount {left.get('amount', '-')} abacusIds {left.get('abacusIds', '-')}", "pass")

        try:
            H.sign_in(page, TENANT, context=s.context)
            built = H.build_delivered_project(page, H.builder_step(s), prefix=PREFIX,
                                              start=today - timedelta(days=28), delivery=d0)
            left.update(built)
            pid = built["id"]
            H.auto_create_rental_template(page, pid)
            sched = H.schedule(page, pid)
            rows = H.device_rows(sched)
            heater, peri = rows["heater"][0], rows["peripheral"][0]
            hl = (sched["pricing"] or {}).get(str(heater["_id"])) or []
            pl = (sched["pricing"] or {}).get(str(peri["_id"])) or []
            assert len(hl) == 2 and len(pl) == 1, f"price lines heater {len(hl)}, peripheral {len(pl)}"
            assert not any(H.discounts(sched, heater["_id"]) + H.discounts(sched, peri["_id"])), \
                "a template line carries a discount (the expected amounts assume none)"
            proj = api(page, f"/api/project?id={pid}")["json"]
            assert proj.get("onAccount") != "prepayment", "prepayment project: Invoice would send a prepayment mail"
            s.step(f"Project {built['name']} delivered {H.dmy(d0)}; day prices heater "
                   f"{[l['basis']['dayPrice'] for l in hl]}, peripheral {pl[0]['basis']['dayPrice']}; "
                   f"onAccount {proj.get('onAccount')}", "pass", page=page)
        except Exception as exc:
            s.fail_step("Build, deliver and Auto create the SET project", exc)
            if left:
                note_left()
            return

        try:
            _expect(H.set_enabled_api(page, pid, True), 200)
            assert H.status(page, pid).get("rentalStopEnabled") is True
            r1 = H.create_pause(page, pid, [{"heater": heater["_id"]}], stop_from, end, PCT)
            r2 = H.create_pause(page, pid, [{"peripheral": peri["_id"]}], peri_from, None, 0)
            _expect(r1, 200), _expect(r2, 200)
            hstop, pstop = r1["json"][0], r2["json"][0]
            stored = {p["_id"]: p for p in H.schedule(page, pid)["pauses"]}
            assert H.day_of(stored[hstop["_id"]]["endDate"]) == end and stored[hstop["_id"]]["chargePercent"] == PCT
            assert stored[pstop["_id"]].get("endDate") is None
            left["pauses"] = f"heater {hstop['_id']} {H.dmy(stop_from)}-{H.dmy(end)} {PCT} %, peripheral " \
                             f"{pstop['_id']} from {H.dmy(peri_from)} 0 %"
            s.step(f"Rental stop on; stops read back: heater {H.dmy(stop_from)}-{H.dmy(end)} {PCT} %, "
                   f"{peri['serial']} open from {H.dmy(peri_from)} 0 %", "pass")
        except Exception as exc:
            s.fail_step("Switch on and create the two stops", exc)
            note_left()
            return

        on_site = (end - d0).days + 1
        stop_days = (end - stop_from).days + 1
        peri_days = (peri_from - d0).days
        expected = []   # (kind, text, quantity, price, start, is_stop)
        for line in hl:
            p = round(float(line["basis"]["dayPrice"]), 2)
            expected.append((line["text"]["en"], on_site - stop_days, p, d0, False))
            expected.append((line["text"]["en"], stop_days, round(p * PCT / 100, 2), stop_from, True))
        pp = round(float(pl[0]["basis"]["dayPrice"]), 2)
        expected.append((pl[0]["text"]["en"], peri_days, pp, d0, False))
        total = round(sum(q * p for _, q, p, _, _ in expected), 2)
        formula = " + ".join(f"{q} x {p:.2f}" for _, q, p, _, _ in expected)

        try:
            body = H.open_billing_until(page, pid, end)
            cells = H.billing_row_cells(page, 0)
            assert "Equipment" in cells["description"], cells
            assert round(float(body.get("totalPriceEquipment") or 0), 2) == total, \
                f"billingByProject totalPriceEquipment {body.get('totalPriceEquipment')}, expected {total} = {formula}"
            assert H.parse_amount(cells["amount"]) == total, f"UI amount {cells['amount']}, expected {total}"
            s.step(f"Billing until {H.dmy(end)}: Rental Equipment amount {cells['amount']} = {formula} "
                   f"(peripheral stop 0 % from {H.dmy(peri_from)} costs nothing)", "pass", page=page)
        except Exception as exc:
            s.fail_step("Billing preview until the stop end", exc, page=page)
            note_left()
            return

        try:
            before = H.billings(page, pid)
            assert not before, f"{len(before)} invoices before the test's own invoice"
            status, text = H.prepare_and_invoice(page)
            assert status == 200, f"POST /api/billing {status}: {text}"
            bills = H.billings(page, pid)
            assert len(bills) == 1, f"{len(bills)} invoices after one Invoice click"
            bill = bills[0]
            left["billing"] = bill["_id"]
            left["abacusIds"] = bill.get("abacusIds")
            recs = [r for r in bill.get("records") or [] if r.get("section") == "equipment"]
            left["amount"] = round(sum(r["quantity"] * r.get("count", 1) * r["price"] for r in recs), 2)
            s.step(f"Invoiced once until {H.dmy(end)}: billing {bill['_id']}, {len(recs)} equipment records, "
                   f"abacusIds {bill.get('abacusIds')}", "pass", page=page)
        except Exception as exc:
            s.fail_step("Preparation and Invoice", exc, page=page)
            note_left()
            return

        try:
            problems = []
            for text, qty, price, start, is_stop in expected:
                hits = [r for r in recs if r["text"].split("\n")[0] == text and ("Rental stop" in r["text"]) == is_stop]
                if len(hits) != 1:
                    problems.append(f"{text} {'stop' if is_stop else 'normal'}: {len(hits)} records")
                    continue
                r = hits[0]
                got = (r["quantity"], r.get("count", 1), round(r["price"], 2), r.get("startDate"), r.get("endDate"))
                want = (qty, 1, price, H.iso(start), H.iso(end))
                if got != want:
                    problems.append(f"{text} {'stop' if is_stop else 'normal'}: (qty, count, price, start, end) {got}, "
                                    f"expected {want}")
                if is_stop:
                    full = round(price * 100 / PCT, 2)
                    for part in (f"Rental stop {_short(start)}–{end.strftime('%d.%m.%y')} ({stop_days} d.)",
                                 f"Rental stop discount {PCT} %: {price:.2f} instead of {full:.2f} per day"):
                        if part not in r["text"]:
                            problems.append(f"stop text lacks {part!r}: {r['text']!r}")
            extra = [r for r in recs if r["text"].split("\n")[0] == pl[0]["text"]["en"] and "Rental stop" in r["text"]]
            if any(round(r["price"], 2) != 0 for r in extra):
                problems.append(f"0 % peripheral stop billed: {[(r['quantity'], r['price']) for r in extra]}")
            assert not problems, "; ".join(problems)
            assert left["amount"] == total, f"records sum {left['amount']}, expected {total}"
            s.step(f"GET /api/billings records match: normal lines start {H.dmy(d0)}, stop lines "
                   f"{stop_days} x P x {PCT} % from {H.dmy(stop_from)} with the rental stop wording; "
                   f"sum {left['amount']:.2f} = {formula}", "pass")
        except Exception as exc:
            s.fail_step("Invoice records: quantities, prices, dates and texts", exc)

        try:
            body = H.open_billing_until(page, pid, end)
            cells = H.billing_row_cells(page, 0)
            assert H.parse_amount(cells["billed"]) == left["amount"], f"UI Billed {cells['billed']} vs {left['amount']}"
            assert round(float(body.get("totalBilledPriceEquipment") or 0), 2) == left["amount"]
            bu = H.schedule(page, pid).get("billedUntil") or {}
            got = {k: H.day_of(bu.get(str(d["_id"]))) for k, d in (("heater", heater), ("peripheral", peri))}
            assert got == {"heater": end, "peripheral": end}, f"billedUntil {got}, expected {end}"
            assert bill.get("abacusIds"), "no abacusIds on the invoice"
            s.step(f"Billed {cells['billed']} = records sum; billedUntil heater and peripheral {H.dmy(end)}",
                   "pass", page=page)
        except Exception as exc:
            s.fail_step("Billed amount and billedUntil after the invoice", exc, page=page)

        try:
            H.open_rental_tab(page, pid)
            row = page.locator("table.pause-table tr.mat-row").filter(
                has=page.locator(".serial", has_text=heater["serial"])).first
            row.locator("mat-icon.lock").first.wait_for(state="visible", timeout=15000)
            assert row.locator("button.delete-pause").first.is_disabled(), "delete enabled on an invoiced stop"
            dl = _expect(H.delete_pause(page, hstop["_id"]), 409, "rentalPause.errorInvoiced")
            ch = _expect(H.update_pause(page, hstop["_id"], stop_from, end, 0), 409, "rentalPause.errorInvoiced")
            nw = _expect(H.create_pause(page, pid, [{"heater": heater["_id"]}], d0 + timedelta(days=2),
                                        d0 + timedelta(days=4), 0), 409, "rentalPause.errorInvoiced")
            new_end = end + timedelta(days=3)
            ext = _expect(H.update_pause(page, pstop["_id"], peri_from, new_end, 0), 200)
            stored = {p["_id"]: p for p in H.schedule(page, pid)["pauses"]}
            assert H.day_of(stored[pstop["_id"]].get("endDate")) == new_end, stored[pstop["_id"]]
            assert stored[hstop["_id"]]["chargePercent"] == PCT
            left["pauses"] = f"heater {hstop['_id']} {H.dmy(stop_from)}-{H.dmy(end)} {PCT} % (invoiced), " \
                             f"peripheral {pstop['_id']} {H.dmy(peri_from)}-{H.dmy(new_end)} 0 % (not deletable)"
            s.step(f"Invoiced lock: heater stop shows the lock, delete disabled; DELETE {dl}; charge change "
                   f"{ch}; new stop {H.dmy(d0 + timedelta(days=2))} {nw}; open peripheral stop given end "
                   f"{H.dmy(new_end)}: {ext}, read back", "pass", page=page)
        except Exception as exc:
            s.fail_step("Invoiced stops are locked; extending an open stop is allowed", exc, page=page)

        note_left()


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
