"""
Test case: EBR invoice lines sent to Abacus start with the article number (SILO-2371, partly)

Read-only. SILO-2371 asks that EBR invoices in Abacus show the EBR article. The app sends the article
as the first word of each line text (createBillingReport: `Text` = first 80 characters, 77 + "..."
when longer; full text in TextPlain.TextExternal; priceStructure.withArticleNumber), and stores it as
`record.article`. GET /api/billings?id=<project> returns exactly the records that were booked, one
Abacus booking per record (abacusIds).

Checks on the existing EBR project "Test Rechnungswesen Abrechnung" (6a9e5d508d6fa9935b2333b8):
- every record with an article has a text that starts with "<article> ";
- every invoice with records has as many abacusIds as records (one booking per line);
- the Abacus `Text` per line (text cut to 77 + "..." at 80+ characters) is computed and listed.

Not covered: a fresh EBR invoice (every EBR customer is credit-check RED, so a new project is a
prepayment project and never reaches Active), and what the Abacus invoice form prints (Abacus UI).
Never invoices anything.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
from tests.abacus_transfer._abacus_helpers import billings, project, sign_in

TENANT = "EBR"
PROJECT_ID = "6a9e5d508d6fa9935b2333b8"  # existing EBR data, read only
test_name = "EBR Abacus line text starts with the article number (SILO-2371)"
test_description = ("Reads the booked invoice lines of an existing EBR project and checks that each line "
                    "text starts with its article number and that every line got its own Abacus booking.")
test_group = "Abacus Transfer"
test_slug = "silo2371_ebr_article_text_on_abacus_lines"


def abacus_text(text):
    text = text or ""
    return text if len(text) < 80 else text[:77] + "..."


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        try:
            sign_in(s, TENANT)
            s.step(f"Logged in as super_user, tenant {TENANT} (/api/company alias checked)", "pass")
        except Exception as exc:
            s.fail_step("Log in and switch to EBR", exc)
            return

        try:
            pj = project(page, PROJECT_ID)
            name = pj.get("subName") or pj.get("name")
            bills = billings(page, PROJECT_ID)
            with_records = [b for b in bills if b.get("records")]
            assert with_records, f"project {PROJECT_ID} has no invoice with records ({len(bills)} invoices)"
            s.step(f"Read GET /api/billings for '{name}': {len(bills)} invoice(s), {len(with_records)} with lines", "pass")
        except Exception as exc:
            s.fail_step("Read the EBR project's invoices", exc)
            return

        try:
            bad_counts = [(b.get("_id"), len(b.get("records") or []), len(b.get("abacusIds") or []))
                          for b in with_records if len(b.get("records") or []) != len(b.get("abacusIds") or [])]
            assert not bad_counts, f"invoices whose lines and Abacus bookings differ (id, lines, abacusIds): {bad_counts}"
            s.step("Every invoice with lines has one Abacus booking per line: "
                   + ", ".join(f"{b['_id']} {len(b['records'])}/{len(b['abacusIds'])}" for b in with_records), "pass")
        except Exception as exc:
            s.fail_step("One Abacus booking per invoice line", exc)

        try:
            checked, wrong, lines = 0, [], []
            for b in with_records:
                for r in b["records"]:
                    article = (r.get("article") or "").strip()
                    if not article:
                        continue
                    checked += 1
                    text = r.get("text") or ""
                    if not text.startswith(article + " "):
                        wrong.append((b["_id"], article, text[:80]))
                    lines.append(f"{article}: '{abacus_text(text)}' ({len(text)} chars)")
            assert checked, "no record carries an article, nothing to compare"
            assert not wrong, f"line texts that do not start with their article (invoice, article, text): {wrong}"
            s.step(f"All {checked} lines with an article start with '<article> '", "pass")
            s.step("Abacus Text per line (77 + '...' at 80+ chars): " + " | ".join(lines), "pass")
        except Exception as exc:
            s.fail_step("Line text starts with the article number", exc)

        s.step("Not covered: a fresh EBR invoice (all EBR customers are credit-check RED, prepayment) and "
               "what the Abacus invoice form prints. Read only, nothing created.", "pass")


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
