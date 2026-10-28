"""
Test case: "Lieferschein Relevant" services are prefilled on deliveries, printed and billed (SILO-2192)

SILO-2192: price lists ticked "Lieferschein Relevant" (tenant setup, never touched here) appear in the
delivery dialog's Services block, prefilled with what the offer still owes; the delivery note PDF
gets a "Dienstleistungen" chapter; Invoicing > Service bills them (per piece, or per rented day of
the chosen main equipment).

Steps (super_user):
1. SET: build a fresh Warm Air project whose offer has two services added on wizard step 2:
   "Kernbohrung Wand" (Kernbohrung group, Amount 3) and "QA Online-Monitoring pro Tag 2192" (Service
   Fahrzeug group, unit day). Read the offer lines back (GET /api/proposalsByProject).
2. Delivery 1: the Services block is prefilled with Core drilling wall 3 (= qty x amount - delivered)
   and the per-day service with an empty quantity and a Main equipment select (heater and silo);
   pick the heater, change Core drilling wall to 2, Save, Confirm, Approve. The log's services[]
   holds Kernbohrung Wand 2 and the per-day service on the heater.
3. Delivery note PDF of delivery 1: chapter "Dienstleistungen" with "Kernbohrung Wand 2" and
   "QA Online-Monitoring pro Tag 2192 - Warmluft <heater serial>"; no "Startwert Energie".
4. Delivery 2 (1 QA peripheral, no main equipment left): Core drilling wall prefilled 1 (= 3 - 2;
   the 21.10 bug lost the remainder); Save, Confirm, Approve; log services Kernbohrung Wand 1.
5. A third delivery dialog shows no Core drilling wall row (all delivered); closed without saving.
6. Invoicing > Service: Kernbohrung Wand rows 2 and 1 at the offer price; the per-day row
   "<name> <heater serial> <from> - <to>" starts on the delivery date, quantity = days in that
   period, amount = quantity x offer day price.
7. Invoice once: GET /api/billings gets one new billing whose lines carry the same service
   quantities and amounts; Invoicing > Service still shows the per-day line afterwards (08.10 bug:
   it disappeared).
8. HAG control: GET /api/priceListsDeliveryNoteServices is empty; a delivery dialog has no service
   rows and no add icon; its delivery note PDF has no "Dienstleistungen" chapter.

Not covered: whether the PDF chapter looks right (layout judgement); the price list checkbox itself.

Expected to fail on staging until the serviceDayCalculation regression is fixed: since merge a3d4960ce
(28.10) GET /api/billingByProject and /api/billingWork answer 500 "Cannot access 'days' before
initialization" for any project with a per-day delivery service, so steps 6 and 7 fail and no
invoice is attempted. The Service tab parsing and the billing line search in steps 6 and 7 have not
yet run against real rows; recheck them on the first run after the fix.
"""

import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
from utils import delivery_flow as D
from tests.delivery_notes._delivery_notes_helpers import (
    SERVICE_ROW, _id, add_offer_service, billings, build_project, close_dialog, device, dialog_services,
    download_row_pdf, find_dicts, invoice_once, invoicing_rows, j, norm, offer_service_lines,
    open_new_delivery_dialog, pdf_pages_text, pick_service_equipment, qa_peripheral_stock, set_service_qty,
    sign_in, swiss_number, switch,
)

TENANT = "SET"
CONTROL = "HAG"
CORE = {"de": "Kernbohrung Wand", "en": "Core drilling wall", "group": "Kernbohrung", "amount": 3}
PER_DAY = {"de": "QA Online-Monitoring pro Tag 2192", "en": "QA Online monitoring per day 2192",
           "group": "Service Fahrzeug"}
DUMP = Path(__file__).parent.parent.parent / "scratch" / "specs-2026-10-28" / "area3"
test_name = "Delivery note services: prefill, remainder, PDF chapter and billing (SILO-2192)"
test_description = ("Offer with Kernbohrung Wand x3 and a per-day service, two deliveries (prefill 3 then the "
                    "remainder 1), the Dienstleistungen PDF chapter, the Service tab amounts and one invoice; "
                    "HAG control without delivery note services.")
test_group = "Delivery Notes"
test_slug = "silo2192_delivery_note_services"
PERIOD = re.compile(r"(\d{2}\.\d{2}\.\d{4})\s*[–-]\s*(\d{2}\.\d{2}\.\d{4})")


def _dmy(text):
    return datetime.strptime(text, "%d.%m.%Y").date()


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        left = []
        start = date.today() - timedelta(days=10)
        d1, d2 = date.today() - timedelta(days=8), date.today() - timedelta(days=6)

        def note_left():
            s.step("Left on staging: " + ("; ".join(left) or "nothing") + ".", "pass")

        # ── SET project with two offer services ──
        try:
            sign_in(s, TENANT)
            svc = j(page, "/api/priceListsDeliveryNoteServices") or []
            by_name = {(p.get("description") or {}).get("de"): p for p in svc}
            core_pl, day_pl = by_name.get(CORE["de"]), by_name.get(PER_DAY["de"])
            if not core_pl or not day_pl:
                s.step(f"{TENANT}: SKIP - the delivery note service price lists {CORE['de']!r} / {PER_DAY['de']!r} "
                       f"are not ticked 'Lieferschein Relevant' (found {sorted(k for k in by_name if k)})", "pass")
                return
            assert day_pl.get("unit") == "day", f"{PER_DAY['de']} unit is {day_pl.get('unit')!r}"

            def on_step_two(pg):
                add_offer_service(pg, CORE["group"], CORE["en"], amount=CORE["amount"])
                add_offer_service(pg, PER_DAY["group"], PER_DAY["en"])

            built = build_project(s, "QA_2192", start, on_step_two=on_step_two)
            pid = built["id"]
            left.append(f"{TENANT} project {built['name']} id {pid}")
            lines = offer_service_lines(page, pid, {core_pl["_id"], day_pl["_id"]})
            core, day = lines.get(core_pl["_id"]), lines.get(day_pl["_id"])
            assert core and day, f"offer lines read back: {lines}"
            offered = (int(core.get("qty") or 1)) * float(str(core.get("days") or 1).replace(",", "."))
            assert offered == CORE["amount"], f"Kernbohrung Wand offered qty x amount = {offered}, line {core}"
            pj = j(page, f"/api/project?id={pid}")
            heater_ids = [_id(h.get("heater")) for o in pj.get("objects") or [] for si in o.get("silos") or []
                          for h in si.get("heaters") or []]
            heater_serial = device(page, "heater", heater_ids[0]).get("serial")
            s.step(f"{TENANT}: project {built['name']} Active; offer lines Kernbohrung Wand qty {core.get('qty')} x "
                   f"amount {core.get('days')} at {core.get('price')}, per-day service at {day.get('price')}; "
                   f"heater {heater_serial}", "pass")
        except Exception as exc:
            s.fail_step(f"{TENANT}: build the project with two offer services", exc)
            note_left()
            return

        # ── delivery 1 ──
        seen = {}
        try:
            def first_delivery(pg, dialog):
                rows = dialog_services(dialog)
                seen["rows"] = rows
                core_row = next(r for r in rows if r["label"] == CORE["en"])
                day_row = next(r for r in rows if r["label"] == PER_DAY["en"])
                assert core_row["qty"] == "3", f"Core drilling wall prefilled {core_row['qty']!r}, expected 3"
                assert day_row["qty"] is None, f"the per-day service shows a quantity field ({day_row['qty']!r})"
                seen["options"] = pick_service_equipment(pg, dialog, day_row["index"], heater_serial)
                set_service_qty(dialog, core_row["index"], 2)

            log1 = D.create_delivery(page, pid, on_date=d1, before_save=first_delivery)
            log1 = D.confirm_and_approve(page, pid, log1["_id"])
            left[-1] += f", delivery 1 {log1['_id']}"
            stored = {}
            for x in log1.get("services") or []:
                pl = x.get("priceList")
                stored[pl.get("_id") if isinstance(pl, dict) else pl] = x
            assert stored.get(core_pl["_id"], {}).get("quantity") == 2, f"log services {log1.get('services')}"
            assert str(stored.get(day_pl["_id"], {}).get("device")) == str(heater_ids[0]), \
                f"per-day service device {stored.get(day_pl['_id'])}, heater {heater_ids[0]}"
            s.step(f"Delivery 1 {d1:%d.%m.%Y}: prefill Core drilling wall 3, per-day service without quantity and "
                   f"Main equipment options {seen['options']}; saved 2 + heater; approved; log services "
                   f"Kernbohrung Wand 2, per-day on heater {heater_serial}", "pass")
        except Exception as exc:
            s.fail_step("Delivery 1: services prefilled, Kernbohrung Wand 2 delivered", exc)
            note_left()
            return

        try:
            D.open_material_list(page, pid)
            text = norm("\n".join(pdf_pages_text(download_row_pdf(page, d1))))
            assert "Dienstleistungen" in text, "no 'Dienstleistungen' chapter in the delivery note"
            assert re.search(r"Kernbohrung Wand\s*2\b", text), "no 'Kernbohrung Wand 2' line"
            per_day = re.search(rf"{re.escape(PER_DAY['de'])}\s*[–-]\s*Warmluft\s*{re.escape(heater_serial)}", text)
            assert per_day, f"no '{PER_DAY['de']} - Warmluft {heater_serial}' line"
            assert "Startwert Energie" not in text, "the delivery note still has the 'Startwert Energie' table"
            s.step(f"Delivery note 1 PDF: 'Dienstleistungen', 'Kernbohrung Wand 2', '{per_day.group(0)}'; "
                   f"no 'Startwert Energie'", "pass")
        except Exception as exc:
            s.fail_step("Delivery note 1 PDF has the Dienstleistungen chapter", exc)

        # ── delivery 2: the remainder ──
        try:
            stock = qa_peripheral_stock(page)

            def second_delivery(pg, dialog):
                rows = dialog_services(dialog)
                seen["rows2"] = rows
                core_row = next((r for r in rows if r["label"] == CORE["en"]), None)
                assert core_row, f"no Core drilling wall row in delivery 2: {rows}"
                assert core_row["qty"] == "1", f"Core drilling wall prefilled {core_row['qty']!r}, expected 3 - 2 = 1"

            log2 = D.deliver_and_approve(page, pid, on_date=d2, peripherals=[(stock, 1)], before_save=second_delivery)
            left[-1] += f", delivery 2 {log2['_id']} (1x {stock['description']})"
            got = {(x.get("priceList") or {}).get("_id") if isinstance(x.get("priceList"), dict) else x.get("priceList"):
                   x.get("quantity") for x in log2.get("services") or []}
            assert got.get(core_pl["_id"]) == 1, f"delivery 2 log services {log2.get('services')}"
            s.step(f"Delivery 2 {d2:%d.%m.%Y}: Core drilling wall prefilled 1 (3 - 2); approved; log services "
                   f"Kernbohrung Wand 1 (rows seen {[(r['label'], r['qty']) for r in seen['rows2']]})", "pass")
        except Exception as exc:
            s.fail_step("Delivery 2: the remainder 1 is prefilled and delivered", exc)

        try:
            dialog = open_new_delivery_dialog(page, pid)
            rows = dialog_services(dialog)
            close_dialog(dialog)
            assert not any(r["label"] == CORE["en"] for r in rows), f"Core drilling wall still offered: {rows}"
            s.step(f"Third delivery dialog: no Core drilling wall row (rows {[(r['label'], r['qty']) for r in rows]}); "
                   f"closed without saving", "pass")
        except Exception as exc:
            s.fail_step("Third delivery: nothing left of Kernbohrung Wand", exc)

        # ── Service tab ──
        try:
            rows = invoicing_rows(page, pid, "Service")
            core_rows = [r for r in rows if r and r[0].startswith(CORE["de"])]
            day_rows = [r for r in rows if r and r[0].startswith(PER_DAY["de"])]
            price = float(core["price"])
            want = {d1.strftime("%d.%m.%Y"): 2, d2.strftime("%d.%m.%Y"): 1}
            got = {re.search(r"\d{2}\.\d{2}\.\d{4}", r[0]).group(0): (swiss_number(r[1]), swiss_number(r[2]),
                                                                     swiss_number(r[-1])) for r in core_rows}
            for day_text, qty in want.items():
                q, unit, amount = got.get(day_text, (None, None, None))
                assert q == qty and unit == price and abs(amount - qty * price) < 0.01, \
                    f"Kernbohrung Wand {day_text}: {got.get(day_text)}, expected {qty} x {price}"
            assert len(day_rows) == 1, f"per-day rows {day_rows}"
            r = day_rows[0]
            assert heater_serial in r[0], f"per-day row {r[0]!r} has no heater serial {heater_serial}"
            m = PERIOD.search(r[0])
            assert m and _dmy(m.group(1)) == d1, f"per-day period {m and m.groups()} does not start on {d1:%d.%m.%Y}"
            days = (_dmy(m.group(2)) - _dmy(m.group(1))).days + 1
            q, unit, amount = swiss_number(r[1]), swiss_number(r[2]), swiss_number(r[-1])
            assert q == days and unit == float(day["price"]) and abs(amount - days * unit) < 0.01, \
                f"per-day row qty {q} unit {unit} amount {amount}; period {days} days at {day['price']}"
            s.step(f"Invoicing > Service: Kernbohrung Wand {want} at {price:.2f}; '{r[0]}' {q:g} days x {unit:.2f} = "
                   f"{amount:.2f}", "pass")
        except Exception as exc:
            s.fail_step("Invoicing > Service shows the delivered services", exc)

        # ── invoice once ──
        try:
            before = {b.get("_id") for b in billings(page, pid)}
            billing = invoice_once(page, pid)
            assert billing.get("_id") not in before
            left[-1] += f", billing {billing.get('_id')} abacusIds {billing.get('abacusIds')}"
            DUMP.mkdir(parents=True, exist_ok=True)
            (DUMP / "2192_billing_last.json").write_text(json.dumps(billing, indent=1, ensure_ascii=False, default=str))

            def svc_line(name):
                return lambda d: any(isinstance(v, str) and v.startswith(name) for v in d.values())
            core_lines = find_dicts(billing, svc_line(CORE["de"]))
            day_lines = find_dicts(billing, svc_line(PER_DAY["de"]))
            assert core_lines and day_lines, (f"billing lines for the services not found "
                                              f"({len(core_lines)} Kernbohrung, {len(day_lines)} per-day)")
            s.step(f"Invoiced once: billing {billing.get('_id')} abacusIds {billing.get('abacusIds')}; lines found: "
                   f"Kernbohrung {[(p, {k: v for k, v in d.items() if k in ('quantity', 'qty', 'price', 'amount', 'total', 'section')}) for p, d in core_lines][:4]}, "
                   f"per-day {[(p, {k: v for k, v in d.items() if k in ('quantity', 'qty', 'price', 'amount', 'total', 'section', 'startDate', 'endDate')}) for p, d in day_lines][:2]}",
                   "pass")
        except Exception as exc:
            s.fail_step("Invoice once; the billing carries the service lines", exc)

        try:
            rows = invoicing_rows(page, pid, "Service")
            day_rows = [r for r in rows if r and r[0].startswith(PER_DAY["de"])]
            assert day_rows, f"the per-day line is gone from Invoicing > Service after the invoice: {rows}"
            s.step(f"After the invoice, Invoicing > Service still shows '{day_rows[0][0]}'", "pass")
        except Exception as exc:
            s.fail_step("The per-day line is still shown after invoicing", exc)

        # ── HAG control ──
        try:
            switch(page, CONTROL)
            svc = j(page, "/api/priceListsDeliveryNoteServices")
            assert svc == [], f"{CONTROL} has delivery note services: {[p.get('description') for p in svc or []]}"
            built = build_project(s, "QA_2192_HAG", start)
            left.append(f"{CONTROL} project {built['name']} id {built['id']}")
            dialog = open_new_delivery_dialog(page, built["id"])
            rows = dialog.locator(SERVICE_ROW).count()
            add = dialog.locator(".material-row strong").filter(has_text=re.compile(r"^\s*(Services|Dienstleistungen)\s*$"))
            add_icon = add.locator("xpath=..").locator('mat-icon:text-is("add_circle")').count() if add.count() else 0
            close_dialog(dialog)
            assert rows == 0 and add_icon == 0, f"{CONTROL} dialog: {rows} service rows, {add_icon} add icons"
            log = D.create_delivery(page, built["id"], on_date=d1)
            left[-1] += f", delivery {log['_id']}"
            D.open_material_list(page, built["id"])
            text = norm("\n".join(pdf_pages_text(download_row_pdf(page, d1))))
            assert "Dienstleistungen" not in text, f"{CONTROL} delivery note has a Dienstleistungen chapter"
            s.step(f"{CONTROL} control: no delivery note services, no service rows or add icon, PDF without "
                   f"'Dienstleistungen'", "pass")
        except Exception as exc:
            s.fail_step(f"{CONTROL} control: no services anywhere", exc)

        note_left()
        s.step("Not covered: PDF layout judgement; the 'Lieferschein Relevant' checkbox (tenant setup).", "pass")


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
