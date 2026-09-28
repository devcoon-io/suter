"""
SILO-2177 regression guard: a SINGLE-BAND working-hours shift must NOT be split.

Ivan's fix (workCalculation.js -> pricePerTimes.segmentsFor) now pushes ONE INVOICE RECORD PER
SEGMENT. That is what makes a Friday-into-Saturday shift bill 4h@110 + 6h@135 + 14h@140 instead of
24h@110. This test guards the other side of that change: a shift that lies wholly inside ONE band
must still produce exactly ONE invoice line, at that band's price, for the full hours.

Cases (SET, position "Assembly / disassembly WL", graduation=daytime, per HOUR,
tiers 110 / 135 / 140 / 150):
  a) Mo-Fr daytime  Thu 06.08.2026 09:00-12:00  -> 1 line, 3h @ 110 = 330
  b) Mo-Fr evening  Thu 06.08.2026 19:00-21:00  -> 1 line, 2h @ 135 = 270
  c) Mo-Fr night    Thu 06.08.2026 01:00-05:00  -> 1 line, 4h @ 135 = 540
  d) Saturday       Sat 08.08.2026 09:00-12:00  -> 1 line, 3h @ 140 = 420
  e) Sunday         Sun 09.08.2026 09:00-12:00  -> 1 line, 3h @ 150 = 450

NEVER type a price into the dialog: a hand-typed price deliberately disables the split
(pricePerTimes.isTypedByHand), which would make this test pass for the wrong reason.

The project is built fresh (gotcha 7) and therefore has a startDate >= the 27.07.2026 cutover,
so it is served by the NEW engine (api/app/lib/invoicing/), which is where the fix lives.

Run in phases so a late failure does not force a rebuild:
    python3 tests/invoicing/test_silo2177_single_band_no_split_set.py --phase build
    python3 tests/invoicing/test_silo2177_single_band_no_split_set.py --phase book
    python3 tests/invoicing/test_silo2177_single_band_no_split_set.py --phase approve
    python3 tests/invoicing/test_silo2177_single_band_no_split_set.py --phase read
    python3 tests/invoicing/test_silo2177_single_band_no_split_set.py --phase invoice
"""
import argparse
import json
import os
import re
import sys

sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

TENANT = "SET"
POSITION = "Assembly / disassembly WL"          # DE: Montage / Demontage WL
PROJECT_PREFIX = "ZZ TEST 2177 SPLIT"
BASE = "https://st.sutertechnologies.com"

ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2177_split")
STATE = Path("/private/tmp/claude-501/-Users-romanklym-Code-Work-suter/"
             "1b95e965-cca2-4c52-88cf-9b251f105ee6/scratchpad/silo2177_single_band_state.json")

# (case, label, date, from, till, tier index, expected hours)
#
# The brief asked for Thu 06.08 / Sat 08.08 / Sun 09.08, but the Create-record dialog REJECTS a
# future Date (the field goes red and Save stays disabled — today is 05.08.2026). The same
# weekday/band pattern is therefore booked on days just gone, all after the 27.07.2026 cutover.
#
# The Mo-Fr cases first ran on Thu 30.07 and every one of them billed at 150, the Su-and-holidays
# tier: the parallel agent had added "ZZ TEST 2177 FEIERTAG PAST" (2026-07-29T22:00Z = Zurich
# 30.07) to SET's shared holiday list, and buildTimeSheetRecords reads holidays at APPROVAL time.
# Moved to Tue 04.08.2026, which is clear of every holiday configured on SET.
CASES = [
    ("a", "Mo-Fr daytime", "04.08.2026", "09:00", "12:00", 0, 3.0),
    ("b", "Mo-Fr evening", "04.08.2026", "19:00", "21:00", 1, 2.0),
    ("c", "Mo-Fr night",   "04.08.2026", "01:00", "05:00", 1, 4.0),
    ("d", "Saturday",      "01.08.2026", "09:00", "12:00", 2, 3.0),
    ("e", "Sunday",        "02.08.2026", "09:00", "12:00", 3, 3.0),
]
FALLBACK_DATE = {"d": "25.07.2026", "e": "26.07.2026"}
TIER_PRICE = {0: "110", 1: "135", 2: "140", 3: "150"}


# ───────────────────────────── state ─────────────────────────────
def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {}


def save_state(**kw):
    st = load_state()
    st.update(kw)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=2))
    return st


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def shot(page, name):
    # The artifact folder is shared with the split-case agent; prefix everything so the
    # two runs never overwrite each other's evidence.
    ART.mkdir(parents=True, exist_ok=True)
    p = ART / f"singleband_{name}.jpeg"
    try:
        page.screenshot(path=str(p), full_page=False, type="jpeg", quality=65)
        log(f"  shot -> {p.name}")
    except Exception as exc:  # noqa: BLE001
        log(f"  shot FAILED {name}: {exc}")
    return str(p)


# ───────────────────────────── session ─────────────────────────────
def force_english(page):
    """Every selector in the shared build helper is English. A concurrent run flipped the
    shared account's persisted preferredLanguage to DE, which silently breaks all of them
    (utils/language_guard exists for exactly this). Re-assert EN at the start of every phase.

    Inlined on the caller's page: utils.language_guard opens its own sync_playwright, which
    cannot be nested inside ours.
    """
    try:
        page.locator('a.nav-link-icon mat-icon:has-text("account_circle")').first.click()
        page.wait_for_timeout(1500)
        dd = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
        dd.wait_for(state="visible", timeout=10000)
        before = (dd.inner_text() or "").strip()
        if before != "EN":
            dd.click()
            page.wait_for_timeout(800)
            page.locator('mat-option:has-text("EN")').first.click()
            page.wait_for_timeout(800)
            # The Update button's own label is in the PRE-change language, so match all three.
            btn = page.locator('button:has(span.mat-button-wrapper:has-text("update")), '
                               'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                               'button:has(span.mat-button-wrapper:has-text("Mettre à jour"))').first
            if btn.count() and btn.is_enabled():
                btn.click()
                page.wait_for_timeout(2500)
        log(f"account preferredLanguage was {before!r}; now EN")
        page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)
        return before
    except Exception as exc:  # noqa: BLE001
        log(f"force_english failed: {exc}")
        return None


def open_session(p, headless=True):
    # The browser MUST run on Europe/Zurich. When the user types a date the client stores the
    # LOCAL midnight of that day, and the engine then derives the band from
    # `inZone(timeSheet.date).startOf('day')` in Europe/Zurich. On this machine (Europe/Kyiv,
    # UTC+3) local midnight lands at 23:00 on the PREVIOUS Zurich day, so every band is computed
    # one day early: a Saturday booking bills at the Friday rate and a Sunday booking at the
    # Saturday rate. Verified against the deployed pricePerTimes.js — it reproduces the wrong
    # live figures exactly at UTC+3 and the right ones at UTC+2. Without this pin the run
    # measures the test machine, not the product.
    browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
    # Timezone only — a de-CH locale would also render the pre-auth login page in German and
    # break the English login selector.
    context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                  timezone_id="Europe/Zurich")
    page = context.new_page()
    page.set_default_timeout(30000)
    H.login(page, EMAIL, PASSWORD, LOGIN_URL)
    force_english(page)
    if not H.select_tenant(page, TENANT):
        raise RuntimeError(f"could not select tenant {TENANT}")
    log(f"logged in as {EMAIL}, tenant {TENANT}")
    return browser, context, page


# ───────────────────────────── booking ─────────────────────────────
def dump_dialog_controls(page):
    return page.evaluate(r"""()=>{
      const out=[];
      document.querySelectorAll('mat-dialog-container [formcontrolname]').forEach(el=>{
        const fc=el.getAttribute('formcontrolname');
        const tag=el.tagName.toLowerCase();
        let val='';
        if(tag==='input') val=el.value;
        else val=(el.innerText||'').replace(/\s+/g,' ').trim().slice(0,60);
        out.push(`${tag}[${fc}] = ${val}`);
      });
      return out;
    }""")


def set_billable(page):
    """Switch the Billable Actions select to 'Billable' when it currently reads 'Not Billable'."""
    sels = page.locator('mat-dialog-container mat-select')
    for i in range(sels.count()):
        s = sels.nth(i)
        try:
            t = (s.inner_text() or "").strip()
        except Exception:
            continue
        if re.search(r"^\s*(Not Billable|Nicht verrechenbar)\s*$", t):
            s.click()
            page.wait_for_timeout(1200)
            # text-is, otherwise "Billable" also matches "Not Billable"
            opt = page.locator('div.cdk-overlay-pane mat-option').filter(
                has_text=re.compile(r"^\s*(Billable|Verrechenbar)\s*$"))
            if opt.count():
                opt.first.click()
            else:
                page.keyboard.press("Escape")
            page.wait_for_timeout(1000)
            return True
    return False


def date_is_invalid(page):
    """True when the dialog has rejected the Date (field goes red, Save stays disabled)."""
    return page.evaluate("""()=>{
      const inp=document.querySelector('mat-dialog-container input[formcontrolname="date"]');
      if(!inp) return null;
      const ff=inp.closest('mat-form-field');
      return !!(ff && ff.className.includes('mat-form-field-invalid'));
    }""")


def zero_discount(page):
    """Clear the customer's default 10% discount so Amount == Qty x Unit price.

    Not the price field — the no-hand-typed-price rule is about `price`, which stays untouched.
    Zeroing the discount only removes a multiplier that would otherwise sit between the tier
    price and the invoice amount and muddy the read.
    """
    d = page.locator('mat-dialog-container input[formcontrolname="discount"]').first
    if d.count():
        before = d.input_value()
        d.click(click_count=3)
        page.wait_for_timeout(200)
        d.fill("0")
        d.press("Tab")
        page.wait_for_timeout(500)
        return before
    return None


def add_entry(page, project_url, case, date, frm, till, expect_price):
    """Add ONE working-hours record. Never types a price.

    Returns (date_used, dialog_price, discount_before).
    """
    tried = []
    for attempt_date in [date] + ([FALLBACK_DATE[case]] if case in FALLBACK_DATE else []):
        if not H.open_timesheet_dialog(page, project_url):
            raise RuntimeError(f"case {case}: could not open the working-hours dialog")

        H.fill_timesheet(page, date=attempt_date, frm=frm, till=till, pick_employee=True)
        if date_is_invalid(page):
            log(f"  case {case}: date {attempt_date} REJECTED by the dialog")
            tried.append(f"{attempt_date}=invalid-date")
            H.close_dialog(page)
            continue

        set_billable(page)
        chosen = H.select_pricelist(page, POSITION) or H.select_pricelist(page, "Montage / Demontage WL")
        if not chosen:
            raise RuntimeError(f"case {case}: '{POSITION}' not offered in the Price List dropdown")
        page.wait_for_timeout(1500)
        price = H.norm_price(H.read_price(page))

        if price != expect_price:
            log(f"  case {case}: dialog picked {price!r}, expected tier price {expect_price!r} "
                f"on {attempt_date}")
            tried.append(f"{attempt_date}=tier-{price}")
            if case in FALLBACK_DATE and attempt_date == date:
                H.close_dialog(page)
                continue   # e.g. 01.08 configured as a holiday -> retry on the earlier weekend

        discount_before = zero_discount(page)
        log(f"  case {case}: {attempt_date} {frm}-{till}  priceList={chosen!r}  "
            f"dialog price={price!r}  discount {discount_before!r} -> 0")
        log(f"  controls: {dump_dialog_controls(page)}")
        shot(page, f"case_{case}_dialog_{attempt_date.replace('.', '')}_"
                   f"{frm.replace(':', '')}-{till.replace(':', '')}")

        save = page.locator('mat-dialog-container button:has-text("save"), '
                            'mat-dialog-container button:has-text("Speichern")').first
        save.wait_for(state="visible", timeout=10000)
        if not save.is_enabled():
            raise RuntimeError(f"case {case}: save is disabled — form incomplete "
                               f"({dump_dialog_controls(page)})")
        save.click()
        page.wait_for_timeout(3000)
        try:
            ok = page.locator('button:has-text("Ok"), button:has-text("ok")').first
            if ok.count() and ok.is_visible():
                ok.click()
                page.wait_for_timeout(1500)
        except Exception:
            pass
        return attempt_date, price, discount_before

    raise RuntimeError(f"case {case}: no usable date (tried {tried})")


# ───────────────────────────── reading ─────────────────────────────
def timesheet_rows(page, project_url):
    page.goto(f"{project_url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(6000)
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      return [...document.querySelectorAll('tr,mat-row,[role=row]')].filter(vis)
        .map(r=>(r.innerText||'').replace(/\s+/g,' ').trim()).filter(t=>t);
    }""")


def open_invoicing(page, project_url):
    page.goto(project_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    return H.open_project_tab(page, "Invoicing", "Fakturierung")


def open_billing_service(page):
    """Inside Invoicing, open Billing (Verrechnung) then its Service (Dienstleistungen) sub-tab."""
    for lbl in ("Billing", "Verrechnung"):
        el = page.locator(f'span.mat-list-item-content:has-text("{lbl}")').first
        if el.count():
            el.click()
            page.wait_for_timeout(4000)
            break
    for lbl in ("Service", "Dienstleistungen"):
        el = page.locator(f'span.mat-list-item-content:has-text("{lbl}"), '
                          f'div.mat-tab-label:has-text("{lbl}"), b:has-text("{lbl}")').first
        if el.count():
            el.click()
            page.wait_for_timeout(4000)
            return lbl
    return None


def accumulate(page):
    """Press the 'accumulate' (switch_access_shortcut_add) action so Service itemizes."""
    try:
        sw = page.locator('mat-icon:has-text("switch_access_shortcut_add")').first
        if sw.count() and sw.is_visible():
            sw.click()
            page.wait_for_timeout(1500)
            ok = page.locator('button:has-text("ok"), button:has-text("Ok")').first
            if ok.count() and ok.is_visible():
                ok.click()
                page.wait_for_timeout(3000)
            return True
    except Exception:
        pass
    return False


def table_dump(page):
    """Every visible table, cell by cell, so nothing is lost to innerText collapsing."""
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      const tables=[...document.querySelectorAll('table')].filter(vis);
      return tables.map(t=>({
        head:[...t.querySelectorAll('thead tr')].map(r=>[...r.children].map(c=>(c.innerText||'').replace(/\s+/g,' ').trim())),
        body:[...t.querySelectorAll('tbody tr')].map(r=>[...r.children].map(c=>(c.innerText||'').replace(/\s+/g,' ').trim())),
      }));
    }""")


# ───────────────────────────── phases ─────────────────────────────
def phase_build(page):
    if not load_state().get("tiers"):
        items = H.capture_price_lists(page)
        pos = H.find_position(items, POSITION)
        if not pos:
            raise RuntimeError(f"'{POSITION}' not found in the {TENANT} price list")
        tiers = H.tiers_of(pos)
        prices = [str(t[1]) for t in tiers]
        log(f"tiers of {POSITION}: {prices}  unit={pos.get('unit')}  graduation={pos.get('graduation')}  "
            f"timeSheetWork={pos.get('timeSheetWork')}")
        save_state(tiers=prices, unit=str(pos.get("unit")), graduation=str(pos.get("graduation")))
    else:
        log(f"tiers already captured: {load_state()['tiers']}")

    page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3000)

    # MEASURED on SET: the project subName field truncates at 35 characters. The build helper
    # names projects f"{prefix}_{datetime:%d_%m_%Y_%H_%M_%S}" (19 chars of timestamp), so with
    # any prefix longer than 15 chars the stored name is CUT. Two failures follow from that:
    #   * the tail (seconds) is lost, so a same-minute build by the parallel split-case agent
    #     collides with "a project with the name ... already exists";
    #   * every later lookup searches the board for the FULL name, which no longer exists, and
    #     the run dies on a 45s "kanbanBoard-block-wrap-content" timeout with an empty board.
    # Shorten the timestamp in-process instead of editing the shared helper, which the other
    # agent is running concurrently.
    import tests.invoicing._prep_flow_helpers as PF
    real_datetime = PF.datetime

    class _ShortStamp:
        """Drop-in for the helper's `datetime`: only the project-name format is shortened."""
        @staticmethod
        def now(tz=None):
            real = real_datetime.now(tz) if tz is not None else real_datetime.now()

            class _Wrapped:
                @staticmethod
                def strftime(fmt):
                    if fmt == "%d_%m_%Y_%H_%M_%S":
                        return real.strftime("%d%m_%H%M%S")   # 11 chars, still unique per second
                    return real.strftime(fmt)
            return _Wrapped()

    prefix = f"{PROJECT_PREFIX} SB"                     # 21 + 1 + 11 = 33 chars, under the limit
    log(f"building a fresh SET project (prefix {prefix!r}) and driving it to Active …")
    PF.datetime = _ShortStamp
    try:
        name = PF.build_active_project_with_timesheet(
            page, lambda n, s, *a, **k: log(f"  build: [{s}] {n}"), project_prefix=prefix)
    finally:
        PF.datetime = real_datetime
    if len(name) > 35:
        raise RuntimeError(f"project name {name!r} is {len(name)} chars and will be truncated")
    project_url = page.url.split("?")[0]
    log(f"project {name} ({len(name)} chars) -> {project_url}")
    save_state(project_url=project_url, project_name=name)

    page.goto(project_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    body = page.locator("body").inner_text()
    m = re.search(r"(Start date|Startdatum|Start)\s*[:\n]\s*(\d{2}\.\d{2}\.\d{4})", body)
    log(f"overview start-date match: {m.group(0) if m else 'not found'}")
    shot(page, "00_project_overview_startdate")
    save_state(start_date=m.group(2) if m else None)


def phase_book(page):
    st = load_state()
    url = st["project_url"]
    booked = st.get("booked", {})
    for case, label, date, frm, till, tier, hours in CASES:
        if case in booked:
            log(f"case {case} already booked, skipping")
            continue
        log(f"booking case {case} ({label}) {date} {frm}-{till}")
        used, price, disc = add_entry(page, url, case, date, frm, till, TIER_PRICE[tier])
        booked[case] = {"label": label, "date": used, "from": frm, "till": till,
                        "hours": hours, "tier": tier, "expect_price": TIER_PRICE[tier],
                        "dialog_price": price, "discount_was": disc}
        save_state(booked=booked)
    rows = timesheet_rows(page, url)
    log("TIME SHEET rows after booking:")
    for r in rows:
        log(f"   | {r}")
    shot(page, "01_timesheet_all_five_records")
    save_state(timesheet_rows=rows)


def sign_one_record(page, url, row_index):
    """Run the signature wizard for one Time Sheet row. Returns True if it completed."""
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    rows = page.locator("table tbody tr")
    if row_index >= rows.count():
        return False
    pencil = rows.nth(row_index).locator('mat-icon:text-is("edit")').first
    if not pencil.count():
        log(f"  row {row_index}: no signature pencil")
        return False
    pencil.click()
    page.wait_for_timeout(3000)
    for label in ("next", "weiter"):
        b = page.locator(f'button:has-text("{label}")').first
        if b.count() and b.is_visible():
            b.click()
            page.wait_for_timeout(2500)
            break
    ok = page.locator('button[mat-flat-button][color="primary"]:has-text("ok")').first
    if ok.count() and ok.is_visible():
        ok.click()
        page.wait_for_timeout(3500)
    send = page.locator('button:has-text("Send to customer")').first
    if send.count() and send.is_visible():
        send.click()
        page.wait_for_timeout(3000)
    close = page.locator('mat-icon:has-text("close")').first
    if close.count() and close.is_visible():
        close.click()
        page.wait_for_timeout(2500)
    H.clear_overlays(page)
    return True


def approval_rows(page):
    """Every visible approval row with its index, text and whether it has a Confirm button."""
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      return [...document.querySelectorAll('table tbody tr')].filter(vis).map((r,i)=>({
        i, text:(r.innerText||'').replace(/\s+/g,' ').trim(),
        buttons:[...r.querySelectorAll('button')].map(b=>(b.innerText||'').replace(/\s+/g,' ').trim()),
      }));
    }""")


def phase_approve(page):
    st = load_state()
    url, name = st["project_url"], st["project_name"]

    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(6000)
    shot(page, "02_timesheet_before_signing")
    n_rows = page.locator("table tbody tr").count()
    log(f"time sheet has {n_rows} row(s) before signing")

    for i in range(n_rows):
        log(f"signing row {i} …")
        try:
            sign_one_record(page, url, i)
        except Exception as exc:  # noqa: BLE001
            log(f"  row {i} signing error: {exc}")
            H.close_dialog(page)
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    shot(page, "03_timesheet_after_signing")

    # Approve on the GLOBAL page. EVERY row has its own Confirm, so scope to OUR project.
    page.goto(f"{BASE}/projects/timeSheetsApproval", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(8000)
    shot(page, "04_global_approval_page")
    log(f"approval page url: {page.url}")
    rows = approval_rows(page)
    log(f"{len(rows)} approval row(s); mine match {name!r}")
    for r in rows[:40]:
        log(f"   [{r['i']}] buttons={r['buttons']} | {r['text'][:150]}")


def phase_confirm(page):
    """Approve ONLY this project's rows on the global approval page.

    Every row on /projects/timeSheetsApproval carries its own Confirm, including other people's
    projects and the parallel agent's 'ZZ TEST 2177 SPLIT_05_08_2026_11_39'. Match the full
    project name and re-query after each click, because confirming re-renders the table and
    every index shifts.
    """
    st = load_state()
    name = st["project_name"]
    confirmed = []
    for _ in range(12):
        page.goto(f"{BASE}/projects/timeSheetsApproval", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(7000)
        rows = approval_rows(page)
        mine = [r for r in rows if name in r["text"]]
        log(f"{len(rows)} row(s) total, {len(mine)} mine")
        if not mine:
            break
        target = mine[0]
        log(f"  confirming row [{target['i']}]: {target['text'][:130]}")
        btn = page.locator("table tbody tr").nth(target["i"]).locator(
            'button:has-text("Confirm"), button:has-text("Bestätigen")').first
        if not btn.count():
            log("  no Confirm button on that row — stopping")
            break
        # Re-read the row text straight off the button's own row: a stale index would approve
        # somebody else's timesheet, which is not recoverable.
        row_text = page.locator("table tbody tr").nth(target["i"]).inner_text().replace("\n", " ")
        if name not in row_text:
            log(f"  row [{target['i']}] no longer mine ({row_text[:120]}) — refusing to click")
            break
        btn.click()
        page.wait_for_timeout(4000)
        for lbl in ("Ok", "ok", "Yes", "Ja"):
            b = page.locator(f'button:has-text("{lbl}")').first
            if b.count() and b.is_visible():
                b.click()
                page.wait_for_timeout(2500)
                break
        confirmed.append(target["text"][:130])
    log(f"confirmed {len(confirmed)} row(s) for {name}")
    for c in confirmed:
        log(f"   ok | {c}")
    shot(page, "05_approval_page_after_confirm")
    save_state(confirmed=confirmed)


def phase_read(page):
    st = load_state()
    url = st["project_url"]
    tab = open_invoicing(page, url)
    log(f"opened tab: {tab}")
    sub = open_billing_service(page)
    log(f"opened billing sub-tab: {sub}")
    accumulate(page)
    sub = open_billing_service(page)
    page.wait_for_timeout(2000)
    shot(page, "06_invoicing_service_lines")
    dump = table_dump(page)
    log("SERVICE TABLES:")
    log(json.dumps(dump, indent=2, ensure_ascii=False))
    save_state(service_tables=dump)


def billed_totals(page):
    """The 'Total Billed' / 'Accumulated to billing' footer under the Service table."""
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      const out={};
      [...document.querySelectorAll('div,span,p')].filter(vis).forEach(el=>{
        const t=(el.innerText||'').replace(/\s+/g,' ').trim();
        let m=t.match(/^(Total Billed|Verrechnet)\s*:?\s*([\d'’.,]+)$/);
        if(m) out.billed=m[2];
        m=t.match(/^(Accumulated to billing|Kumuliert)\s*:?\s*([\d'’.,]+)$/);
        if(m) out.accumulated=m[2];
      });
      return out;
    }""")


def phase_invoice(page):
    st = load_state()
    url = st["project_url"]
    open_invoicing(page, url)
    sub = open_billing_service(page)
    before = billed_totals(page)
    log(f"before invoicing: {before}")
    shot(page, "08_before_invoicing")

    for lbl in ("Billing", "Verrechnung"):
        el = page.locator(f'span.mat-list-item-content:has-text("{lbl}")').first
        if el.count():
            el.click()
            page.wait_for_timeout(4000)
            break

    from tests.invoicing._prep_flow_helpers import commit_preparation_if_present
    committed = commit_preparation_if_present(page)
    log(f"preparation committed: {committed}")
    shot(page, "09_after_preparation")

    btn = page.locator('button[mat-raised-button][color="primary"]:has-text("invoice"), '
                       'button[mat-raised-button][color="primary"]:has-text("Rechnung")').first
    if not btn.count():
        log("no invoice button found")
    else:
        log(f"invoice button enabled={btn.is_enabled()}")
        btn.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        btn.click()
        page.wait_for_timeout(3500)
        for lbl in ("ok", "Ok", "Yes", "Ja"):
            b = page.locator(f'button[mat-flat-button][color="primary"]:has-text("{lbl}"), '
                             f'button:has-text("{lbl}")').first
            if b.count() and b.is_visible():
                b.click()
                page.wait_for_timeout(4000)
                break
        from utils.overlay_helper import confirm_abacus_prompt
        try:
            confirm_abacus_prompt(page)
        except Exception as exc:  # noqa: BLE001
            log(f"abacus prompt helper: {exc}")
        page.wait_for_timeout(4000)
    shot(page, "10_after_invoice_click")
    log(f"billing view text: {page.locator('body').inner_text()[:1500]!r}")

    open_invoicing(page, url)
    open_billing_service(page)
    page.wait_for_timeout(2500)
    after = billed_totals(page)
    log(f"after invoicing: {after}")
    log("SERVICE TABLES AFTER INVOICING:")
    log(json.dumps(table_dump(page), indent=2, ensure_ascii=False))
    shot(page, "11_service_after_invoicing")
    save_state(billed_before=before, billed_after=after)


def phase_holidays(page):
    """Record SET's holiday list. It is shared, the parallel agent mutates it, and
    buildTimeSheetRecords reads it at APPROVAL time — so a holiday landing on one of my
    booked dates silently moves that case into the Su-and-holidays band."""
    seen = []

    def on_resp(r):
        try:
            if "/api/" in r.url and "json" in (r.headers.get("content-type") or ""):
                t = r.text()
                if '"holidays"' in t:
                    seen.append(json.loads(t))
        except Exception:
            pass

    page.on("response", on_resp)
    try:
        page.goto(f"{BASE}/admin/company", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(6000)
    finally:
        page.remove_listener("response", on_resp)

    found = []

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("holidays"), list) and o["holidays"] not in found:
                found.append(o["holidays"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    for body in seen:
        walk(body)
    lst = max(found, key=len) if found else []
    log(f"SET holidays ({len(lst)}):")
    booked_dates = {c[2] for c in CASES}
    zurich = []
    for h in lst:
        import datetime as _dt
        raw = h.get("date")
        try:
            # holidayKeys() formats the instant in Europe/Zurich; +02:00 in August.
            z = (_dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
                 + _dt.timedelta(hours=2)).strftime("%d.%m.%Y")
        except Exception:
            z = "?"
        zurich.append(z)
        flag = "  <-- COLLIDES WITH A BOOKED CASE" if z in booked_dates else ""
        log(f"   {raw} -> Zurich {z} | {h.get('name')} | recurring={h.get('recurring')}{flag}")
    save_state(holidays=[{"raw": h.get("date"), "zurich": z, "name": h.get("name"),
                          "recurring": h.get("recurring")} for h, z in zip(lst, zurich)])
    shot(page, "07_set_holidays")


def phase_api(page):
    """Dump the RAW payloads behind the Service view.

    The Service table renders `record.text`, which workCalculation builds as
    `invoiceText + ' ' + moment(timeSheet.date).format('DD.MM.YYYY')` in SERVER-LOCAL time,
    while the billed line's own `date` comes from `segment.date` in Europe/Zurich. Those two
    can disagree, so the rendered date is not evidence of what was billed. Read the records.
    """
    st = load_state()
    url = st["project_url"]
    project_id = url.rstrip("/").split("/")[-1]

    captured = []

    def on_response(r):
        try:
            if "/api/" in r.url and r.request.method == "GET" and "json" in (
                    r.headers.get("content-type") or ""):
                captured.append((r.url, r.json()))
        except Exception:
            pass

    page.on("response", on_response)
    try:
        open_invoicing(page, url)
        open_billing_service(page)
        page.wait_for_timeout(4000)
    finally:
        page.remove_listener("response", on_response)

    for u, body in captured:
        txt = json.dumps(body, ensure_ascii=False)
        if '"records"' in txt and "quantity" in txt:
            log(f"--- {u.split('?')[0]} ---")
            def walk(o):
                if isinstance(o, dict):
                    if "quantity" in o and "price" in o and "text" in o:
                        log(f"  RECORD text={o.get('text')!r} date={o.get('date')!r} "
                            f"qty={o.get('quantity')!r} price={o.get('price')!r} "
                            f"discount={o.get('discount')!r} total={o.get('total')!r} "
                            f"invoiceType={o.get('invoiceType')!r}")
                    for v in o.values():
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)
            walk(body)

    # The timesheet documents themselves: stored date / fromTime / workTime / price / records
    raw = page.evaluate("""async (pid) => {
      const r = await fetch('/api/timeSheets?project=' + pid, {credentials:'include'});
      return {status: r.status, body: await r.text()};
    }""", project_id)
    log(f"/api/timeSheets status={raw['status']}")
    try:
        docs = json.loads(raw["body"])
    except Exception:
        log(f"  body(500): {raw['body'][:500]}")
        docs = None
    if docs:
        items = docs if isinstance(docs, list) else (docs.get("timeSheets") or docs.get("data") or [])
        log(f"  {len(items)} timesheet doc(s)")
        for d in items:
            log(f"  TS _id=…{str(d.get('_id'))[-6:]} date={d.get('date')!r} "
                f"fromTime={d.get('fromTime')!r} toTime={d.get('toTime')!r} "
                f"workTime={d.get('workTime')!r} price={d.get('price')!r} "
                f"approval={d.get('approval')!r} discount={d.get('discount')!r}")
            for rec in (d.get("records") or []):
                log(f"      -> rec date={rec.get('date')!r} qty={rec.get('quantity')!r} "
                    f"price={rec.get('price')!r} text={rec.get('text')!r}")
        save_state(timesheet_docs=items)


PHASES = {"build": phase_build, "book": phase_book, "approve": phase_approve,
          "confirm": phase_confirm, "read": phase_read, "api": phase_api,
          "holidays": phase_holidays, "invoice": phase_invoice}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True)
    ap.add_argument("--headed", action="store_true", default=False)
    args = ap.parse_args()
    ART.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser, context, page = open_session(p, headless=not args.headed)
        try:
            for ph in args.phase.split(","):
                log(f"===== PHASE {ph} =====")
                PHASES[ph](page)
        except Exception as exc:  # noqa: BLE001
            log(f"!!! phase failed: {type(exc).__name__}: {exc}")
            shot(page, f"ERROR_{args.phase.replace(',', '_')}")
            raise
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
