"""
SILO-2177 follow-up: does the Abacus posting really merge same-day, same-rate work lines?

The earlier evidence was a COUNT (12 invoice lines -> 8 AbacusIds). Roman's objection was fair:
on the single-band project the same count is also explained by the seeded "Abrufpauschale EVG"
line simply not being posted. This probe removes every confound.

  expand : open the existing split project's Billing note and expand it, so we can see WHICH
           lines the invoice claims to have posted.
  build  : a fresh project with the seeded Abrufpauschale timesheet REMOVED.
  book   : exactly three ordinary single-band bookings, no splitting involved at all:
                A  Mon 03.08.2026  09:00-11:00   2 h @ 110
                B  Mon 03.08.2026  13:00-15:00   2 h @ 110   <- same date + rate as A
                C  Tue 04.08.2026  09:00-11:00   2 h @ 110   <- control, different date
  approve/read/invoice as usual.

Decisive outcome:
    3 invoice lines -> 2 AbacusIds  => A and B were merged. The merge is real.
    3 invoice lines -> 3 AbacusIds  => no merge. The earlier finding was wrong.
The control line C proves the posting emits one id per line when nothing collides.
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
PREFIX = "ZZ 2177 MERGE"
ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2177_split")
STATE = ART / "state_merge.json"

SPLIT_PROJECT = "https://st.sutertechnologies.com/projects/kanbanBoard/6a7320bff317c0eb7a4edcdd"

# key, date, from, till
# A and B share a date AND a rate but have DIFFERENT hours. Equal hours would merge
# "correctly" by accident (first-hours x line-count happens to equal the true sum), which
# is exactly why the 2 h + 2 h row on the earlier project looked fine.
# All three sit inside Mo-Fr 07:00-18:00, so no band splitting is involved at all: this
# isolates the merge from SILO-2177.
CASES = [
    ("A_mon_2h", "03.08.2026", "09:00", "11:00"),   # 2 h @ 110
    ("B_mon_4h", "03.08.2026", "13:00", "17:00"),   # 4 h @ 110, same date + rate as A
    ("C_tue_control_2h", "04.08.2026", "09:00", "11:00"),  # control, different date
]


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(**kw):
    s = load_state()
    s.update(kw)
    ART.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, indent=2, ensure_ascii=False))


def short_timestamps():
    """The project-name input is maxlength=35; the shared helper's 19-char stamp overflows it
    and every later lookup-by-name then misses. Shorten the stamp for this process only."""
    import tests.invoicing._prep_flow_helpers as PF
    from datetime import datetime as _dt

    class _FakeDT(_dt):
        @classmethod
        def now(cls, tz=None):
            real = _dt.now(tz)

            class _S(str):
                def __format__(self, spec):
                    return real.strftime("%d%m_%H%M%S") if spec else str(real)

            class _W:
                def __format__(self, spec):
                    return real.strftime("%d%m_%H%M%S")

                def strftime(self, f):
                    return real.strftime(f)

            return _W()

    PF.datetime = _FakeDT


def shot(page, name):
    ART.mkdir(parents=True, exist_ok=True)
    p = ART / f"{name}.jpeg"
    page.screenshot(path=str(p), full_page=False, type="jpeg", quality=68)
    print("SHOT", p)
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


def open_invoicing(page, url, which):
    page.goto(url, wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    H.open_project_tab(page, "Invoicing", "Fakturierung")
    page.wait_for_timeout(2500)
    btns = page.locator("mat-action-list button")
    for i in range(btns.count()):
        if (btns.nth(i).inner_text() or "").strip().lower() in which:
            btns.nth(i).click()
            page.wait_for_timeout(5000)
            return True
    return False


# ────────────────────────── expand the existing invoice note ──────────────────────────
def phase_expand(page):
    """Open the billing note on the already-invoiced split project and expand it."""
    sign_in(page)
    open_invoicing(page, SPLIT_PROJECT, ("billing", "verrechnung"))
    page.wait_for_timeout(2000)

    for sel in ('mat-icon:text-is("expand_more")',
                'mat-icon[data-mat-icon-name="expand_more"]',
                'mat-expansion-panel-header:has-text("AbacusIds")',
                '.mat-expansion-panel-header'):
        loc = page.locator(sel)
        print("try", sel, loc.count())
        if loc.count():
            for i in range(loc.count()):
                try:
                    loc.nth(i).scroll_into_view_if_needed()
                    loc.nth(i).click(force=True)
                    page.wait_for_timeout(2500)
                except Exception as e:
                    print("  fail", i, e)
            if "expand_less" in page.locator("body").inner_text():
                print("EXPANDED via", sel)
                break
    page.wait_for_timeout(2500)
    ART.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(ART / "2177-abacus-note-expanded-splitproject.jpeg"),
                    full_page=True, type="jpeg", quality=72)
    print("SHOT full page")
    print("TABLES:", json.dumps(dump_table(page), indent=1, ensure_ascii=False))
    body = page.locator("body").inner_text()
    print("BODY:", " | ".join(x for x in body.split("\n") if x.strip())[-3000:])


# ────────────────────────────── build (no Abrufpauschale) ──────────────────────────────
def delete_seed_timesheet(page, url):
    """The shared build helper seeds one 'Abrufpauschale EVG' timesheet with a hand-typed price.
    Remove it so the invoice contains ONLY the bookings this probe makes."""
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    rows = page.locator("table.mat-table tbody tr.mat-row")
    print("seed rows:", rows.count())
    if not rows.count():
        return "no rows"
    # try a delete control on the first row
    r = rows.first
    for sel in ('button:has(mat-icon[data-mat-icon-name="delete"])',
                'button:has(mat-icon:text("delete"))',
                'button[color="warn"]'):
        b = r.locator(sel)
        if b.count():
            b.first.click()
            page.wait_for_timeout(2000)
            for lbl in ("Ok", "Yes", "Ja", "Delete", "Löschen"):
                c = page.locator(f'button:has-text("{lbl}")').first
                if c.count() and c.is_visible():
                    c.click()
                    page.wait_for_timeout(3000)
                    break
            page.wait_for_timeout(2000)
            return f"deleted via {sel}"
    return "NO DELETE CONTROL"


def phase_build(page):
    sign_in(page)
    items = H.capture_price_lists(page)
    pos = H.find_position(items, POSITION_EN)
    tiers = [str(t[1]) for t in H.tiers_of(pos)]
    print("TIERS:", tiers, "graduation:", pos.get("graduation"))
    save_state(tiers=tiers)

    short_timestamps()
    from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet
    name = build_active_project_with_timesheet(page, lambda *a, **k: None, project_prefix=PREFIX)
    url = page.url.split("?")[0]
    print("PROJECT:", name, url)
    save_state(project=name, url=url)
    print("SEED:", delete_seed_timesheet(page, url))
    shot(page, "merge-00-timesheet-after-seed-removal")
    print("ROWS NOW:", json.dumps(dump_table(page), ensure_ascii=False))


# ────────────────────────────── book ──────────────────────────────
def fill_field(page, fc, value):
    f = page.locator(f'input[formcontrolname="{fc}"]').first
    f.click()
    f.fill("")
    page.wait_for_timeout(250)
    f.type(value, delay=45)
    page.keyboard.press("Tab")
    page.wait_for_timeout(900)


def read_dialog(page):
    return page.evaluate(r"""()=>{
      const dlg=document.querySelector('mat-dialog-container');
      if(!dlg) return null;
      const price=dlg.querySelector('input[formcontrolname="price"]');
      const bands=[...dlg.querySelectorAll('[formarrayname] .mat-form-field, .band-row')]
        .map(e=>e.innerText.trim()).filter(Boolean);
      return {price: price?price.value:null, bands,
              total:(dlg.innerText.match(/Total:.*/)||[''])[0].trim()};
    }""")


def phase_book(page):
    st = load_state()
    sign_in(page)
    out = st.get("booked", {})
    for key, date, frm, till in CASES:
        if key in out:
            print("skip", key)
            continue
        page.goto(f"{st['url']}?navItem=timeSheet", wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(6000)
        add = page.locator(
            'button:has(mat-icon:text-is("add")), mat-icon:text-is("add_circle")').first
        add.wait_for(state="visible", timeout=20000)
        add.click()
        page.wait_for_timeout(3500)
        if not page.locator('mat-select[formcontrolname="priceList"]').count():
            raise RuntimeError(f"{key}: dialog did not open")
        em = page.locator('mat-select[formcontrolname="employees"]').first
        em.click()
        page.wait_for_timeout(1400)
        page.locator("div.cdk-overlay-pane mat-option").first.click()
        page.wait_for_timeout(600)
        page.keyboard.press("Escape")
        page.wait_for_timeout(600)
        fill_field(page, "date", date)
        fill_field(page, "fromTime", frm)
        fill_field(page, "toTime", till)
        # the dropdown now suffixes the application, e.g. "Assembly / disassembly WL (WA)"
        chosen = None
        for lbl in (f"{POSITION_EN} (WA)", POSITION_EN, f"{POSITION_DE} (WA)", POSITION_DE):
            chosen = H.select_pricelist(page, lbl)
            if chosen:
                break
        if not chosen:
            raise RuntimeError(f"{key}: position not offered")
        page.wait_for_timeout(1500)
        info = read_dialog(page)
        info["chosen"] = chosen
        print(key, json.dumps(info, ensure_ascii=False))
        shot(page, f"merge-dialog-{key}")
        save = page.locator('button[mat-flat-button][color="primary"]:has-text("save")').first
        save.wait_for(state="visible", timeout=10000)
        save.click()
        page.wait_for_timeout(4000)
        out[key] = info
        save_state(booked=out)
    shot(page, "merge-01-timesheet-three-bookings")


# ────────────────────────────── approve ──────────────────────────────
def phase_approve(page):
    from urllib.parse import quote
    st = load_state()
    sign_in(page)
    key = st["project"]
    url = ("https://st.sutertechnologies.com/projects/timeSheetsApproval"
           f"?searchInput={quote(key)}&pageSize=25&pageIndex=0")
    done = 0
    for _ in range(8):
        page.goto(url, wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(8000)
        rows = page.locator("table.mat-table tbody tr.mat-row")
        n = rows.count()
        print("rows pending:", n)
        if not n:
            break
        # every visible row must belong to THIS project before anything is clicked
        texts = [rows.nth(i).inner_text() for i in range(n)]
        assert all(key in t for t in texts), f"foreign row present: {texts}"
        b = rows.first.locator('button:has-text("Confirm"), button:has-text("Bestätigen")').first
        if not b.count():
            break
        b.click()
        page.wait_for_timeout(5000)
        done += 1
    print("approved:", done)
    save_state(approved=done)
    shot(page, "merge-02-approval-empty")


# ────────────────────────────── read + invoice ──────────────────────────────
def phase_read(page):
    st = load_state()
    sign_in(page)
    open_invoicing(page, st["url"], ("service", "dienstleistungen", "work", "arbeit"))
    page.wait_for_timeout(2500)
    t = dump_table(page)
    print("SERVICE:", json.dumps(t, indent=1, ensure_ascii=False))
    save_state(service=t)
    shot(page, "2177-merge-service-three-lines")


def phase_invoice(page):
    from tests.invoicing._prep_flow_helpers import commit_preparation_if_present
    from utils.overlay_helper import confirm_abacus_prompt
    st = load_state()
    sign_in(page)
    open_invoicing(page, st["url"], ("billing", "verrechnung"))
    print("prepared:", commit_preparation_if_present(page))
    page.wait_for_timeout(3000)
    inv = page.locator('button:has-text("Invoice"), button:has-text("Rechnung")').first
    print("invoice enabled:", inv.count() and inv.is_enabled())
    if inv.count() and inv.is_enabled():
        inv.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        inv.click()
        page.wait_for_timeout(3000)
        for lbl in ("Ok", "ok", "Yes", "Ja"):
            b = page.locator(f'button:has-text("{lbl}")').first
            if b.count() and b.is_visible():
                b.click()
                page.wait_for_timeout(3000)
                break
        confirm_abacus_prompt(page)
        page.wait_for_timeout(8000)
    # expand the note so the posted lines are visible
    hdr = page.locator('mat-expansion-panel-header')
    for i in range(hdr.count()):
        try:
            hdr.nth(i).click()
            page.wait_for_timeout(2000)
        except Exception:
            pass
    page.wait_for_timeout(2000)
    shot(page, "2177-merge-RESULT-abacusids")
    body = page.locator("body").inner_text()
    print("BILLING:", json.dumps(dump_table(page), ensure_ascii=False))
    print("BODY:", " | ".join(x for x in body.split("\n") if x.strip())[-2500:])
    save_state(billing=dump_table(page))


PHASES = {
    "expand": phase_expand,
    "build": phase_build,
    "book": phase_book,
    "approve": phase_approve,
    "read": phase_read,
    "invoice": phase_invoice,
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=list(PHASES))
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    with sync_playwright() as p:
        browser, ctx = browser_ctx(p, headless=not a.headed)
        page = ctx.new_page()
        page.set_default_timeout(30000)
        try:
            PHASES[a.phase](page)
        finally:
            ctx.close()
            browser.close()
