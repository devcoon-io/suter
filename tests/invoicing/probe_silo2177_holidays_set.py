"""
SILO-2177 holidays probe (SET, new engine).

Verifies the customer-managed holiday list actually drives the working-hours tier split that
reaches INVOICING: a holiday weekday must bill the "Su & Holidays" tier (150), a normal weekday
must still bill the Mo-Fr day tier (110), and a shift that runs from a normal day into a holiday
must split across the day boundary.

Holidays live in Admin > Company (Firma) > Info, per company (= per tenant), with a
"repeats every year" checkbox. They are stored on company.holidays and read at timesheet
APPROVAL time by api/app/controllers/timeSheet.js holidaysOf(req.session.companyId).

Two constraints found in the app source that shape the booked dates:
  * project-time-sheet.component.ts sets maxDate = new Date() on the record date, so a FUTURE
    date cannot be booked. The brief's Thu 13.08.2026 is therefore not exercisable today
    (05.08.2026); the end-to-end cases use the past Thursday 30.07.2026 instead.
  * There is no [min] on the date input (minDate is declared but not bound), so past dates
    within the project's life are fine.

The browser runs in Europe/Zurich on purpose: the client stores the holiday date as
browser-local midnight while the server reads it with moment.tz(..., 'Europe/Zurich'), so any
other browser timezone shifts the stored instant across the day boundary.

Phases (state kept in a scratchpad json): holiday | build | book | approve | read
"""
import argparse
import json
import sys

sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

TENANT = "SET"
POSITION_EN = "Assembly / disassembly WL"
POSITION_DE = "Montage / Demontage WL"
PREFIX = "ZZ TEST 2177 SPLIT"
BASE = H.BASE

HOLIDAY_DATE = "30.07.2026"          # Thursday, in the past so it can actually be booked
HOLIDAY_NAME = "ZZ TEST 2177 FEIERTAG PAST"

ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2177_split")
STATE = Path("/private/tmp/claude-501/-Users-romanklym-Code-Work-suter/"
             "1b95e965-cca2-4c52-88cf-9b251f105ee6/scratchpad/holidays_state.json")

# case, date, from, till, manual workTime, what we expect on the invoice
CASES = [
    ("h1_holiday_thu",  "30.07.2026", "09:00", "12:00", None,
     "3.00 h @ 150 (holiday tier) on 30.07"),
    ("h2_control_thu",  "23.07.2026", "09:00", "12:00", None,
     "3.00 h @ 110 (normal Thursday) on 23.07"),
    ("h3_into_holiday", "29.07.2026", "20:00", "04:00", "08:00",
     "4.00 h @ 135 on 29.07 (Mo-Fr night) + 4.00 h @ 150 on 30.07 (holiday)"),
    ("h4_control_wed",  "29.07.2026", "09:00", "12:00", None,
     "3.00 h @ 110 (normal Wednesday) on 29.07"),
]


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(**kw):
    s = load_state()
    s.update(kw)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, indent=2, default=str))
    return s


def shot(page, name):
    ART.mkdir(parents=True, exist_ok=True)
    p = ART / f"{name}.jpeg"
    page.screenshot(path=str(p), full_page=False, type="jpeg", quality=65)
    print("   shot", p.name)
    return str(p)


def browser_ctx(p):
    browser = p.chromium.launch(headless=True, args=["--window-size=1920,1080"])
    context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                  timezone_id="Europe/Zurich")
    # The chat-assistant mascot is docked over the right edge of every page and
    # swallows the approval rows' Confirm button; neutralise it globally.
    from utils.overlay_helper import install_overlay_neutralizer
    install_overlay_neutralizer(context)
    return browser, context


def sign_in(page):
    H.login(page, EMAIL, PASSWORD, LOGIN_URL)
    if not H.select_tenant(page, TENANT):
        raise RuntimeError("could not select tenant SET")
    page.wait_for_timeout(1200)


def fill_field(page, fc, value):
    el = page.locator(f'input[formcontrolname="{fc}"]').first
    el.click(click_count=3)
    page.wait_for_timeout(200)
    el.fill(value)
    el.press("Tab")
    page.wait_for_timeout(1200)


def read_bands(page):
    """What the DIALOG shows: band rows, their prices, the single price, the total."""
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
              date:(document.querySelector('input[formcontrolname="date"]')?.value||'').trim()};
    }""")


def dump_table(page):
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


def company_holidays(page):
    got = []
    def on_resp(r):
        try:
            if r.url.rstrip('/').endswith('/api/company') and r.request.method == 'GET':
                got.append(r.json())
        except Exception:
            pass
    page.on('response', on_resp)
    page.goto(f"{BASE}/admin/company?navItem=info", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6500)
    page.remove_listener('response', on_resp)
    for j in got:
        if isinstance(j, dict) and 'holidays' in j:
            return j.get('holidays') or []
    return None


# ────────────────────────────── holiday ──────────────────────────────
def phase_holiday(page):
    sign_in(page)
    before = company_holidays(page)
    print("HOLIDAYS BEFORE:", json.dumps(before, ensure_ascii=False))
    if any(h.get('name') == HOLIDAY_NAME for h in (before or [])):
        print("already present, nothing to add")
    else:
        fill_field(page, "date", HOLIDAY_DATE)
        page.locator('.holidays-list input[formcontrolname="name"]').first.fill(HOLIDAY_NAME)
        page.wait_for_timeout(400)
        page.locator('.holidays-list button[mat-raised-button]').first.click()
        page.wait_for_timeout(3500)
    after = company_holidays(page)
    print("HOLIDAYS AFTER :", json.dumps(after, ensure_ascii=False))
    mine = [h for h in (after or []) if h.get('name') == HOLIDAY_NAME]
    try:
        page.locator('.holidays-calendar').first.scroll_into_view_if_needed()
        page.wait_for_timeout(900)
    except Exception:
        pass
    shot(page, "holidays-list-set-with-past-holiday")
    save_state(holidays=after, holiday_under_test=mine)
    if not mine:
        raise RuntimeError("holiday did not persist")


# ────────────────────────────── build ──────────────────────────────
def phase_build(page):
    sign_in(page)
    items = H.capture_price_lists(page, navs=("work",))
    pos = H.find_position(items, POSITION_EN)
    if not pos:
        raise RuntimeError("position not found in the SET price list")
    tiers = [str(t[1]) for t in H.tiers_of(pos)]
    print("TIERS:", tiers, "graduation:", pos.get("graduation"), "unit:", pos.get("unit"))
    save_state(tiers=tiers, graduation=str(pos.get("graduation")), unit=str(pos.get("unit")))

    from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet
    name = build_active_project_with_timesheet(
        page, lambda *a, **k: print("   step:", a[0] if a else ""), project_prefix=PREFIX)
    url = page.url.split("?")[0]
    print("PROJECT:", name, url)
    save_state(project=name, url=url)
    shot(page, "project-built-active")


# ────────────────────────────── book ──────────────────────────────
def open_add_dialog(page, url):
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    add = page.locator('button:has(mat-icon:text-is("add")), mat-icon:text-is("add_circle")').first
    add.wait_for(state="visible", timeout=20000)
    add.click()
    page.wait_for_timeout(3500)
    return page.locator('mat-select[formcontrolname="priceList"]').count() > 0


def phase_book(page):
    st = load_state()
    sign_in(page)
    booked = st.get("booked", {})
    sent = st.get("sent", {})

    for case, date, frm, till, work, expect in CASES:
        if case in booked:
            print("skip", case)
            continue
        payloads = []
        def on_req(r):
            try:
                if '/api/timeSheet' in r.url and r.method in ('POST', 'PUT'):
                    payloads.append(json.loads(r.post_data or '{}'))
            except Exception:
                pass
        page.on('request', on_req)

        if not open_add_dialog(page, st["url"]):
            page.remove_listener('request', on_req)
            raise RuntimeError(f"{case}: working-hours dialog did not open")
        em = page.locator('mat-select[formcontrolname="employees"]').first
        em.click(); page.wait_for_timeout(1400)
        page.locator("div.cdk-overlay-pane mat-option").first.click(); page.wait_for_timeout(600)
        page.keyboard.press("Escape"); page.wait_for_timeout(600)

        fill_field(page, "date", date)
        fill_field(page, "fromTime", frm)
        fill_field(page, "toTime", till)
        if work:
            fill_field(page, "workTime", work)

        chosen = H.select_pricelist(page, POSITION_EN) or H.select_pricelist(page, POSITION_DE)
        if not chosen:
            page.remove_listener('request', on_req)
            raise RuntimeError(f"{case}: '{POSITION_EN}' not in the Price List dropdown")
        page.wait_for_timeout(1500)

        # make sure the entry is billable
        nb = page.locator('mat-select:has(span:has-text("Not Billable"))')
        if nb.count():
            nb.first.click(); page.wait_for_timeout(900)
            page.locator('mat-option:has-text("Billable")').first.click(); page.wait_for_timeout(900)

        info = read_bands(page)
        info["chosen"] = chosen
        info["expect"] = expect
        print(case, json.dumps(info, ensure_ascii=False))
        shot(page, f"dialog-{case}")

        save = page.locator('button[mat-flat-button][color="primary"]:has-text("save")').first
        save.wait_for(state="visible", timeout=10000)
        save.click(); page.wait_for_timeout(4500)
        page.remove_listener('request', on_req)

        booked[case] = info
        sent[case] = [{k: v for k, v in (p or {}).items()
                       if k in ('date', 'fromTime', 'toTime', 'workTime', 'price',
                                'bandPrices', 'billableAction', 'approval')}
                      for p in payloads]
        save_state(booked=booked, sent=sent)
    shot(page, "timesheet-tab-all-booked")


# ────────────────────────────── approve ──────────────────────────────
def phase_approve(page):
    st = load_state()
    sign_in(page)
    approvals = []
    def on_resp(r):
        try:
            if '/api/timeSheetApproval/' in r.url:
                approvals.append(r.json())
        except Exception:
            pass
    page.on('response', on_resp)

    page.goto(f"{BASE}/projects/timeSheetsApproval", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(7000)
    key = st["project"]
    # NOT input.grid-search — this screen uses a plain Material search field, and with the
    # wrong selector the filter silently never applies and the row you want sits on page 2+.
    box = page.locator("input.mat-input-element").first
    if box.count():
        box.click(); box.fill(key); page.wait_for_timeout(1000)
        box.press("Enter"); page.wait_for_timeout(5000)
    shot(page, "approval-list-before")

    done = 0
    for _ in range(25):
        rows = page.locator("tbody tr[md-row], tbody tr.mat-row")
        n = rows.count()
        if n == 0:
            break
        target = None
        for i in range(n):
            t = rows.nth(i).inner_text()
            if key in t:
                target = rows.nth(i); break
        if target is None:
            break
        btn = target.locator('md-button:has-text("confirm"), button:has-text("confirm"), '
                             'md-button:has-text("bestätigen"), button:has-text("bestätigen")').first
        if not btn.count():
            print("no confirm button on row:", target.inner_text().replace("\n", " | "))
            break
        print("confirming:", target.inner_text().replace("\n", " | ")[:160])
        try:
            btn.click(timeout=12000)
        except Exception:
            btn.click(force=True)
        page.wait_for_timeout(4000)
        done += 1
        # the list reloads after each confirm; re-apply the filter so the next row stays on page 1
        box = page.locator("input.mat-input-element").first
        if box.count() and (box.input_value() or "") != key:
            box.fill(key); box.press("Enter"); page.wait_for_timeout(3500)

    page.remove_listener('response', on_resp)
    print("APPROVED ROWS:", done)
    shot(page, "approval-list-after")

    # the approval response carries the server-built `records` = the real split
    slim = []
    for a in approvals:
        if isinstance(a, dict):
            slim.append({"date": a.get("date"), "fromTime": a.get("fromTime"),
                         "toTime": a.get("toTime"), "workTime": a.get("workTime"),
                         "price": a.get("price"), "bandPrices": a.get("bandPrices"),
                         "records": [{k: r.get(k) for k in ("date", "quantity", "price", "text")}
                                     for r in (a.get("records") or [])]})
    print("SERVER RECORDS:", json.dumps(slim, indent=2, ensure_ascii=False))
    save_state(approved=done, approval_records=slim)


# ────────────────────────────── read ──────────────────────────────
def open_invoicing_service(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    H.open_project_tab(page, "Invoicing", "Fakturierung")
    page.wait_for_timeout(3000)
    labels = page.evaluate(r"""()=>[...document.querySelectorAll('mat-action-list button')]
        .map(b=>b.innerText.trim())""")
    print("INVOICING NAV:", labels)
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
    shot(page, "invoicing-service-holiday-split")
    save_state(service_tables=tables, service_totals=totals, service_nav=picked)


def phase_invoice(page):
    """Commit the Preparation gate, raise the invoice, then re-read the Service list."""
    from tests.invoicing._prep_flow_helpers import commit_preparation_if_present
    from utils.overlay_helper import confirm_abacus_prompt
    st = load_state()
    sign_in(page)
    page.goto(st["url"], wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(6000)
    H.open_project_tab(page, "Invoicing", "Fakturierung")
    page.wait_for_timeout(3500)
    shot(page, "billing-before-invoice")

    committed = commit_preparation_if_present(page)
    print("preparation committed:", committed)
    page.wait_for_timeout(2500)

    btn = page.locator('button:has-text("invoice"), button:has-text("Rechnung")').first
    print("invoice button:", btn.count(), "enabled:", btn.is_enabled() if btn.count() else None)
    if btn.count() and btn.is_enabled():
        btn.click(); page.wait_for_timeout(3000)
        for lbl in ("Ok", "Yes", "Ja", "ok"):
            b2 = page.locator(f'button:has-text("{lbl}")').first
            if b2.count() and b2.is_visible():
                b2.click(); page.wait_for_timeout(3000)
                break
        confirm_abacus_prompt(page)
        page.wait_for_timeout(5000)
    shot(page, "billing-after-invoice")
    tables = dump_table(page)
    print("BILLING TABLES:", json.dumps(tables, indent=2, ensure_ascii=False)[:4000])

    picked = open_invoicing_service(page, st["url"])
    page.wait_for_timeout(2500)
    after = dump_table(page)
    print("SERVICE AFTER INVOICE:", json.dumps(after, indent=2, ensure_ascii=False)[:4000])
    shot(page, "invoicing-service-after-invoice")
    save_state(invoice_tables=tables, service_after_invoice=after, prep_committed=committed)


PHASES = {"holiday": phase_holiday, "build": phase_build, "book": phase_book,
          "approve": phase_approve, "read": phase_read, "invoice": phase_invoice}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=list(PHASES))
    a = ap.parse_args()
    with sync_playwright() as p:
        browser, ctx = browser_ctx(p)
        page = ctx.new_page()
        try:
            PHASES[a.phase](page)
        except Exception as exc:
            print("FATAL:", exc)
            try:
                shot(page, f"fatal-{a.phase}")
            except Exception:
                pass
            raise
        finally:
            ctx.close(); browser.close()


if __name__ == "__main__":
    main()
