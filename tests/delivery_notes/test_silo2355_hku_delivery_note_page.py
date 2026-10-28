"""
Test case: The delivery note PDF appends the tenant's terms page in the offer language (SILO-2355)

SILO-2355: HKU delivery notes must carry a second page, Lieferschein_HKU_<LANG>.pdf, in the language
of the offer. HAG already appended Lieferschein_HAG_DE.pdf; SUD appends nothing.

Steps (super_user):
1. HKU: build a fresh Warm Air LE 18 project to Active, create a delivery (project devices + 1 piece
   of a peripheral with stock, "QA2355 HKU Kabel" when it has stock).
2. Offer language DE, EN, FR (Overview edit > Project language, confirm Ok, Save; read back via
   GET /api/proposalsByProject): the row's delivery note PDF has 2 pages and page 2 text equals
   page 1 of /assets/images/pdf_delivery/Lieferschein_HKU_<LANG>.pdf.
3. Confirm + Approve, language DE again: the approved delivery note still has the DE page.
4. HAG control: fresh project, delivery, PDF page 2 equals Lieferschein_HAG_DE.pdf.
5. SUD control: fresh project, delivery, PDF has 1 page.

On the old bug the HKU PDF had 1 page (step 2 fails on the page count).

Known app race (found 2026-10-28, reported as a failing "Finding" step, then retried once so the PDF
check still runs): changing the project language sometimes does not reach the offer, because the
offer update waits for the new language's translations and is cancelled when PUT /api/project closes
the edit form first (EN -> FR failed 4 of 6 times).

Not covered: whether the page looks right (layout); the header "common" delivery PDF, which never
appends the page in any tenant (not changed by the ticket); the signature upload path.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
from utils import delivery_flow as D
from utils.delivery_helper import peripherals_with_stock
from tests.delivery_notes._delivery_notes_helpers import (
    PDF_RETRIES, build_project, download_row_pdf, fetch, norm, offer_language, pdf_pages_text, set_offer_language_retry,
    sign_in, switch,
)

REF = "/assets/images/pdf_delivery/Lieferschein_{tenant}_{lang}.pdf"
DEVICE = {"HKU": "LE 18", "HAG": "S 150", "SUD": "S 150"}
PREFERRED_PERIPHERAL = {"HKU": "QA2355 HKU Kabel"}
test_name = "Delivery note PDF appends the HKU page in the offer language (SILO-2355)"
test_description = ("Builds HKU, HAG and SUD projects with one delivery each and compares the delivery note PDF "
                    "pages with the reference pages the app serves, for HKU in DE, EN and FR.")
test_group = "Delivery Notes"
test_slug = "silo2355_hku_delivery_note_page"


def reference_text(page, tenant, lang):
    return norm(pdf_pages_text(fetch(page, REF.format(tenant=tenant, lang=lang.upper())))[0])


def pick_peripheral(page, tenant):
    stock = peripherals_with_stock(page)
    if not stock:
        raise RuntimeError(f"no peripheral with free stock in {tenant}")
    want = PREFERRED_PERIPHERAL.get(tenant)
    return next((p for p in stock if p["description"] == want), stock[0])


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        left = []
        start = date.today() - timedelta(days=4)
        day = date.today() - timedelta(days=2)

        def note_left():
            s.step("Left on staging: " + ("; ".join(left) or "nothing") + ". No invoice.", "pass")

        def prepare(tenant):
            """Fresh project with one delivery on `day`; returns (pid, log)."""
            built = build_project(s, f"QA_2355_{tenant}", start, device_name=DEVICE[tenant], tenant=tenant)
            left.append(f"{tenant} project {built['name']} id {built['id']}")
            stock = pick_peripheral(page, tenant)
            log = D.create_delivery(page, built["id"], on_date=day, peripherals=[(stock, 1)])
            left[-1] += f" (delivery {log['_id']}, 1x {stock['description']} from {stock['storage_name']})"
            s.step(f"{tenant}: project {built['name']} Active, delivery {day:%d.%m.%Y} with 1x "
                   f"{stock['description']}", "pass")
            return built["id"], log

        def pdf_pages(pid):
            D.open_material_list(page, pid)
            return [norm(t) for t in pdf_pages_text(download_row_pdf(page, day))]

        # ── HKU ──
        try:
            sign_in(s, "HKU")
            pid, log = prepare("HKU")
        except Exception as exc:
            s.fail_step("HKU: log in, build a project and create a delivery", exc)
            note_left()
            return

        for lang in ("de", "en", "fr"):
            try:
                got, first_error = set_offer_language_retry(page, pid, lang)
                if first_error:
                    s.step(f"Finding (app race, not SILO-2355): HKU project language -> {lang.upper()}, Ok, Save: "
                           f"{first_error}; GET /api/lang was still loading when PUT /api/project closed the edit "
                           f"form, so the offer update was cancelled. Second identical attempt stored {got!r}.", "fail")
                ref = reference_text(page, "HKU", lang)
                pages = pdf_pages(pid)
                assert len(pages) == 2, f"the delivery note has {len(pages)} page(s), expected 2"
                assert pages[1] == ref, (f"page 2 differs from Lieferschein_HKU_{lang.upper()}.pdf: "
                                         f"{pages[1][:120]!r} vs {ref[:120]!r}")
                s.step(f"HKU offer language {got!r} (read back): 2 pages, page 2 = Lieferschein_HKU_{lang.upper()}.pdf", "pass")
            except Exception as exc:
                s.fail_step(f"HKU offer language {lang.upper()}: page 2 is the HKU {lang.upper()} page", exc)

        try:
            D.confirm_and_approve(page, pid, log["_id"])
            got, first_error = set_offer_language_retry(page, pid, "de")
            if first_error:
                s.step(f"Finding (app race): project language -> DE needed a second Save ({first_error})", "fail")
            pages = pdf_pages(pid)
            ref = reference_text(page, "HKU", "de")
            assert len(pages) == 2 and pages[1] == ref, f"{len(pages)} page(s); page 2 equals HKU DE: {pages[-1] == ref}"
            s.step(f"HKU approved delivery, offer language {got!r}: 2 pages, page 2 = Lieferschein_HKU_DE.pdf", "pass")
        except Exception as exc:
            s.fail_step("HKU approved delivery note keeps the DE page", exc)

        # ── HAG control ──
        try:
            switch(page, "HAG")
            pid, _ = prepare("HAG")
            lang = offer_language(page, pid)
            pages = pdf_pages(pid)
            ref = reference_text(page, "HAG", "de")
            assert len(pages) == 2, f"the HAG delivery note has {len(pages)} page(s), expected 2"
            assert pages[1] == ref, f"page 2 differs from Lieferschein_HAG_DE.pdf: {pages[1][:120]!r}"
            hku = {reference_text(page, "HKU", x) for x in ("de", "en", "fr")}
            assert not (set(pages) & hku), "an HKU page is in the HAG delivery note"
            s.step(f"HAG control (offer language {lang!r}): 2 pages, page 2 = Lieferschein_HAG_DE.pdf, no HKU page", "pass")
        except Exception as exc:
            s.fail_step("HAG control: page 2 is the HAG page", exc)

        # ── SUD control ──
        try:
            switch(page, "SUD")
            pid, _ = prepare("SUD")
            pages = pdf_pages(pid)
            assert len(pages) == 1, f"the SUD delivery note has {len(pages)} pages, expected 1"
            s.step("SUD control: the delivery note has 1 page", "pass")
        except Exception as exc:
            s.fail_step("SUD control: no extra page", exc)

        if PDF_RETRIES:
            s.step(f"Note: {len(PDF_RETRIES)} pdf click(s) gave no download within 60 s and were clicked again "
                   f"(row date, console errors): {PDF_RETRIES}", "pass")
        note_left()
        s.step("Not covered: page layout, the header common delivery PDF (never appends a page), the signature "
               "upload path.", "pass")


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
