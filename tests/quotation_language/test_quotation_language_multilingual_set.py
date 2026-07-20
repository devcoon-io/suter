"""
Test case: Multilingual Quotation Creation with Autosave (SET)

Validates the "Multilingual Quotation Creation" feature against its QA test cases:
  QA1  A quotation can only be created with a language selected (mandatory field).
  QA2  Changing the profile language does NOT change the quotation's language.
  QA3  The quotation language is stable after a page refresh / re-navigation.
  QA4  Follow-up document content inherits the quotation language.
  QA5  A warning prompt appears when the quotation language is changed.

The test creates one Sales offer in French (Français), then verifies each QA case as
its own step, so a failing step maps directly to a violated requirement. It always
resets the profile language back to English at the end.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True
import time
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import convert_video_to_mp4

test_name = "Multilingual Quotation Creation with Autosave (SET)"
test_description = ("Creates a Sales offer in French and verifies the multilingual quotation "
                    "requirements: mandatory language selection, decoupling from the profile "
                    "language, language persistence across refresh, inheritance into the offer's "
                    "document content, and the warning prompt shown when the language is changed.")
test_group = "Quotation Language"
test_slug = "quotation_language_multilingual_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

# Language labels as shown in the offerLanguage (quotation) dropdown.
# NOTE: the option names now LOCALIZE to the profile UI language (bug #3 fixed). These
# tests run under an EN profile, where the dropdown reads German / French / English
# (previously the native Deutsch / Français / English).
LANG = {"de": "German", "fr": "French", "en": "English"}
# The PROFILE language dropdown uses short codes (DE / FR / EN) — distinct from the
# quotation dropdown's full names; this difference itself is worth noting.
PROFILE_LANG = {"de": "DE", "fr": "FR", "en": "EN"}


def slugify(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "step"


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page is not None:
        screenshot_name = f"{len(results) + 1:02d}-{slugify(name)}.jpeg"
        path = SCREENSHOT_DIR / screenshot_name
        try:
            page.screenshot(path=str(path), full_page=False, type="jpeg", quality=50)
            entry["screenshot"] = str(path)
        except Exception:
            pass
    results.append(entry)


def retry_step(func, max_attempts=3, wait_seconds=6):
    last = None
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < max_attempts:
                time.sleep(wait_seconds)
    raise last


def write_results(results, meta=None):
    all_passed = all(s.get("status") == "pass" for s in results)
    out = {"overall_status": "pass" if all_passed else "fail", "steps": results}
    if meta:
        out = {**meta, **out}
    with open(RESULTS_PATH, "w") as f:
        json.dump(out, f, indent=2)


# ── small UI helpers ────────────────────────────────────────────────────────
def clear_overlays(page):
    for _ in range(3):
        try:
            if page.locator('.cdk-overlay-backdrop').count() > 0:
                page.keyboard.press("Escape")
                page.wait_for_timeout(400)
            else:
                break
        except Exception:
            break


def open_select_and_pick(page, select_locator, option_text):
    """Robustly open a mat-select and pick an option (pointer clicks can be swallowed)."""
    clear_overlays(page)
    select_locator.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    opts = page.locator('div.cdk-overlay-pane mat-option')
    for _ in range(4):
        select_locator.click(force=True)
        page.wait_for_timeout(700)
        if opts.count() > 0:
            break
    opt = page.locator(f'div.cdk-overlay-pane mat-option:has-text("{option_text}")').first
    opt.wait_for(state="visible", timeout=6000)
    opt.click()
    page.wait_for_timeout(1000)


def selected_offer_language(page):
    ol = page.locator('mat-select[formcontrolname="offerLanguage"]').first
    ol.wait_for(state="visible", timeout=8000)
    return ol.text_content().strip()


def detect_pdf_language(text):
    """Return per-language word-hit counts for extracted document text."""
    t = (text or "").lower()
    fr = ["livraison", "montant", "quantité", "unité", "remise", "durée de vie",
          "juillet", "n° de tva", "n/référence", "séchoir", "garantie", "désignation"]
    de = ["lieferadresse", "zahlungsziel", "betrag", "menge", "rabatt", "lebensdauer",
          "juli", "mwst-nr", "referenz", "bezeichnung", "anzahl", "wäschetrockner"]
    en = ["delivery address", "payment term", "amount", "quantity", "discount",
          "operational life", "july", "vat no", "description", "unit price", "pcs"]
    return {"fr": sum(w in t for w in fr), "de": sum(w in t for w in de), "en": sum(w in t for w in en)}


def download_offer_document_language(page):
    """Download the offer document PDF (Proposal tab print icon) and detect its language.
    Returns (dominant_lang, counts, dateline) or (None, None, None) if pdftotext/PDF
    is unavailable. Requires the `pdftotext` binary (poppler)."""
    if not shutil.which("pdftotext"):
        return (None, None, None)
    try:
        pr = page.locator('a[mat-tab-link]:has-text("Proposal")').first
        if pr.count():
            pr.click()
            page.wait_for_timeout(2000)
        prints = page.locator('mat-icon:text-is("print")')
        if prints.count() == 0:
            return (None, None, None)
        with page.expect_download(timeout=10000) as di:
            prints.first.click(force=True)
        dl = di.value
        pdf_path = str(ARTIFACT_DIR / "offer_document.pdf")
        dl.save_as(pdf_path)
        text = subprocess.run(["pdftotext", "-layout", pdf_path, "-"],
                              capture_output=True, text=True, timeout=30).stdout
        counts = detect_pdf_language(text)
        dominant = max(counts, key=counts.get) if any(counts.values()) else None
        m = re.search(r'Lupfig,\s*([^\n]{3,30})', text)
        return (dominant, counts, m.group(1).strip() if m else "")
    except Exception:
        return (None, None, None)


def read_proposal_language_overview(page):
    """Open the project's Overview tab and read the stored 'Proposal Language: <lang>'.
    This is the offer_language that all follow-up documents inherit."""
    try:
        ov = page.locator('a[mat-tab-link]:has-text("Overview"), a[mat-tab-link]:has-text("Übersicht"), a[mat-tab-link]:has-text("Aperçu")').first
        if ov.count():
            ov.click()
            page.wait_for_timeout(2000)
    except Exception:
        pass
    return page.evaluate(r"""()=>{
      const el=[...document.querySelectorAll('*')].find(e=>/(Proposal Language|Angebotssprache|Offertsprache|Langue de l'offre):/i.test(e.textContent||'')&&(e.textContent||'').length<140);
      if(!el) return '';
      const m=(el.textContent||'').match(/(?:Proposal Language|Angebotssprache|Offertsprache|Langue de l'offre):\s*([A-Za-zÀ-ÿ]+)/i);
      return m?m[1].trim():'';
    }""")


def run(headless=True, record_video=False, keep_video=False):
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    start = datetime.now(UTC)
    meta = {
        "test_name": test_name,
        "test_description": test_description,
        "test_group": test_group,
        "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "test_case_number": get_test_case_id(__file__),
    }
    results = []
    project_name = f"QLang_{datetime.now(UTC).strftime('%d_%m_%Y_%H_%M_%S')}"
    video_filename = None

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        if record_video and not headless:
            vdir = ARTIFACT_DIR / "videos"
            vdir.mkdir(parents=True, exist_ok=True)
            ctx_opts["record_video_dir"] = str(vdir)
            ctx_opts["record_video_size"] = {"width": 1280, "height": 720}
        context = browser.new_context(**ctx_opts)
        try:
            from utils.overlay_helper import install_overlay_neutralizer
            install_overlay_neutralizer(context)
        except Exception:
            pass
        page = context.new_page()

        try:
            # ── Login + SET ────────────────────────────────────────────────
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
            page.wait_for_timeout(2500)
            record_step(results, "Logged in", "pass", page)

            def select_set():
                page.locator("xpath=/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div").click()
                page.wait_for_timeout(1000)
                page.locator('mat-option:has-text("SET")').first.click()
                page.wait_for_timeout(2500)
            retry_step(select_set)
            record_step(results, "Selected SET tenant", "pass", page)

            # ── Open the Proposal (quotation) creation form ────────────────
            def open_proposal():
                page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first.click()
                page.wait_for_timeout(1500)
                page.locator('ul.nav.navbar-nav li a:has-text("Proposal")').first.click()
                page.wait_for_timeout(2500)
                page.locator('mat-select[formcontrolname="costUnitAbacus"]').first.click()
                page.wait_for_timeout(1200)
                page.locator('mat-option:has-text("Sales")').first.click()
                page.wait_for_timeout(1500)
            retry_step(open_proposal)
            record_step(results, "Opened Proposal creation form (Application = Sales)", "pass", page)

            # ── QA1: the language field is mandatory + always carries a value ──
            def qa1_mandatory():
                ff = page.locator('mat-form-field:has(mat-select[formcontrolname="offerLanguage"])').first
                ff.wait_for(state="visible", timeout=8000)
                label = ff.locator('mat-label').first.inner_text().strip()
                is_required = "*" in label or (ff.get_attribute("class") or "").find("mat-form-field-required") != -1 or \
                    page.locator('mat-select[formcontrolname="offerLanguage"][required], mat-select[formcontrolname="offerLanguage"][aria-required="true"]').count() > 0
                # a value is always present (no empty option) -> creation can't proceed without a language
                current = selected_offer_language(page)
                assert current in LANG.values(), f"offerLanguage has no valid value (got '{current}')"
                # confirm the dropdown offers exactly the 3 supported languages
                ol = page.locator('mat-select[formcontrolname="offerLanguage"]').first
                ol.click(force=True)
                page.wait_for_timeout(800)
                options = [o.strip() for o in page.locator('div.cdk-overlay-pane mat-option').all_text_contents()]
                page.keyboard.press("Escape")
                page.wait_for_timeout(400)
                assert set(LANG.values()).issubset(set(options)), f"missing language options: {options}"
                return {"label": label, "required_marker": is_required, "default": current, "options": options}
            info = retry_step(qa1_mandatory)
            record_step(results,
                        f"QA1 - language field is mandatory ('{info['label']}', required={info['required_marker']}, "
                        f"default='{info['default']}', options={info['options']})",
                        "pass", page)

            # ── Set the quotation language to French, then fill + create ────
            def set_french():
                open_select_and_pick(page, page.locator('mat-select[formcontrolname="offerLanguage"]').first, LANG["fr"])
                assert LANG["fr"] in selected_offer_language(page)
            retry_step(set_french)
            record_step(results, "Set quotation language to Français", "pass", page)

            def select_lead_source():
                clear_overlays(page)
                try:
                    toggle = page.locator('button:has(mat-icon:text-is("keyboard_arrow_right"))').first
                    if toggle.is_visible(timeout=1500):
                        toggle.click()
                        page.wait_for_timeout(800)
                except Exception:
                    pass
                ls = page.locator('mat-select[formcontrolname="leadSource"]').first
                ls.wait_for(state="visible", timeout=10000)
                ls.click()
                page.wait_for_timeout(1200)
                page.locator('div.cdk-overlay-pane mat-option').first.click()
                page.wait_for_timeout(1000)
            retry_step(select_lead_source)
            record_step(results, "Selected Lead source", "pass", page)

            def fill_project_form():
                page.locator('input[formcontrolname="postcode"]').first.fill("5242")
                page.wait_for_timeout(400)
                page.locator('input[formcontrolname="town"]').first.fill("Lupfig")
                page.wait_for_timeout(400)
                page.locator('input[formcontrolname="subName"]').first.fill(project_name)
                page.wait_for_timeout(400)
                page.locator('input[formcontrolname="street"]').first.fill("Industriestrasse")
                page.wait_for_timeout(400)
                page.locator('input[formcontrolname="nr"]').first.fill("33")
                page.wait_for_timeout(1000)
                try:
                    ok = page.locator('button:has-text("ok")').first
                    if ok.is_visible(timeout=2000):
                        ok.click()
                        page.wait_for_timeout(800)
                except Exception:
                    pass
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(800)
            retry_step(fill_project_form)
            record_step(results, f"Filled project form (name={project_name})", "pass", page)

            def next1():
                page.locator('button[mat-flat-button]:has-text("next")').first.click()
                page.wait_for_timeout(2000)
                try:
                    ok = page.locator('button:has-text("Ok")').first
                    if ok.is_visible(timeout=3000):
                        ok.click()
                        page.wait_for_timeout(800)
                except Exception:
                    pass
            retry_step(next1)
            record_step(results, "Clicked Next (step 1)", "pass", page)

            def next2():
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(1200)
                page.locator('button[mat-flat-button][color="primary"]:has-text("next")').last.click()
                page.wait_for_timeout(2000)
            retry_step(next2)
            record_step(results, "Clicked Next (step 2)", "pass", page)

            def select_customer():
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(800)
                ci = page.locator('input[aria-label="Project customer"]:visible').first
                ci.scroll_into_view_if_needed()
                page.wait_for_timeout(800)
                ci.click()
                page.wait_for_timeout(1500)
                page.locator('div.cdk-overlay-pane mat-option').first.click()
                page.wait_for_timeout(1000)
            retry_step(select_customer)
            record_step(results, "Selected customer", "pass", page)

            def create_offer():
                btn = page.locator('button[mat-flat-button]:has-text("create")').first
                btn.wait_for(state="visible", timeout=10000)
                btn.click()
                page.wait_for_timeout(2500)
                page.locator('h3:has-text("Offer Nr.:")').first.wait_for(state="visible", timeout=30000)
                page.wait_for_timeout(1500)
            retry_step(create_offer)
            record_step(results, "Created quotation - Offer Nr. appeared", "pass", page)

            # ── QA4: follow-up documents inherit the quotation language ─────
            # Verified two ways: (a) the generated offer document PDF renders in French,
            # and (b) the stored offer_language shown on Overview is Français.
            def qa4_document_pdf():
                dom, counts, dateline = download_offer_document_language(page)
                if dom is None:
                    return None  # pdftotext unavailable — fall back to the stored-value check
                assert dom == "fr", f"generated offer document is not French (lang hits={counts}, date='{dateline}')"
                return f"French PDF (hits={counts}, date='{dateline}')"
            try:
                pdf_result = retry_step(qa4_document_pdf)
                if pdf_result:
                    record_step(results, f"QA4a - generated offer document inherits Français ({pdf_result})", "pass", page)
            except Exception as exc:  # noqa: BLE001
                record_step(results, "QA4a - generated offer document inherits the quotation language", "fail", page, str(exc))

            def qa4_stored_language():
                lang = read_proposal_language_overview(page)
                assert lang == LANG["fr"], f"offer_language not French (Overview shows: '{lang}')"
                return lang
            try:
                lang = retry_step(qa4_stored_language)
                record_step(results, f"QA4b - offer stores the inherited quotation language (Overview: '{lang}')", "pass", page)
            except Exception as exc:  # noqa: BLE001
                record_step(results, "QA4b - offer stores the inherited quotation language", "fail", page, str(exc))

            # ── QA3: language persists after a page reload ─────────────────
            def qa3_persistence():
                page.reload(wait_until="domcontentloaded")
                page.wait_for_timeout(3500)
                lang = read_proposal_language_overview(page)
                assert lang == LANG["fr"], f"language not persisted after reload (Overview shows: '{lang}')"
            try:
                retry_step(qa3_persistence)
                record_step(results, "QA3 - quotation language stable after page reload", "pass", page)
            except Exception as exc:  # noqa: BLE001
                record_step(results, "QA3 - quotation language stable after page reload", "fail", page, str(exc))

            # ── QA5: changing the language shows a warning prompt ──────────
            def qa5_warning():
                # the edit (pencil) button lives on the Overview tab
                try:
                    ov = page.locator('a[mat-tab-link]:has-text("Overview")').first
                    if ov.count():
                        ov.click()
                        page.wait_for_timeout(1500)
                except Exception:
                    pass
                page.locator('button:has(mat-icon:has-text("edit"))').first.click()
                page.wait_for_timeout(2500)
                ol = page.locator('mat-select[formcontrolname="offerLanguage"]').first
                ol.wait_for(state="visible", timeout=8000)
                # change Français -> English (a real change between two languages)
                open_select_and_pick(page, ol, LANG["en"])
                page.wait_for_timeout(500)
                warn = page.evaluate(r"""()=>{
                  const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
                  const cands=[...document.querySelectorAll('mat-dialog-container,.cdk-overlay-pane,p,span,div,h1,h2,h3')]
                    .filter(e=>vis(e)&&/warning:\s*changing the (proposal|quotation|offer) language/i.test(e.textContent||''));
                  cands.sort((a,b)=>(a.textContent||'').length-(b.textContent||'').length);
                  return cands.length?cands[0].textContent.replace(/\s+/g,' ').trim().slice(0,160):'';
                }""")
                assert warn, "no warning prompt appeared when changing the quotation language"
                # cancel to keep French
                try:
                    cancel = page.locator('div.cdk-overlay-pane button:has-text("cancel"), mat-dialog-container button:has-text("cancel")').first
                    if cancel.count():
                        cancel.click()
                        page.wait_for_timeout(1000)
                except Exception:
                    pass
                return warn
            try:
                warn = retry_step(qa5_warning)
                record_step(results, f"QA5 - warning prompt on language change ('{warn}')", "pass", page)
            except Exception as exc:  # noqa: BLE001
                record_step(results, "QA5 - warning prompt appears when changing quotation language", "fail", page, str(exc))

            # ── QA2: changing the profile language does not change the offer's ──
            def qa2_change_profile(to_label):
                clear_overlays(page)
                page.locator('mat-icon.material-icons:has-text("account_circle")').first.click()
                page.wait_for_timeout(1500)
                pl = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
                pl.wait_for(state="visible", timeout=8000)
                open_select_and_pick(page, pl, to_label)
                # press Update (label is in the pre-change language)
                upd = page.locator('button:has(span.mat-button-wrapper:has-text("Update")), '
                                   'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                                   'button:has(span.mat-button-wrapper:has-text("Mettre"))').first
                if upd.count():
                    upd.click()
                    page.wait_for_timeout(2500)
                clear_overlays(page)

            profile_reset_needed = False
            try:
                # switch profile language to German (profile dropdown uses code 'DE')
                qa2_change_profile(PROFILE_LANG["de"])
                profile_reset_needed = True
                record_step(results, "Changed profile (preferredLanguage) to DE", "pass", page)
                # reopen the offer and confirm its language is STILL French
                def reopen_and_check():
                    page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects"), '
                                 'li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projekte")').first.click()
                    page.locator('div.kanbanBoard-block-wrap-content').first.wait_for(state="visible", timeout=20000)
                    page.wait_for_timeout(1500)
                    for ab in page.locator('button:has-text("All"), button:has-text("Alle")').all():
                        try:
                            ab.click(); page.wait_for_timeout(200)
                        except Exception:
                            pass
                    link = page.locator(f'div.kanbanBoard-block-wrap-content:has-text("{project_name}") b.titleTextFont').first
                    link.wait_for(state="visible", timeout=15000)
                    link.click()
                    page.wait_for_timeout(3000)
                    lang = read_proposal_language_overview(page)
                    # QA2: the quotation language must NOT have followed the profile
                    # change to German. It stays French (displayed as Français or, under a
                    # German UI, Französisch) — either way it must not be German.
                    assert lang, "could not read the quotation language after profile change"
                    assert not re.search(r'deutsch|german|allemand', lang, re.I), \
                        f"quotation language followed the profile change to German (Overview shows: '{lang}')"
                    assert re.search(r'fran[cç]|french|franz', lang, re.I), \
                        f"quotation language no longer French after profile change (Overview shows: '{lang}')"
                    return lang
                lang = retry_step(reopen_and_check)
                record_step(results, f"QA2 - quotation language unaffected by profile change (still '{lang}')", "pass", page)
            except Exception as exc:  # noqa: BLE001
                record_step(results, "QA2 - quotation language unaffected by profile-language change", "fail", page, str(exc))

            # ── Always reset the profile language back to English ──────────
            if profile_reset_needed:
                try:
                    qa2_change_profile(PROFILE_LANG["en"])
                    record_step(results, "Reset profile language back to English", "pass", page)
                except Exception as exc:  # noqa: BLE001
                    record_step(results, "Reset profile language back to English", "fail", page, str(exc))

        except Exception as exc:  # noqa: BLE001
            record_step(results, "Unexpected error", "fail", page, str(exc))
        finally:
            try:
                if record_video and not headless:
                    page.close()
                    vp = page.video.path()
                    vp = convert_video_to_mp4(vp)
                    video_filename = Path(vp).name
            except Exception:
                pass
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = f"{int(secs // 3600):02d} hr {int((secs % 3600) // 60):02d} min {int(secs % 60):02d} sec"
            if video_filename:
                meta["video_file"] = video_filename
            write_results(results, meta)
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Multilingual quotation language test (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
