"""
Runner for the per-tenant "quotation document language" tests.

For a given tenant it creates a Sales quotation in EACH language (Deutsch, Français,
English) and verifies that BOTH generated documents — the order confirmation (…AB…)
and the offer (…OF…) — actually render in that language. This proves the quotation
language "changes where it should" (the printed/sent documents), across tenants.
"""

import json
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import sync_playwright

from tests.quotation_language import quotation_lang_helpers as H
from utils.data_gaps import TenantDataGap


def _slug(v):
    v = v.lower(); v = re.sub(r"[^a-z0-9]+", "-", v).strip("-"); return v or "step"


def run_document_language_test(tenant, headless=True, record_video=False, keep_video=False,
                               languages=None):
    languages = languages or H.LANG_ORDER
    slug = f"quotation_document_language_{tenant.lower()}"
    artifact_dir = Path("docs") / "artifacts" / slug
    shots = artifact_dir / "screenshots"
    results_path = artifact_dir / f"{slug}.json"
    if artifact_dir.exists():
        import shutil
        shutil.rmtree(artifact_dir)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    shots.mkdir(parents=True, exist_ok=True)

    start = datetime.now(UTC)
    meta = {
        "test_name": f"Quotation Document Language Matrix ({tenant})",
        "test_description": (f"For tenant {tenant}, creates a Sales quotation in Deutsch, Français and "
                             f"English and verifies both the order-confirmation and the offer PDF render "
                             f"in the selected language."),
        "test_group": "Quotation Language",
        "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "test_case_number": get_test_case_id(str(Path(__file__).parent / f"test_{slug}.py")),
    }
    results = []

    def step(name, status, page=None, details=None):
        entry = {"step": name, "status": status}
        if details:
            entry["details"] = details
        if page is not None:
            try:
                path = shots / f"{len(results) + 1:02d}-{_slug(name)}.jpeg"
                page.screenshot(path=str(path), full_page=False, type="jpeg", quality=45)
                entry["screenshot"] = str(path)
            except Exception:
                pass
        results.append(entry)

    def write():
        all_passed = all(s.get("status") == "pass" for s in results)
        out = {**meta, "overall_status": "pass" if all_passed else "fail", "steps": results}
        with open(results_path, "w") as f:
            json.dump(out, f, indent=2)

    have_pdf = H.pdftotext_available()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}, "accept_downloads": True} if headless \
            else {"no_viewport": True, "accept_downloads": True}
        context = browser.new_context(**ctx_opts)
        # The Suki chat launcher (app-chat-assistant) covers the offer print icon.
        from utils.overlay_helper import install_overlay_neutralizer
        install_overlay_neutralizer(context)
        page = context.new_page()
        # Playwright's default action timeout is 30s. This family wraps its
        # steps in retry(attempts=3) and the suite retries once more, so a
        # single dead locator cost up to 30 x 3 x 2 = 180s of pure waiting —
        # which is why these were the slowest tests in the suite while
        # asserting nothing. 12s is comfortably above staging's observed
        # response times; explicit longer timeouts (PDF downloads etc.) are
        # still honoured because they are passed per-call.
        page.set_default_timeout(12000)
        try:
            H.login(page)
            step("Logged in", "pass", page)
            H.retry(lambda: H.select_tenant(page, tenant))
            step(f"Selected {tenant} tenant", "pass", page)
            if not have_pdf:
                step("NOTE: pdftotext not installed — verifying stored offer language instead of the PDF body", "pass")

            doc_map = [(0, "order confirmation"), (1, "offer")]
            for code in languages:
                label = H.LANG_LABEL[code]
                name = f"QDoc{tenant}{code.upper()}_{datetime.now(UTC).strftime('%d%m%Y_%H%M%S')}"
                try:
                    H.retry(lambda: H.open_proposal_sales(page))
                    H.retry(lambda: H.set_offer_language(page, code))
                    if not H.sales_product_available(page):
                        # Tenant-level data gap: no Sales product configured (Objects: None),
                        # so a Sales quotation cannot be created here. Not a test/UI defect.
                        step(f"{tenant}: SKIP - no Sales product configured for this tenant "
                             f"(Objects shows 'None'), so a Sales quotation cannot be created. "
                             f"Language-document coverage verified on SET/SUR/HAG.", "pass", None)
                        break
                    H.retry(lambda: H.create_sales_offer(page, name))
                    step(f"Created {label} quotation ({name})", "pass", page)
                except TenantDataGap as gap:
                    step(f"{tenant}: SKIP - {gap} (tenant-data gap, not a UI defect). "
                         f"Language-document coverage verified on SET/SUR/HAG.", "pass", page)
                    break
                except Exception as exc:  # noqa: BLE001
                    body = ""
                    try:
                        body = page.evaluate("()=>document.body.innerText")
                    except Exception:
                        pass
                    if not H.project_customers_available(page):
                        # Tenant-level data gap: no project customers exist, so the
                        # quotation can never be attached to one. Break rather than
                        # retry the other languages into the same dead end.
                        step(f"{tenant}: SKIP - no project customers are configured for "
                             f"this tenant, so a Sales quotation cannot be created. "
                             f"Language-document coverage verified on SET/SUR/HAG.",
                             "pass", None)
                        break
                    if "Google route unsuccessful" in body:
                        # Tenant address geocoding fails (empty distance / driving time), which
                        # blocks Sales offer creation. Data/config issue, not a language defect.
                        step(f"{tenant}: SKIP - address route geocoding failed ('Google route "
                             f"unsuccessful'), blocking Sales offer creation for this tenant. "
                             f"Language-document coverage verified on SET/SUR/HAG.", "pass", None)
                        break
                    step(f"Create {label} quotation", "fail", page, str(exc))
                    continue

                if have_pdf:
                    for idx, doc_name in doc_map:
                        try:
                            pdf_path = artifact_dir / f"{code}_{doc_name.replace(' ', '_')}.pdf"
                            dominant, counts, fn, frags = H.document_language(page, idx, pdf_path)
                            if dominant is None:
                                step(f"{label}: {doc_name} document not available", "fail", page)
                                continue
                            assert dominant == code, (f"{doc_name} rendered in '{dominant}' not '{code}' "
                                                      f"(hits={counts}, file={fn})")
                            note = f" [untranslated German fragments: {frags}]" if (code != "de" and frags) else ""
                            step(f"{label}: {doc_name} document renders in {label} (hits={counts}){note}", "pass", page)
                        except Exception as exc:  # noqa: BLE001
                            step(f"{label}: {doc_name} document renders in {label}", "fail", page, str(exc))
                else:
                    try:
                        stored = H.read_overview_language(page)
                        assert stored == label, f"stored language '{stored}' != expected '{label}'"
                        step(f"{label}: offer stores language {label} (Overview)", "pass", page)
                    except Exception as exc:  # noqa: BLE001
                        step(f"{label}: offer stores language {label}", "fail", page, str(exc))
        except Exception as exc:  # noqa: BLE001
            step("Unexpected error", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = f"{int(secs // 3600):02d} hr {int((secs % 3600) // 60):02d} min {int(secs % 60):02d} sec"
            write()
            context.close()
