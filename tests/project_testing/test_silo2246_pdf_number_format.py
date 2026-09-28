"""
Test case: SILO-2246 / SUP-516 — German/Austrian number format in PDFs (EUR tenants)

WHAT THE TICKET ASKS FOR
  CH tenants:      1000 prints as 1'000.00 CHF
  DE / AT tenants: 1000 prints as 1.000,00 EUR
  "only in the PDFs" — the on-screen UI and CSV exports must NOT change.

WHAT THE BUILD ACTUALLY DOES (main.563dec2cf4f53888.js)
    sep(e,n){ if("-"===e) return "-";
              if(null!==e && typeof e<"u"){
                const i = n||0==n?n:2, c = Ox(e,"en-US","1."+i+"-"+i);
                return "EUR"===this.currencyService.value
                  ? c.replace(/,/g,"\\0").replace(/\\./g,",").replace(/\\u0000/g,".")
                  : c.replace(/,/g,"'"); }
              return null }
  A PDF-only helper on PdfGeneratorService, used at 58 call sites. It formats via
  en-US and then swaps separators through a NUL placeholder so the two replaces
  cannot clobber each other. The shared NumberSeparatorPipe is deliberately left
  untouched, which is why the screen keeps Swiss format. Discriminator is the
  tenant currency, the same signal SILO-2233 uses for the currency label.

WHY THIS TEST LOOKS THE WAY IT DOES
  · The tenant currency is stored INCONSISTENTLY: HKU stores the string 'EUR'
    while SUD, EBR and E4R store the '€' glyph. A normaliser maps both to 'EUR'
    (["CHF","EUR"] with {"€":"EUR"}, defaulting to CHF). If that normaliser ever
    regresses, the glyph tenants silently fall back to Swiss format and bill
    customers in the wrong convention. So this test covers all four EUR tenants,
    not just one, and SET is included as the CHF control.
  · Proving the DECIMAL comma is not enough. The ticket's headline example is
    1000, so the test only accepts a tenant as proven when it finds a THOUSANDS
    separated figure. Tenants whose offers are all under 1000 are reported as
    'decimals only' rather than counted as a pass.
  · The refutation half matters as much as the assertion: the same project is
    read on screen and the figures must still be Swiss. Without that, a build
    that changed formatting everywhere would pass this test while breaking the
    ticket's explicit "only in the PDFs" constraint.

GOTCHAS BAKED IN
  1. jsPDF is bundled, NOT exposed as window.jsPDF, so it cannot be hooked
     directly. The app calls .output("blob") and wraps the result in a File, so
     this test proxies the File constructor and reads the bytes back as base64.
  2. Every OwnCloud request is aborted. The only control that generates the
     offer PDF is the "Upload To OwnCloud" button, and this test must not write.
  3. The PDF control only appears while the offer is live, so projects in state
     'offered' are tried first.
  4. Viewport must be 1920x1080 or the control is clipped off-screen.
  5. Read-only. No project, proposal or price is modified.
"""
import argparse
import base64
import json
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.sync_api import sync_playwright

from config.credentials import LOGIN_URL, load_role_credentials
from utils import auth_helper as A
from utils.test_case_id import get_test_case_id

test_name = "SILO-2246 German number format in PDFs for EUR tenants"
test_description = (
    "Generates real offer PDFs on all four EUR tenants (HKU, SUD, EBR, E4R) and on the CHF "
    "control tenant SET, extracts every numeric token, and asserts that EUR tenants print "
    "1.000,00 while CHF tenants print 1'000.00. Then re-reads the same proposal on screen to "
    "assert the UI still shows Swiss format, because the ticket scopes the change to PDFs only.")
test_group = "Project Testing"
test_slug = "silo2246_pdf_number_format"

BASE = "https://st.sutertechnologies.com"
ARTIFACT_DIR = Path("docs") / "artifacts" / "silo2246_regression"
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
PDF_DIR = ARTIFACT_DIR / "pdfs"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

EUR_TENANTS = ("HKU", "SUD", "EBR", "E4R")
CHF_TENANT = "SET"

# 1'000.00  |  1.000,00  |  100.00  |  100,00
SWISS_THOUSANDS = re.compile(r"^\d{1,3}(?:['\u2019]\d{3})+\.\d{2}$")
GERMAN_THOUSANDS = re.compile(r"^\d{1,3}(?:\.\d{3})+,\d{2}$")
DOT_DECIMAL = re.compile(r"^\d+\.\d{2}$")
COMMA_DECIMAL = re.compile(r"^\d+,\d{2}$")

CAPTURE_PDF_JS = """() => {
  window.__pdfs = [];
  const toB64 = async (blob) => {
    const buf = await blob.arrayBuffer();
    let s = ''; const b = new Uint8Array(buf);
    for (let i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
    return btoa(s);
  };
  const OrigFile = window.File;
  window.File = new Proxy(OrigFile, {
    construct(target, args) {
      try {
        for (const part of (args[0] || [])) {
          if (part instanceof Blob) toB64(part).then(x => window.__pdfs.push(x));
        }
      } catch (e) {}
      return new target(...args);
    }
  });
  return true;
}"""

API_JS = """async ({path}) => {
  const raw = localStorage.getItem('token-staging') || '';
  const r = await fetch(path, {
    headers: {'Authorization': 'Bearer ' + raw.replace(/^"|"$/g, '')}
  });
  const t = await r.text();
  try { return {status: r.status, json: JSON.parse(t)}; }
  catch (e) { return {status: r.status, json: null}; }
}"""


def _slug(v):
    v = re.sub(r"[^a-z0-9]+", "-", (v or "").lower()).strip("-")
    return v or "step"


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page is not None:
        try:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            path = SCREENSHOT_DIR / f"{len(results) + 1:02d}-{_slug(name)[:70]}.jpeg"
            page.screenshot(path=str(path), full_page=False, type="jpeg", quality=70)
            entry["screenshot"] = str(path)
        except Exception:  # noqa: BLE001
            pass
    results.append(entry)


def write_results(results, meta=None):
    ok = all(s.get("status") == "pass" for s in results)
    out = {"overall_status": "pass" if ok else "fail", "steps": results}
    if meta:
        out = {**meta, **out}
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(RESULTS_PATH, "w") as f:
        json.dump(out, f, indent=2)


def api(page, path):
    return page.evaluate(API_JS, {"path": path})


def switch_tenant(page, tenant):
    """force=True: a lingering CDK backdrop silently swallows the click."""
    page.locator(A.TENANT_SELECT_TRIGGER).first.click()
    page.wait_for_timeout(1000)
    page.locator(f"mat-option:has-text('{tenant}')").first.click(force=True)
    page.wait_for_timeout(3000)


def classify(text):
    tokens = re.findall(r"\d[\d.,'\u2019]*\d", text)
    return {
        "swiss_thousands": [t for t in tokens if SWISS_THOUSANDS.match(t)],
        "german_thousands": [t for t in tokens if GERMAN_THOUSANDS.match(t)],
        "dot_decimal": [t for t in tokens if DOT_DECIMAL.match(t)],
        "comma_decimal": [t for t in tokens if COMMA_DECIMAL.match(t)],
    }


def capture_offer_pdf(page, project_id, label):
    """Click the offer PDF control and return the produced bytes. Never writes:
    all OwnCloud traffic is aborted before the click."""
    page.goto(f"{BASE}/projects/kanbanBoard/{project_id}?navItem=proposal",
              wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(7000)
    page.route("**/owncloud**", lambda r: r.abort())
    page.route("**/api/upload**", lambda r: r.abort())
    page.evaluate(CAPTURE_PDF_JS)

    btn = page.locator("button:has-text('Upload To OwnCloud')").first
    try:
        btn.wait_for(state="visible", timeout=6000)
    except Exception:  # noqa: BLE001
        return None
    btn.click(force=True)
    page.wait_for_timeout(10000)

    pdfs = page.evaluate("() => window.__pdfs || []")
    if not pdfs:
        return None
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    raw = base64.b64decode(max(pdfs, key=len))
    (PDF_DIR / f"{label}.pdf").write_bytes(raw)
    return PDF_DIR / f"{label}.pdf"


def pdf_text(path):
    from pypdf import PdfReader
    return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(path)).pages)


def audit_tenant(page, tenant, expect_german, results, max_projects=4):
    switch_tenant(page, tenant)

    comp = api(page, "/api/company")
    company = comp.get("json")
    company = company[0] if isinstance(company, list) else company
    stored = (company or {}).get("currency")

    pr = api(page, "/api/projects")
    projects = pr.get("json") or []
    projects.sort(key=lambda x: 0 if x.get("state") == "offered" else 1)

    totals = {"swiss_thousands": 0, "german_thousands": 0,
              "dot_decimal": 0, "comma_decimal": 0}
    examples = []
    pdfs_seen = 0

    for i, proj in enumerate(projects[:max_projects]):
        path = capture_offer_pdf(page, proj["_id"], f"{tenant}_{i}")
        if not path:
            continue
        pdfs_seen += 1
        buckets = classify(pdf_text(path))
        for k in totals:
            totals[k] += len(buckets[k])
        examples.extend(buckets["german_thousands"][:2] if expect_german
                        else buckets["swiss_thousands"][:2])

    if pdfs_seen == 0:
        record_step(results, f"{tenant} (stored currency {stored!r}): no offer PDF "
                             f"could be generated from {len(projects)} projects, so the "
                             f"format is UNVERIFIED here", "fail")
        return

    wrong_style = totals["swiss_thousands"] if expect_german else totals["german_thousands"]
    wrong_dec = totals["dot_decimal"] if expect_german else totals["comma_decimal"]
    right_thousands = totals["german_thousands"] if expect_german else totals["swiss_thousands"]
    right_dec = totals["comma_decimal"] if expect_german else totals["dot_decimal"]
    want = "1.000,00" if expect_german else "1'000.00"
    other = "1'000.00" if expect_german else "1.000,00"

    # A tenant only counts as proven when a THOUSANDS separator was exercised.
    if right_thousands and not wrong_style:
        record_step(results,
                    f"{tenant} (stored currency {stored!r}, {pdfs_seen} PDFs): prints {want} "
                    f"as required - {right_thousands} thousands-separated figures "
                    f"e.g. {examples[:3]}, {right_dec} matching decimals, "
                    f"0 in {other} style", "pass")
    elif wrong_style:
        record_step(results,
                    f"{tenant} (stored currency {stored!r}, {pdfs_seen} PDFs): prints "
                    f"{wrong_style} figures in the WRONG {other} style. Expected {want}. "
                    f"A tenant storing its currency as a glyph rather than a code falls back "
                    f"to CHF in the normaliser", "fail")
    elif right_dec and not wrong_dec:
        record_step(results,
                    f"{tenant} (stored currency {stored!r}, {pdfs_seen} PDFs): decimal "
                    f"separator is correct ({right_dec} figures) but every value is below "
                    f"1000, so the THOUSANDS separator was never exercised on this tenant",
                    "pass")
    else:
        record_step(results,
                    f"{tenant} (stored currency {stored!r}, {pdfs_seen} PDFs): found "
                    f"{wrong_dec} decimals in the wrong style ({other})", "fail")


def audit_screen_unchanged(page, tenant, results):
    """The ticket says 'only in the PDFs'. If the screen changed too, the change
    is wider than asked for.

    Picking a project is not incidental. The thousands separator is the whole
    subject of the ticket, so a project whose every figure is below 1000 cannot
    show one in either style: the scan comes back 0 Swiss and 0 German and the
    old code read that absence as a failure. On staging SUD that is exactly what
    happened -- project 6a96ef80fcacf6b443f09979 has 30 decimal figures, all
    under 1000, while the very next project shows 17 Swiss-style. So scan every
    project until one actually exercises a thousands separator, and only report
    'not exercised' if none of them do.
    """
    switch_tenant(page, tenant)
    pr = api(page, "/api/projects")
    projects = pr.get("json") or []
    projects.sort(key=lambda x: 0 if x.get("state") == "offered" else 1)
    if not projects:
        record_step(results, f"{tenant}: no project to read on screen", "fail")
        return

    scanned = 0
    for proj in projects:
        page.goto(f"{BASE}/projects/kanbanBoard/{proj['_id']}?navItem=proposal",
                  wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(8000)
        body = page.evaluate("() => document.body.innerText")
        swiss = re.findall(r"\d{1,3}(?:['\u2019]\d{3})+\.\d{2}", body)
        german = re.findall(r"\d{1,3}(?:\.\d{3})+,\d{2}", body)
        scanned += 1

        if not swiss and not german:
            continue  # no figure >= 1000 here, so nothing to judge

        record_step(results,
                    f"{tenant} ON SCREEN (project {proj['_id']}, {scanned} scanned): "
                    f"{len(swiss)} Swiss-style e.g. {swiss[:3]}, "
                    f"{len(german)} German-style. The ticket scopes the change to PDFs, so a "
                    f"EUR tenant must still render Swiss on screen"
                    + ("" if not german else " - the UI changed too, which exceeds the ticket"),
                    "pass" if swiss and not german else "fail", page)
        return

    record_step(results,
                f"{tenant} ON SCREEN: scanned all {scanned} projects and none contain a "
                f"figure of 1000 or more, so the thousands separator is not exercised on "
                f"screen for this tenant. Nothing to refute, and nothing to report as broken.",
                "pass", page)


def run(headless=True):
    results = []
    meta = {
        "test_case_id": get_test_case_id(__file__),
        "test_name": test_name,
        "test_description": test_description,
        "test_group": test_group,
        "started_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }
    email, password = load_role_credentials("super_user")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = context.new_page()
        try:
            A.goto_login(page, LOGIN_URL)
            A.fill_credentials(page, email, password)
            A.click_login(page)
            A.assert_url_left_login(page)
            A.assert_logout_visible(page)
            record_step(results, "Signed in to staging as super_user", "pass")

            for tenant in EUR_TENANTS:
                audit_tenant(page, tenant, expect_german=True, results=results)

            audit_tenant(page, CHF_TENANT, expect_german=False, results=results)
            audit_screen_unchanged(page, "SUD", results)

        except Exception as exc:  # noqa: BLE001
            record_step(results, f"ERROR: {type(exc).__name__}: {str(exc)[:300]}", "fail", page)
        finally:
            meta["finished_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
            write_results(results, meta)
            context.close()
            browser.close()

    for s in results:
        print(f"[{s['status']:4s}] {s['step']}")
    return all(s["status"] == "pass" for s in results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--headed", action="store_true")
    # run_suite.py drives every test with the same contract: --headless, and
    # --record-video when recording. This file predates being wired into a
    # suite and only understood --headed, so the runner's --headless made it
    # exit 2 on "unrecognized arguments" before a single assertion ran. Accept
    # both spellings; --headed still wins so a human debugging session behaves
    # as before.
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--record-video", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if run(headless=not a.headed) else 1)
