"""
Shared helpers for the quotation-language document tests.

Provides a reusable flow to: log in, select a tenant, create a Sales quotation in a
chosen language (Deutsch / Français / English), and verify the *generated documents*
(offer + order-confirmation PDFs) actually render in that language.

The document-language check uses the `pdftotext` binary (poppler). If it is not
available the check degrades to reading the stored language on the project Overview tab.
"""

import re
import shutil
import subprocess
import time
from pathlib import Path

from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.data_gaps import TenantDataGap, no_equipment_warning
from utils.offer_equipment_helper import ensure_step_two_equipment

# Quotation-language dropdown labels (full names) keyed by ISO-ish code.
LANG_LABEL = {"de": "Deutsch", "fr": "Français", "en": "English"}
LANG_ORDER = ["de", "fr", "en"]


# ── generic UI helpers ───────────────────────────────────────────────────────
def retry(func, attempts=3, wait=6):
    last = None
    for i in range(1, attempts + 1):
        try:
            return func()
        except TenantDataGap:
            raise  # a proven data gap does not change on a retry
        except Exception as exc:  # noqa: BLE001
            last = exc
            if i < attempts:
                time.sleep(wait)
    raise last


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


# ── login / navigation ───────────────────────────────────────────────────────
def login(page):
    page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
    page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
    page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
    page.locator('button[type="submit"]:has-text("login")').first.click()
    page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
    page.wait_for_timeout(2500)


def select_tenant(page, code):
    """Switch tenant via the shared sidebar switcher (SILO-2339)."""
    from utils.auth_helper import select_tenant as _select
    _select(page, code)


def _hard_clear_overlays(page):
    """Escape + forcibly strip any lingering CDK overlay/backdrop (e.g. left over from a
    PDF download) that would otherwise intercept navigation clicks."""
    clear_overlays(page)
    try:
        page.evaluate("document.querySelectorAll('.cdk-overlay-backdrop').forEach(e=>e.remove())")
    except Exception:
        pass
    page.wait_for_timeout(300)


def open_proposal_sales(page):
    """Open the Proposal (quotation) creation form with Application = Sales."""
    _hard_clear_overlays(page)
    proj = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first
    proj.wait_for(state="visible", timeout=10000)
    proj.click(force=True)
    page.wait_for_timeout(1500)
    prop = page.locator('ul.nav.navbar-nav li a:has-text("Proposal")').first
    prop.wait_for(state="visible", timeout=10000)
    prop.click(force=True)
    page.wait_for_timeout(2500)
    app = page.locator('mat-select[formcontrolname="costUnitAbacus"]').first
    app.wait_for(state="visible", timeout=8000)
    # Use the hardened helper rather than a single click + immediate option
    # click. A lone click frequently fails to open the panel (a lingering CDK
    # backdrop swallows it), and the follow-up click on
    # 'mat-option:has-text("Sales")' then burned Playwright's 30s default
    # timeout — multiplied by retry(attempts=3) and the suite-level retry, that
    # single line was most of this family's 35-minute runtime.
    open_select_and_pick(page, app, "Sales")


def sales_product_available(page):
    """Whether the Sales application has a product/template configured. Some tenants
    (e.g. SUD, E4R) have none — the Objects section shows 'None' and no Sales quotation
    can be created there. Returns False in that case."""
    try:
        mt = page.locator('mat-select[formcontrolname="mainTemplate"]').first
        if mt.count() == 0:
            return True  # no explicit template control on this form — assume creatable
        val = (mt.text_content() or "").strip()
        return val not in ("", "None", "Keine", "Aucun")
    except Exception:
        return True


def project_customers_available(page):
    """Whether this tenant has any project customer to attach the quotation to.

    EBR has zero customers on staging (SET has 65), so its customer autocomplete
    opens empty and the quotation can never be completed. Without this check the
    runner grinds through every language x retry combination to reach the same
    dead end, which is why EBR was by far the slowest test in the suite.
    Returns True when it cannot tell, so a probe failure never invents a skip.
    """
    try:
        customer = page.locator('input[aria-label="Project customer"]:visible').first
        if customer.count() == 0:
            return True  # not on the customer step yet — nothing to conclude
        customer.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        customer.click()
        page.wait_for_timeout(1500)
        has_options = page.locator('mat-option').count() > 0
        clear_overlays(page)
        return has_options
    except Exception:
        return True


def set_offer_language(page, lang_code):
    ol = page.locator('mat-select[formcontrolname="offerLanguage"]').first
    ol.wait_for(state="visible", timeout=8000)
    # The language option NAMES localize to the profile UI language — under an EN profile
    # they now read German / French / English (not Deutsch / Français / English), so a
    # by-text pick would break. Select by POSITION instead; the order is stable and matches
    # LANG_ORDER (German, French, English).
    clear_overlays(page)
    ol.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    opts = page.locator('div.cdk-overlay-pane mat-option')
    for _ in range(4):
        ol.click(force=True)
        page.wait_for_timeout(700)
        if opts.count() > 0:
            break
    idx = LANG_ORDER.index(lang_code)
    opts.nth(idx).wait_for(state="visible", timeout=6000)
    opts.nth(idx).click()
    page.wait_for_timeout(1000)


def create_sales_offer(page, project_name):
    """Fill the remaining required fields (lead source, project, customer) and create
    the offer, returning once the 'Offer Nr.:' header appears."""
    # lead source (heating apps collapse the sidenav; Sales does not, but be safe)
    def lead_source():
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
    retry(lead_source)

    def fill_form():
        page.locator('input[formcontrolname="postcode"]').first.fill("5242")
        page.wait_for_timeout(300)
        page.locator('input[formcontrolname="town"]').first.fill("Lupfig")
        page.wait_for_timeout(300)
        page.locator('input[formcontrolname="subName"]').first.fill(project_name)
        page.wait_for_timeout(300)
        page.locator('input[formcontrolname="street"]').first.fill("Industriestrasse")
        page.wait_for_timeout(300)
        page.locator('input[formcontrolname="nr"]').first.fill("33")
        page.wait_for_timeout(900)
        try:
            ok = page.locator('button:has-text("ok")').first
            if ok.is_visible(timeout=2000):
                ok.click()
                page.wait_for_timeout(700)
        except Exception:
            pass
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(700)
    retry(fill_form)

    def next1():
        page.locator('button[mat-flat-button]:has-text("next")').first.click()
        page.wait_for_timeout(2000)
        try:
            ok = page.locator('button:has-text("Ok")').first
            if ok.is_visible(timeout=3000):
                ok.click()
                page.wait_for_timeout(700)
        except Exception:
            pass
    retry(next1)

    # step 2: keep the template's equipment; when it brought none (E4R Sales on staging) add one
    # line by hand. Not retried: a retry would add a second line. Raises TenantDataGap when the
    # add-item dialog offers nothing.
    ensure_step_two_equipment(page)

    def next2():
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1200)
        page.locator('button[mat-flat-button][color="primary"]:has-text("next")').last.click()
        page.wait_for_timeout(2000)
    retry(next2)

    def customer():
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(800)
        ci = page.locator('input[aria-label="Project customer"]:visible').first
        ci.scroll_into_view_if_needed()
        page.wait_for_timeout(800)
        ci.click()
        page.wait_for_timeout(1500)
        page.locator('div.cdk-overlay-pane mat-option').first.click()
        page.wait_for_timeout(1000)
    retry(customer)

    def create():
        btn = page.locator('button[mat-flat-button]:has-text("create")').first
        btn.wait_for(state="visible", timeout=10000)
        btn.click()
        page.wait_for_timeout(2500)
        if no_equipment_warning(page):
            raise TenantDataGap("the Sales product of this tenant has no equipment, so the app refuses "
                                "to create the quotation ('The project doesn't contain any equipment')")
        page.locator('h3:has-text("Offer Nr.:")').first.wait_for(state="visible", timeout=30000)
        page.wait_for_timeout(1500)
    retry(create)


# ── document language detection ──────────────────────────────────────────────
# Distinctive, unambiguously-translated terms per language. Deliberately excludes
# language-agnostic tokens (the Swiss "MWST" VAT tag, the shared month "August/Mai",
# etc.) so the dominant-language detection is reliable.
_FR_TERMS = ["juillet", "n/référence", "v/référence", "quantité", "unité", "désignation",
             "séchoir à linge", "madame, monsieur", "livraison", "remise", "montant",
             "durée de vie", "conditions de paiement", "offre nr", "cher client"]
_DE_TERMS = ["juli", "zahlungskonditionen", "anzahl", "menge", "bezeichnung",
             "wäschetrockner", "sehr geehrte", "lieferadresse", "zahlungsziel", "rabatt",
             "betrag", "einzelpreis", "angebot nr", "lebensdauer"]
_EN_TERMS = ["july", "payment term", "quantity", "description", "tumble dryer",
             "clothes dryer", "dear ladies and gentlemen", "delivery address", "unit price",
             "discount", "amount", "offer nr", "operational life", "energy efficiency"]

# Known hard-coded German fragments that leak into non-German documents.
GERMAN_FRAGMENTS = ["30 tage netto", "verfügbarkeit von geräten", "montagekapazitäten"]


def detect_language(text):
    """Return per-language hit counts for extracted document text, using only
    distinctive translated terms. The dominant key = the document's language."""
    t = (text or "").lower()
    return {"fr": sum(w in t for w in _FR_TERMS),
            "de": sum(w in t for w in _DE_TERMS),
            "en": sum(w in t for w in _EN_TERMS)}


def untranslated_german_fragments(text):
    """German fragments present in the document (relevant when the offer is FR/EN)."""
    t = (text or "").lower()
    return [f for f in GERMAN_FRAGMENTS if f in t]


def pdftotext_available():
    return shutil.which("pdftotext") is not None


def download_document(page, index, save_path):
    """Click the print/PDF icon nth(index) on the Proposal tab and save the download.
    index 0 -> order confirmation (…AB…), index 1 -> offer (…OF…). Returns the
    suggested filename or None."""
    pr = page.locator('a[mat-tab-link]:has-text("Proposal")').first
    if pr.count():
        pr.click()
        page.wait_for_timeout(2000)
    prints = page.locator('mat-icon:text-is("print")')
    if prints.count() <= index:
        return None
    # No force-click: the Suki chat launcher docks over the right edge where the offer
    # print icon sits, and a forced click opened Suki instead (no download). The overlay
    # neutralizer makes the launcher click-through; a normal click lets Playwright prove
    # the icon itself receives it.
    icon = prints.nth(index)
    icon.scroll_into_view_if_needed()
    with page.expect_download(timeout=30000) as di:
        icon.click()
    dl = di.value
    dl.save_as(str(save_path))
    page.wait_for_timeout(500)
    _hard_clear_overlays(page)
    return dl.suggested_filename


def document_language(page, index, save_path):
    """Download document nth(index), extract text, return
    (dominant, counts, filename, untranslated_fragments)."""
    fn = download_document(page, index, save_path)
    if not fn:
        return (None, None, None, None)
    text = subprocess.run(["pdftotext", "-layout", str(save_path), "-"],
                          capture_output=True, text=True, timeout=30).stdout
    counts = detect_language(text)
    dominant = max(counts, key=counts.get) if any(counts.values()) else None
    frags = untranslated_german_fragments(text)
    return (dominant, counts, fn, frags)


def read_overview_language(page):
    """Fallback: read the stored 'Proposal Language: <lang>' from the Overview tab."""
    try:
        ov = page.locator('a[mat-tab-link]:has-text("Overview")').first
        if ov.count():
            ov.click()
            page.wait_for_timeout(2000)
    except Exception:
        pass
    # The Overview row is now "Project Language:" with the value in the next cell (it was
    # "Proposal Language: <lang>" in one element). Read the label's next sibling; keep the old
    # one-element form as a fallback.
    return page.evaluate(r"""()=>{
      const own=e=>[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim();
      const label=[...document.querySelectorAll('body *')].find(
        e=>/^((?:Proposal|Project) Language|Projektsprache|Angebotssprache|Offertsprache|Langue de l'offre|Langue du projet):?$/i.test(own(e)) || /^((?:Proposal|Project) Language|Projektsprache|Angebotssprache|Offertsprache|Langue de l'offre|Langue du projet):?$/i.test((e.innerText||'').trim()));
      if(label){
        let sib=label.nextElementSibling;
        while(sib && !(sib.innerText||'').trim()) sib=sib.nextElementSibling;
        const v=sib&&(sib.innerText||'').trim().match(/^[A-Za-zÀ-ÿ]+/);
        if(v) return v[0];
      }
      const el=[...document.querySelectorAll('*')].find(e=>/((?:Proposal|Project) Language|Projektsprache|Angebotssprache|Offertsprache|Langue de l'offre|Langue du projet):/i.test(e.textContent||'')&&(e.textContent||'').length<140);
      const m=el&&(el.textContent||'').match(/(?:Proposal|Project) Language:\s*([A-Za-zÀ-ÿ]+)/i);
      return m?m[1].trim():'';
    }""")
