"""
Test case: HKU offer footer carries the new rental-terms wording (SILO-2173 / SUP-445)

The last section of the HKU offer had to be replaced with new German rental-terms wording, inserted
VERBATIM and NOT translated. Dev (Andrii, 23.07.2026): "I updated the highlighted text only for HKU
tenant. I kept the original German text version for any selected language."

So three things must hold:
  1. an HKU offer PDF contains all four new paragraphs, verbatim
  2. the wording stays GERMAN whichever offer language is selected (de / fr / en)
  3. the wording is HKU-only — a control tenant's offer must NOT contain it

Creates Sales quotations on HKU (one per language) and reads the generated offer PDF with
`pdftotext`, then creates one control offer on another tenant. Requires `pdftotext`; without it the
test reports a hard skip rather than guessing.

Whitespace and line breaks in a PDF are unreliable, so each paragraph is compared after collapsing
runs of whitespace. The '§' and German umlauts are compared as-is — a mangled character means the
text was not inserted verbatim, which is exactly what this test is for.
"""
import argparse
import json
import re
import subprocess
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import sync_playwright
from tests.quotation_language import quotation_lang_helpers as H

test_name = "HKU offer footer carries the new rental-terms wording (SILO-2173)"
test_description = ("The HKU offer must end with the new German rental-terms wording, inserted "
                    "verbatim and kept in German for every selected offer language, and must not "
                    "appear on other tenants. Creates Sales quotations on HKU in de/fr/en, reads "
                    "each generated offer PDF with pdftotext, and checks a control tenant.")
test_group = "Quotation Language"
test_slug = "offer_footer_text_hku"
TENANT = "HKU"
CONTROL_TENANT = "SET"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

# The required text, exactly as specified in SILO-2173 (German, do not translate).
PARAGRAPHS = [
    ("rolling extension / § 545 BGB",
     "Wird der Mietvertrag nicht zum Ablauf der Mindestmietzeit gekündigt, so verlängert er "
     "sich abweichend von § 545 BGB nicht auf unbestimmte Zeit, sondern auf rollierender Basis, "
     "jeweils um einen Tag und zu dem jeweils zu dieser Zeit anwendbaren Mietzins. Während der "
     "Mindestmietdauer ist der Mietvertrag nicht ordentlich kündbar."),
    ("AGB reference + link",
     "Es gelten unsere Allgemeinen Geschäftsbedingungen, welche Sie unter "
     "https://www.heizkurier.de/agb-miete einsehen oder auf Wunsch anfordern können."),
    ("delivery/return conditions",
     "Um eine reibungslose Anlieferung und Rückholung unserer Mietgegenstände zu "
     "gewährleisten, beachten Sie bitte die notwendigen Voraussetzungen gemäß unseren "
     "Allgemeinen Geschäftsbedingungen."),
    ("sign-off", "Mit freundlichen Grüßen"),
]
# The sentence the new wording REPLACES (red arrow in the ticket's image001.png). It must be gone
# from HKU offers — new text present but old text also still there would mean nothing was replaced.
# It legitimately remains on other tenants, which is what the control offer checks.
OLD_SENTENCE = "Verfügbarkeit von Geräten sowie Montagekapazitäten vorbehalten."
OFFER_DOC_INDEX = 1          # 0 = order confirmation, 1 = offer


def _slug(v):
    v = re.sub(r"[^a-z0-9]+", "-", (v or "").lower()).strip("-")
    return v or "step"


def norm(s):
    """Collapse whitespace so PDF line wrapping does not break comparison."""
    return re.sub(r"\s+", " ", (s or "")).strip()


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page is not None:
        try:
            path = SCREENSHOT_DIR / f"{len(results)+1:02d}-{_slug(name)}.jpeg"
            page.screenshot(path=str(path), full_page=False, type="jpeg", quality=45)
            entry["screenshot"] = str(path)
        except Exception:
            pass
    results.append(entry)


def write_results(results, meta=None):
    ok = all(s.get("status") == "pass" for s in results)
    out = {"overall_status": "pass" if ok else "fail", "steps": results}
    if meta:
        out = {**meta, **out}
    with open(RESULTS_PATH, "w") as f:
        json.dump(out, f, indent=2)


def pdf_text(path):
    return subprocess.run(["pdftotext", "-layout", str(path), "-"],
                          capture_output=True, text=True, timeout=30).stdout


def make_offer_and_read(page, tenant, code, artifact_dir):
    """Create a Sales offer in `code` and return (pdf_text, offer_name, skip_reason)."""
    name = f"Footer{tenant}{code.upper()}_{datetime.now(UTC).strftime('%d%m%Y_%H%M%S')}"
    try:
        H.retry(lambda: H.open_proposal_sales(page))
        H.retry(lambda: H.set_offer_language(page, code))
        if not H.sales_product_available(page):
            return None, name, "no Sales product configured for this tenant (Objects: None)"
        H.retry(lambda: H.create_sales_offer(page, name))
    except Exception as exc:  # noqa: BLE001
        body = ""
        try:
            body = page.evaluate("()=>document.body.innerText")
        except Exception:
            pass
        if not H.project_customers_available(page):
            return None, name, "no project customers configured for this tenant"
        if "Google route unsuccessful" in body:
            return None, name, "address route geocoding failed ('Google route unsuccessful')"
        return None, name, f"offer creation failed: {str(exc)[:160]}"

    pdf_path = artifact_dir / f"{tenant}_{code}_offer.pdf"
    fn = H.download_document(page, OFFER_DOC_INDEX, pdf_path)
    if not fn:
        return None, name, "offer PDF not available for download"
    return pdf_text(pdf_path), name, None


def check_paragraphs(text):
    """Return (missing, present) label lists for the required paragraphs."""
    body = norm(text)
    missing = [label for label, para in PARAGRAPHS if norm(para) not in body]
    present = [label for label, para in PARAGRAPHS if norm(para) in body]
    return missing, present


def run(headless=True, record_video=False, keep_video=False):
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    start = datetime.now(UTC)
    meta = {"test_name": test_name, "test_description": test_description, "test_group": test_group,
            "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"),
            "test_case_number": get_test_case_id(__file__)}
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless,
                                    args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}, "accept_downloads": True} \
            if headless else {"no_viewport": True, "accept_downloads": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()
        try:
            if not H.pdftotext_available():
                record_step(results,
                            "SKIP - pdftotext is not installed, so the offer PDF body cannot be "
                            "read. Install poppler-utils and re-run; this test deliberately does "
                            "not guess from the UI.", "fail")
                raise RuntimeError("pdftotext missing")

            H.login(page)
            H.select_tenant(page, TENANT)
            record_step(results, f"Logged in and selected {TENANT}", "pass", page)

            verified_any = False
            for code in H.LANG_ORDER:                      # de, fr, en
                label = H.LANG_LABEL[code]
                text, name, skip = make_offer_and_read(page, TENANT, code, ARTIFACT_DIR)
                if skip:
                    record_step(results,
                                f"{TENANT}/{label}: SKIP - {skip}. The footer wording could not be "
                                f"verified for this language.", "fail", page)
                    continue
                missing, present = check_paragraphs(text)
                old_still_there = norm(OLD_SENTENCE) in norm(text)
                verified_any = True
                if missing:
                    record_step(results,
                                f"FAIL - {TENANT} offer ({label}, {name}): the new rental-terms "
                                f"wording is incomplete. Missing paragraph(s): {missing}. "
                                f"Present: {present}.", "fail", page)
                elif old_still_there:
                    record_step(results,
                                f"FAIL - {TENANT} offer ({label}, {name}) has the new wording but "
                                f"the replaced sentence is STILL present: {OLD_SENTENCE!r}. The old "
                                f"text was added to rather than replaced.", "fail", page)
                else:
                    extra = (" — and it stays German as required"
                             if code != "de" else "")
                    record_step(results,
                                f"{TENANT} offer ({label}, {name}) contains all "
                                f"{len(PARAGRAPHS)} new paragraphs verbatim and the replaced "
                                f"sentence is gone{extra}", "pass", page)

            if not verified_any:
                record_step(results,
                            f"{TENANT}: the footer could not be verified in ANY language — see the "
                            f"skips above. This is a tenant-data gap, not evidence about the text.",
                            "fail", page)

            # ---- control: the HKU wording must not leak to another tenant ----
            H.select_tenant(page, CONTROL_TENANT)
            record_step(results, f"Switched to control tenant {CONTROL_TENANT}", "pass", page)
            text, name, skip = make_offer_and_read(page, CONTROL_TENANT, "de", ARTIFACT_DIR)
            if skip:
                record_step(results,
                            f"{CONTROL_TENANT}: SKIP - {skip}. Tenant scoping of the new wording "
                            f"was not verified.", "fail", page)
            else:
                _, present = check_paragraphs(text)
                if present:
                    record_step(results,
                                f"FAIL - the HKU-only wording also appears on {CONTROL_TENANT} "
                                f"(offer {name}): {present}. The change was supposed to be scoped "
                                f"to HKU.", "fail", page)
                else:
                    record_step(results,
                                f"{CONTROL_TENANT} offer ({name}) does NOT contain the HKU wording "
                                f"— change is correctly tenant-scoped", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Unexpected error", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = (f"{int(secs//3600):02d} hr {int((secs%3600)//60):02d} min "
                                f"{int(secs%60):02d} sec")
            write_results(results, meta)
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="HKU offer footer wording (SILO-2173)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
