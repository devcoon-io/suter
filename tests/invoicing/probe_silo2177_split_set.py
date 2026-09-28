"""
SILO-2177 probe: does the time-band SPLIT reach INVOICING (SET, new engine)?

Books shifts that must be cut into several tier segments, approves them, then reads
Invoicing -> Service (project-invoice-work) line by line.

Two hard constraints found in the app source, which is why the booked dates are the
weekday-equivalent of the ones in the brief, shifted back two weeks:
  * project-time-sheet.component.ts sets `maxDate = new Date()` on the record date, so a
    FUTURE date (06.-09.08.2026) cannot be booked at all.
  * invoiceCalculation.queryAllTimeSheets filters `date <= toFindDate(today)` = tomorrow
    00:00, so a future-dated record would never reach the Service list either.
Thu 23.07 / Fri 24.07 / Sat 25.07 / Sun 26.07 2026 carry exactly the same weekday bands.

The browser runs in Europe/Zurich: the server splits with moment.tz(..., 'Europe/Zurich')
while the client stores the record date as browser-local midnight, so any other browser
timezone shifts the stored instant across the day boundary.

Phases (run one at a time, state is kept in state.json):
    build | book | approve | read | invoice
"""
import argparse
import json
import re
import sys

sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

TENANT = "SET"
POSITION_EN = "Assembly / disassembly WL"
POSITION_DE = "Montage / Demontage WL"
PREFIX = "ZZ TEST 2177 SPLIT"
ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2177_split")
STATE = ART / "state_split.json"

# case, date, from, till, manual workTime override, expected [(hours, tier_index)]
CASES = [
    ("a_crosses_18", "23.07.2026", "17:00", "20:00", None, [(1, 0), (2, 1)]),
    ("b_crosses_07", "23.07.2026", "05:00", "09:00", None, [(2, 1), (2, 0)]),
    ("c_24h_into_saturday", "24.07.2026", "14:00", "13:59", "24:00", [(4, 0), (6, 1), (14, 2)]),
    ("d_sat_into_sunday", "25.07.2026", "23:00", "02:00", None, [(1, 2), (2, 3)]),
    ("e_sun_into_monday", "26.07.2026", "23:00", "02:00", None, [(1, 3), (2, 1)]),
]


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(**kw):
    s = load_state()
    s.update(kw)
    STATE.write_text(json.dumps(s, indent=2))
    return s


def short_timestamps():
    """The project-name input is maxlength=35 (step-one.component.html), so the helper's
    `<prefix>_%d_%m_%Y_%H_%M_%S` name is silently cut and its later lookup-by-name never
    matches. Shorten only that one timestamp; every other datetime use is untouched."""
    import tests.invoicing._prep_flow_helpers as PF
    from datetime import datetime as _dt

    class _Wrapped:
        def __init__(self, real):
            self._real = real

        def strftime(self, fmt):
            return self._real.strftime("%d%m_%H%M%S" if fmt == "%d_%m_%Y_%H_%M_%S" else fmt)

    class _FakeDT:
        @staticmethod
        def now(tz=None):
            return _Wrapped(_dt.now(tz))

    PF.datetime = _FakeDT


def shot(page, name):
    ART.mkdir(parents=True, exist_ok=True)
    p = ART / f"{name}.jpeg"
    page.screenshot(path=str(p), full_page=False, type="jpeg", quality=65)
    return str(p)


def browser_ctx(p, headless=True):
    browser = p.chromium.launch(headless=headless, args=["--window-size=1920,1080"])
    context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                  timezone_id="Europe/Zurich")
    return browser, context


def sign_in(page):
    H.login(page, EMAIL, PASSWORD, LOGIN_URL)
    if not H.select_tenant(page, TENANT):
        raise RuntimeError("could not select tenant SET")


def dump_table(page):
    """Every row of the Invoicing -> Service work table, verbatim, cell by cell."""
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      const tables=[...document.querySelectorAll('table.mat-table')].filter(vis);
      return tables.map(t=>({
        head:[...t.querySelectorAll('thead th, tr.mat-header-row th')].map(c=>c.innerText.trim()),
        rows:[...t.querySelectorAll('tbody tr.mat-row, tr.mat-row')].map(
              r=>[...r.querySelectorAll('td')].map(c=>c.innerText.trim())),
        foot:[...t.querySelectorAll('tr.mat-footer-row td')].map(c=>c.innerText.trim()),
      }));
    }""")


# ────────────────────────────── build ──────────────────────────────
def phase_build(page):
    sign_in(page)
    items = H.capture_price_lists(page)
    pos = H.find_position(items, POSITION_EN)
    if not pos:
        raise RuntimeError("position not found in the SET price list")
    tiers = [str(t[1]) for t in H.tiers_of(pos)]
    print("TIERS:", tiers, "graduation:", pos.get("graduation"), "unit:", pos.get("unit"),
          "timeSheetWork:", pos.get("timeSheetWork"))
    save_state(tiers=tiers, graduation=str(pos.get("graduation")), unit=str(pos.get("unit")))

    short_timestamps()
    from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet
    name = build_active_project_with_timesheet(page, lambda *a, **k: None, project_prefix=PREFIX)
    url = page.url.split("?")[0]
    print("PROJECT:", name, url)
    save_state(project=name, url=url)
    shot(page, "split-00-project-built")


# ────────────────────────────── book ──────────────────────────────
def open_add_dialog(page, url):
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    add = page.locator('button:has(mat-icon:text-is("add")), mat-icon:text-is("add_circle")').first
    add.wait_for(state="visible", timeout=20000)
    add.click()
    page.wait_for_timeout(3500)
    return page.locator('mat-select[formcontrolname="priceList"]').count() > 0


def fill_field(page, fc, value):
    el = page.locator(f'input[formcontrolname="{fc}"]').first
    el.click(click_count=3)
    page.wait_for_timeout(200)
    el.fill(value)
    el.press("Tab")
    page.wait_for_timeout(1200)


def read_bands(page):
    return page.evaluate(r"""()=>{
      const box=document.querySelector('[formarrayname="bandPrices"]');
      const rows=box?[...box.querySelectorAll('mat-form-field')].map(f=>({
          label:(f.querySelector('mat-label')?.innerText||'').trim(),
          price:(f.querySelector('input')?.value||'').trim()})):[];
      const one=document.querySelector('input[formcontrolname="price"]');
      return {rows,
              singlePrice: one? one.value : null,
              total:(document.querySelector('.band-prices-total')?.innerText||'').trim(),
              workTime:(document.querySelector('input[formcontrolname="workTime"]')?.value||'').trim(),
              date:(document.querySelector('input[formcontrolname="date"]')?.value||'').trim(),
              billable:(document.querySelector('mat-select[formcontrolname="billableAction"]')?.innerText||'').trim()};
    }""")


def phase_book(page):
    st = load_state()
    sign_in(page)
    out = st.get("booked", {})
    for case, date, frm, till, work, _ in CASES:
        if case in out:
            print("skip", case)
            continue
        if not open_add_dialog(page, st["url"]):
            raise RuntimeError(f"{case}: working-hours dialog did not open")
        # employee
        em = page.locator('mat-select[formcontrolname="employees"]').first
        em.click(); page.wait_for_timeout(1400)
        page.locator("div.cdk-overlay-pane mat-option").first.click(); page.wait_for_timeout(600)
        page.keyboard.press("Escape"); page.wait_for_timeout(600)
        # date + clock times (order matters: the price list rebuilds the bands from these)
        fill_field(page, "date", date)
        fill_field(page, "fromTime", frm)
        fill_field(page, "toTime", till)
        if work:
            fill_field(page, "workTime", work)
        chosen = H.select_pricelist(page, POSITION_EN) or H.select_pricelist(page, POSITION_DE)
        if not chosen:
            raise RuntimeError(f"{case}: '{POSITION_EN}' not offered in the Price List dropdown")
        page.wait_for_timeout(1500)
        info = read_bands(page)
        info["chosen"] = chosen
        print(case, json.dumps(info, ensure_ascii=False))
        shot(page, f"split-dialog-{case}")
        save = page.locator('button[mat-flat-button][color="primary"]:has-text("save")').first
        save.wait_for(state="visible", timeout=10000)
        save.click(); page.wait_for_timeout(4000)
        out[case] = info
        save_state(booked=out)
    shot(page, "split-01-timesheet-tab")


# ────────────────────────────── approve ──────────────────────────────
def approval_url(key):
    from urllib.parse import quote
    return ("https://st.sutertechnologies.com/projects/timeSheetsApproval"
            f"?searchInput={quote(key)}&pageSize=25&pageIndex=0")


def approval_rows(page):
    return page.evaluate(r"""()=>[...document.querySelectorAll('table.mat-table tbody tr.mat-row')]
        .map(r=>[...r.querySelectorAll('td')].map(c=>c.innerText.trim()))""")


def phase_approve(page):
    st = load_state()
    sign_in(page)
    key = st["project"]
    # the page reads `searchInput` straight off the route, and the API regexes project.name,
    # so this scopes the list to THIS project only - no other project's row can be confirmed.
    page.goto(approval_url(key), wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(8000)
    before = approval_rows(page)
    print("PENDING ROWS:", json.dumps(before, ensure_ascii=False))
    if any(key not in " ".join(r) for r in before):
        raise RuntimeError("a row outside this project leaked into the filtered list")
    shot(page, "split-02-approval-before")
    done = 0
    for _ in range(15):
        rows = page.locator("table.mat-table tbody tr.mat-row")
        if rows.count() == 0:
            break
        row_text = rows.first.inner_text().replace("\n", " | ")
        if key not in row_text:
            raise RuntimeError(f"refusing to confirm a foreign row: {row_text}")
        btn = rows.first.locator('button:has-text("Confirm"), button:has-text("confirm")').first
        if not btn.count():
            break
        btn.click()
        page.wait_for_timeout(4000)
        done += 1
        print("confirmed:", row_text)
        page.goto(approval_url(key), wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(6000)
    print("APPROVED ROWS:", done, "REMAINING:", approval_rows(page))
    shot(page, "split-03-approval-after")
    save_state(approved=done, pending_before=before)


# ────────────────────────────── read ──────────────────────────────
def open_invoicing_service(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    H.open_project_tab(page, "Invoicing", "Fakturierung")
    page.wait_for_timeout(2500)
    labels = page.evaluate(r"""()=>[...document.querySelectorAll('mat-action-list button')]
        .map(b=>b.innerText.trim())""")
    print("INVOICING NAV:", labels)
    # the first non-bold entry after Billing/Equipment is the work (Service) list
    btns = page.locator("mat-action-list button")
    for i in range(btns.count()):
        t = (btns.nth(i).inner_text() or "").strip()
        if t.lower() in ("service", "dienstleistungen", "work", "arbeit", "leistung"):
            btns.nth(i).click()
            page.wait_for_timeout(5000)
            return t
    return None


def phase_read(page):
    st = load_state()
    sign_in(page)
    picked = open_invoicing_service(page, st["url"])
    print("OPENED:", picked)
    page.wait_for_timeout(2500)
    tables = dump_table(page)
    print(json.dumps(tables, indent=2, ensure_ascii=False))
    totals = page.evaluate(r"""()=>[...document.querySelectorAll('.main-block-content-invoice strong')]
        .map(s=>s.innerText.trim())""")
    print("TOTALS:", totals)
    shot(page, "split-04-invoicing-service-split")
    save_state(service_tables=tables, service_totals=totals)


# ────────────────────────────── invoice ──────────────────────────────
def open_billing(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    H.open_project_tab(page, "Invoicing", "Fakturierung")
    page.wait_for_timeout(2500)
    btns = page.locator("mat-action-list button")
    for i in range(btns.count()):
        if (btns.nth(i).inner_text() or "").strip().lower() in ("billing", "verrechnung"):
            btns.nth(i).click()
            page.wait_for_timeout(5000)
            return True
    return False


def phase_invoice(page):
    from tests.invoicing._prep_flow_helpers import commit_preparation_if_present
    from utils.overlay_helper import confirm_abacus_prompt
    st = load_state()
    sign_in(page)
    open_billing(page, st["url"])
    shot(page, "split-05-billing-before")
    print("BILLING BEFORE:", json.dumps(dump_table(page), ensure_ascii=False))
    print("prepared:", commit_preparation_if_present(page))
    page.wait_for_timeout(3000)
    shot(page, "split-06-billing-after-preparation")

    inv = page.locator('button:has-text("Invoice"), button:has-text("Rechnung")').first
    print("invoice button enabled:", inv.count() and inv.is_enabled())
    if inv.count() and inv.is_enabled():
        inv.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        inv.click(); page.wait_for_timeout(3000)
        for lbl in ("Ok", "ok", "Yes", "Ja"):
            b = page.locator(f'button:has-text("{lbl}")').first
            if b.count() and b.is_visible():
                b.click(); page.wait_for_timeout(3000)
                break
        confirm_abacus_prompt(page)
        page.wait_for_timeout(6000)
    shot(page, "split-07-billing-after-invoice")
    print("BILLING AFTER:", json.dumps(dump_table(page), ensure_ascii=False))
    body = page.locator("body").inner_text()
    save_state(billing_after=dump_table(page))
    print("PAGE TEXT SNIPPET:", " | ".join(x for x in body.split("\n") if x.strip())[-1200:])


PHASES = {"build": phase_build, "book": phase_book, "approve": phase_approve,
          "read": phase_read, "invoice": phase_invoice}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=sorted(PHASES))
    ap.add_argument("--headed", action="store_true", default=False)
    a = ap.parse_args()
    ART.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser, context = browser_ctx(p, headless=not a.headed)
        page = context.new_page()
        try:
            PHASES[a.phase](page)
            print("PHASE OK:", a.phase)
        except Exception as exc:  # noqa: BLE001
            print("PHASE FAILED:", a.phase, type(exc).__name__, exc)
            try:
                shot(page, f"split-error-{a.phase}")
            except Exception:
                pass
            raise
        finally:
            context.close()
            browser.close()
