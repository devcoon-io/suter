"""
SILO-2177 re-check of comment 47927 (SET, staging) after Roman RESTORED the price-list tiers.

Position "Assembly / disassembly WL" (DE "Montage / Demontage WL"), graduation=daytime, unit=hour,
tiers  [0] Mo-Fr day 110  [1] evening/night 135  [2] Saturday 140  [3] Sunday & holidays 150.

Scope of THIS run (items 1 and 2 of the comment, plus a re-confirmation of the split):

  A  the split, with the restored tiers
       A1  single-band weekday  Mon 03.08.2026 09:00-12:00      -> must stay ONE line, 3h @ 110
       A2  crosses 18:00        Thu 06.08.2026 17:00-20:00      -> 1h @ 110 + 2h @ 135
       A3  HEADLINE             Fri 07.08.2026 14:00 + 24h      -> 4h @ 110 + 6h @ 135 + 14h @ 140
                                                                   = 440 + 810 + 1960 = 3'210.00
  B  item 1, the holiday preview
       holiday QA-2177-B on Wed 05.08.2026 (a PAST weekday - the record date picker caps at today)
       B1  holiday shift       Wed 05.08.2026 09:00-12:00       -> dialog preview AND invoice = 150
       B2  weekday control     Tue 04.08.2026 09:00-12:00       -> dialog preview AND invoice = 110
  C  item 2, the line date
       holiday QA-2177-C on Thu 30.07.2026
       C1  crosses midnight    Wed 29.07.2026 20:00 + 8h        -> 4h @ 135 dated 29.07
                                                                 + 4h @ 150 dated 30.07
       The reported defect is the second line printing 29.07 (the BOOKING date) although its
       hours fall on 30.07.

Why TWO holidays: the invoice groups records by (date, price), so B1's holiday segment and C1's
holiday segment would fold into one line if they shared a date. Every (date, price) pair produced
by the six bookings below is unique, so each segment is readable on its own line.

Never type a price: a hand-typed price disables the split (isTypedByHand), which would make the
run pass or fail for the wrong reason. The customer's default discount IS zeroed - that is a
multiplier between tier and amount, not a price - so Amount == Qty x Unit price and the headline
can be compared with 3'210.00 gross directly.

Browser pinned to Europe/Zurich: the client stores the record date as browser-local midnight and
the server re-reads it with moment.tz(..., 'Europe/Zurich').

Phases:
    --phase tiers | holidays | build | resume | book | sign | confirm | read | api | invoice

`resume` exists because `build` can die at Offered -> Ordered with "An Abacus error has occurred";
it re-opens the half-built project by name and drives it Ordered -> Ready -> Active itself.

RESULT of the 10.08.2026 run on bundle main.9ed6de7170b05453.js, project
"QA 2177 RC_1008_080422" (…/projects/kanbanBoard/6a79861569920db62c0142e3):
  * all three A cases split exactly as specified, headline gross = 3'210.00 on THREE lines;
  * item 1 NOT reproduced - the dialog previews 150 on the holiday and the invoice bills 150;
  * item 2 NOT reproduced - every split line prints the date of ITS OWN hours (the 4 h at 150
    booked on 29.07 prints 30.07.2026);
  * BLOCKED at the very last step: POST /api/billing answers 500 with the Abacus error
    "Entry of field Cust. addr. is mandatory", so `Billed` stays 0.00 and no invoice is posted.
    The itemised lines above are the Invoicing > Billing > Service list, i.e. the invoice content
    the app computed from the approved records.
"""
import argparse
import json
import re
import sys

sys.dont_write_bytecode = True
from datetime import datetime
from pathlib import Path

sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

TENANT = "SET"
POSITION = "Assembly / disassembly WL"
POSITION_DE = "Montage / Demontage WL"
PROJECT_PREFIX = "QA 2177 RC"          # 10 chars; + "_" + 11-char stamp = 22 (subName caps at 35)
BASE = "https://st.sutertechnologies.com"

ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2177_recheck")
STATE = Path("/private/tmp/claude-501/-Users-romanklym-Code-Work-suter/"
             "34ae903d-dade-4398-aa15-6c4593af2461/scratchpad/silo2177_recheck_state.json")

HOLIDAYS = [("05.08.2026", "QA 2177 Feiertag B"),      # Wednesday, for item 1
            ("30.07.2026", "QA 2177 Feiertag C")]      # Thursday,  for item 2

# id, purpose, date, fromTime, toTime, manual workTime, expected dialog price, expected segments
CASES = [
    ("A1", "single-band weekday (must NOT split)", "03.08.2026", "09:00", "12:00", None,
     "110", [("03.08.2026", 3.0, 110)]),
    ("A2", "crosses 18:00", "06.08.2026", "17:00", "20:00", None,
     "110", [("06.08.2026", 1.0, 110), ("06.08.2026", 2.0, 135)]),
    ("A3", "HEADLINE Friday 14:00 + 24 h", "07.08.2026", "14:00", "14:00", "24:00",
     "110", [("07.08.2026", 4.0, 110), ("07.08.2026", 6.0, 135), ("08.08.2026", 14.0, 140)]),
    ("B1", "holiday weekday", "05.08.2026", "09:00", "12:00", None,
     "150", [("05.08.2026", 3.0, 150)]),
    ("B2", "ordinary weekday control, same week", "04.08.2026", "09:00", "12:00", None,
     "110", [("04.08.2026", 3.0, 110)]),
    ("C1", "crosses midnight into a holiday", "29.07.2026", "20:00", "04:00", "08:00",
     "135", [("29.07.2026", 4.0, 135), ("30.07.2026", 4.0, 150)]),
]


# ───────────────────────────── state / logging ─────────────────────────────
def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(**kw):
    st = load_state()
    st.update(kw)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=2, default=str))
    return st


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def shot(page, name):
    ART.mkdir(parents=True, exist_ok=True)
    p = ART / f"{name}.jpeg"
    try:
        page.screenshot(path=str(p), full_page=False, type="jpeg", quality=70)
        log(f"  shot -> {p.name}")
    except Exception as exc:  # noqa: BLE001
        log(f"  shot FAILED {name}: {exc}")
    return str(p)


# ───────────────────────────── session ─────────────────────────────
def force_english(page):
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
    browser = p.chromium.launch(headless=headless, args=["--window-size=1920,1080"])
    context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                  timezone_id="Europe/Zurich")
    from utils.overlay_helper import install_overlay_neutralizer
    install_overlay_neutralizer(context)
    page = context.new_page()
    page.set_default_timeout(30000)

    last = None
    for attempt in range(1, 4):                       # H.login is flaky, wrap it in a retry
        try:
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            last = None
            break
        except Exception as exc:  # noqa: BLE001
            last = exc
            log(f"login attempt {attempt} failed: {type(exc).__name__}: {exc}")
            page.wait_for_timeout(4000)
    if last:
        raise last
    if "/expires" in page.url:
        raise RuntimeError(f"account landed on {page.url} - expired password")
    force_english(page)
    if not H.select_tenant(page, TENANT):
        raise RuntimeError(f"could not select tenant {TENANT}")
    log(f"logged in as {EMAIL}, tenant {TENANT}")
    return browser, context, page


def build_hash(page):
    got = page.evaluate("""()=>[...document.querySelectorAll('script[src]')]
        .map(s=>s.getAttribute('src')).filter(s=>/main\\./.test(s))""")
    log(f"live bundle: {got}")
    return got


# ───────────────────────────── dialog helpers ─────────────────────────────
def fill_field(page, fc, value):
    el = page.locator(f'mat-dialog-container input[formcontrolname="{fc}"]').first
    if not el.count():
        el = page.locator(f'input[formcontrolname="{fc}"]').first
    el.click(click_count=3)
    page.wait_for_timeout(200)
    el.fill(value)
    el.press("Tab")
    page.wait_for_timeout(1200)


def read_dialog(page):
    """Exactly what the DIALOG previews: band rows, their prices, single price, total, workTime."""
    return page.evaluate(r"""()=>{
      const box=document.querySelector('[formarrayname="bandPrices"]');
      const rows=box?[...box.querySelectorAll('mat-form-field')].map(f=>({
          label:(f.querySelector('mat-label')?.innerText||'').replace(/\s+/g,' ').trim(),
          price:(f.querySelector('input')?.value||'').trim()})):[];
      const v=fc=>{const e=document.querySelector('mat-dialog-container input[formcontrolname="'+fc+'"]');
                   return e?e.value:null;};
      const totalEl=document.querySelector('.band-prices-total');
      return {bandRows:rows,
              singlePrice:v('price'),
              total: totalEl?(totalEl.innerText||'').replace(/\s+/g,' ').trim():null,
              workTime:v('workTime'), date:v('date'),
              fromTime:v('fromTime'), toTime:v('toTime'),
              discount:v('discount')};
    }""")


def date_is_invalid(page):
    return page.evaluate("""()=>{
      const inp=document.querySelector('mat-dialog-container input[formcontrolname="date"]');
      if(!inp) return null;
      const ff=inp.closest('mat-form-field');
      return !!(ff && ff.className.includes('mat-form-field-invalid'));
    }""")


def set_billable(page):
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
            opt = page.locator('div.cdk-overlay-pane mat-option').filter(
                has_text=re.compile(r"^\s*(Billable|Verrechenbar)\s*$"))
            if opt.count():
                opt.first.click()
            else:
                page.keyboard.press("Escape")
            page.wait_for_timeout(1000)
            return True
    return False


def zero_discount(page):
    """Clear the customer's default discount so Amount == Qty x Unit price (never the price field)."""
    d = page.locator('mat-dialog-container input[formcontrolname="discount"]').first
    if d.count():
        before = d.input_value()
        d.click(click_count=3)
        page.wait_for_timeout(200)
        d.fill("0")
        d.press("Tab")
        page.wait_for_timeout(600)
        return before
    return None


def add_entry(page, url, case, date, frm, till, work, expect_price):
    if not H.open_timesheet_dialog(page, url):
        raise RuntimeError(f"{case}: the working-hours dialog did not open")
    # employee
    em = page.locator('mat-select[formcontrolname="employees"]').first
    em.click()
    page.wait_for_timeout(1400)
    page.locator("div.cdk-overlay-pane mat-option").first.click()
    page.wait_for_timeout(700)
    page.keyboard.press("Escape")
    page.wait_for_timeout(600)

    fill_field(page, "date", date)
    if date_is_invalid(page):
        raise RuntimeError(f"{case}: the dialog REJECTED the date {date}")
    fill_field(page, "fromTime", frm)
    fill_field(page, "toTime", till)
    if work:
        fill_field(page, "workTime", work)

    set_billable(page)
    chosen = H.select_pricelist(page, POSITION) or H.select_pricelist(page, POSITION_DE)
    if not chosen:
        raise RuntimeError(f"{case}: {POSITION!r} not offered in the Price List dropdown")
    page.wait_for_timeout(1800)
    if work:                                    # the price list re-derives workTime; re-assert it
        cur = read_dialog(page).get("workTime")
        if (cur or "").strip() != work:
            fill_field(page, "workTime", work)
    disc_before = zero_discount(page)
    page.wait_for_timeout(800)

    info = read_dialog(page)
    info["chosen"] = chosen
    info["discount_was"] = disc_before
    info["expect_price"] = expect_price
    log(f"  {case} DIALOG: {json.dumps(info, ensure_ascii=False)}")
    shot(page, f"dialog-{case}-{date.replace('.', '')}-{frm.replace(':', '')}")

    save = page.locator('mat-dialog-container button:has-text("save"), '
                        'mat-dialog-container button:has-text("Speichern")').first
    save.wait_for(state="visible", timeout=10000)
    if not save.is_enabled():
        raise RuntimeError(f"{case}: Save is disabled - form incomplete ({info})")
    save.click()
    page.wait_for_timeout(3500)
    for lbl in ("Ok", "ok"):
        b = page.locator(f'button:has-text("{lbl}")').first
        if b.count() and b.is_visible():
            b.click()
            page.wait_for_timeout(1500)
            break
    return info


# ───────────────────────────── phases ─────────────────────────────
def phase_tiers(page):
    build_hash(page)
    items = H.capture_price_lists(page, navs=("work",))
    pos = H.find_position(items, POSITION)
    if not pos:
        raise RuntimeError(f"{POSITION!r} not found in the {TENANT} price list")
    tiers = H.tiers_of(pos)
    log(f"POSITION {H.txt(pos.get('description'))!r} / invoiceText {H.txt(pos.get('invoiceText'))!r}")
    log(f"  graduation={pos.get('graduation')} unit={pos.get('unit')} "
        f"timeSheetWork={pos.get('timeSheetWork')}")
    for i, (days, price) in enumerate(tiers):
        log(f"  tier[{i}] days={days!r} price={price!r}")
    page.goto(f"{BASE}/admin/priceList?navItem=work", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    shot(page, "00-pricelist-tiers-restored-110-135-140-150")
    save_state(tiers=[str(t[1]) for t in tiers],
               tier_days=[str(t[0]) for t in tiers],
               graduation=str(pos.get("graduation")), unit=str(pos.get("unit")),
               invoice_text=H.txt(pos.get("invoiceText")))


def read_holidays(page):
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
        page.goto(f"{BASE}/admin/company?navItem=info", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(7000)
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
    import datetime as _dt
    out = []
    for h in lst:
        raw = h.get("date")
        try:
            z = (_dt.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                 + _dt.timedelta(hours=2)).strftime("%d.%m.%Y")
        except Exception:
            z = "?"
        out.append({"raw": raw, "zurich": z, "name": h.get("name"),
                    "recurring": h.get("recurring")})
    return out


def phase_holidays(page):
    before = read_holidays(page)
    log(f"HOLIDAYS BEFORE ({len(before)}):")
    for h in before:
        log(f"   {h['raw']} -> Zurich {h['zurich']} | {h['name']!r} recurring={h['recurring']}")
    booked_dates = {c[2] for c in CASES} | {d for d, _ in HOLIDAYS}
    for h in before:
        if h["zurich"] in booked_dates:
            log(f"   NOTE existing holiday collides with a booked date: {h['zurich']} {h['name']!r}")

    for date, name in HOLIDAYS:
        if any(h["zurich"] == date for h in before):
            log(f"holiday already configured on {date}: "
                f"{[h['name'] for h in before if h['zurich'] == date]}")
            continue
        log(f"adding holiday {name!r} on {date} …")
        el = page.locator('.holidays-list input[formcontrolname="date"]').first
        if not el.count():
            el = page.locator('input[formcontrolname="date"]').first
        el.click(click_count=3)
        page.wait_for_timeout(200)
        el.fill(date)
        el.press("Tab")
        page.wait_for_timeout(1200)
        page.locator('.holidays-list input[formcontrolname="name"]').first.fill(name)
        page.wait_for_timeout(500)
        btn = page.locator('.holidays-list button[mat-raised-button]').first
        log(f"   add button enabled={btn.is_enabled()}")
        btn.click()
        page.wait_for_timeout(3500)

    shot(page, "01-holidays-added-before-reload")
    page.reload()
    page.wait_for_timeout(7000)
    after = read_holidays(page)
    log(f"HOLIDAYS AFTER RELOAD ({len(after)}):")
    for h in after:
        log(f"   {h['raw']} -> Zurich {h['zurich']} | {h['name']!r} recurring={h['recurring']}")
    shot(page, "02-holidays-persisted-after-reload")
    mine = [h for h in after if h["zurich"] in {d for d, _ in HOLIDAYS}]
    save_state(holidays_before=before, holidays_after=after, holidays_mine=mine)
    missing = [d for d, _ in HOLIDAYS if not any(h["zurich"] == d for h in after)]
    if missing:
        raise RuntimeError(f"holidays did not persist: {missing}")
    log(f"holidays under test persisted: {mine}")


def phase_build(page):
    import tests.invoicing._prep_flow_helpers as PF
    real_datetime = PF.datetime

    class _ShortStamp:
        @staticmethod
        def now(tz=None):
            real = real_datetime.now(tz) if tz is not None else real_datetime.now()

            class _Wrapped:
                @staticmethod
                def strftime(fmt):
                    return real.strftime("%d%m_%H%M%S" if fmt == "%d_%m_%Y_%H_%M_%S" else fmt)
            return _Wrapped()

    log(f"building a fresh {TENANT} project (prefix {PROJECT_PREFIX!r}) and driving it to Active …")
    PF.datetime = _ShortStamp
    try:
        name = PF.build_active_project_with_timesheet(
            page, lambda n, s, *a, **k: log(f"  build: [{s}] {n}"), project_prefix=PROJECT_PREFIX)
    finally:
        PF.datetime = real_datetime
    url = page.url.split("?")[0]
    log(f"project {name!r} ({len(name)} chars) -> {url}")
    save_state(project_name=name, project_url=url)
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    shot(page, "03-project-active-overview")


def open_project_by_name(page, name):
    """Open a project card from the board by its exact name. Returns the project URL."""
    page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
    page.locator('div.kanbanBoard-block-wrap-content').first.wait_for(state="visible", timeout=45000)
    page.wait_for_timeout(1500)
    for ab in page.locator('button:has-text("All"), button:has-text("all")').all():
        try:
            ab.click()
            page.wait_for_timeout(150)
        except Exception:
            pass
    page.wait_for_timeout(1200)
    link = page.locator(f'b.titleTextFont:has-text("{name}")').first
    if not link.count():
        box = page.locator('mat-form-field input[type="text"]').first
        if box.count():
            box.click()
            box.fill(name)
            page.wait_for_timeout(600)
            box.press("Enter")
            page.wait_for_timeout(5000)
            link = page.locator(f'b.titleTextFont:has-text("{name}")').first
    link.wait_for(state="visible", timeout=20000)
    link.scroll_into_view_if_needed()
    page.wait_for_timeout(400)
    link.click()
    page.wait_for_timeout(4000)
    return page.url.split("?")[0]


def dump_checklist(page):
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      const out=[];
      [...document.querySelectorAll('mat-list-option, mat-checkbox, .mat-list-item')].filter(vis)
        .forEach((el,i)=>{
          const pc=el.querySelector('mat-pseudo-checkbox');
          out.push({i, tag:el.tagName.toLowerCase(),
            text:(el.innerText||'').replace(/\s+/g,' ').trim().slice(0,80),
            selected: el.getAttribute('aria-selected'),
            pseudo: pc ? (pc.className.includes('mat-pseudo-checkbox-checked')?'checked':'unchecked') : null,
            cls: el.className});
        });
      return out;
    }""")


def transition(page, label, untick=("abacus",)):
    """Run a stage transition: open the checklist, tick everything EXCEPT the `untick` items."""
    btn = page.locator(f'button[mat-raised-button]:has-text("{label}")').first
    btn.wait_for(state="visible", timeout=15000)
    btn.click()
    page.wait_for_timeout(2500)
    log(f"  {label} checklist: {json.dumps(dump_checklist(page), ensure_ascii=False)[:1500]}")

    opts = page.locator('mat-list-option:not(.mat-list-item-disabled)')
    for i in range(opts.count()):
        o = opts.nth(i)
        try:
            t = (o.inner_text() or "").lower()
            want = not any(u in t for u in untick)
            sel = o.get_attribute("aria-selected") == "true"
            if sel != want:
                o.click()
                page.wait_for_timeout(350)
                log(f"    toggled {t.strip()[:50]!r} -> {want}")
        except Exception as exc:  # noqa: BLE001
            log(f"    checklist row {i}: {exc}")

    cbs = page.locator('mat-dialog-container mat-pseudo-checkbox, mat-pseudo-checkbox')
    for i in range(cbs.count()):
        try:
            cb = cbs.nth(i)
            if not cb.is_visible():
                continue
            host = cb.evaluate("e=>{const p=e.closest('mat-list-option,mat-checkbox,label,div');"
                               "return p?(p.innerText||'').trim().slice(0,60):'';}")
            checked = "mat-pseudo-checkbox-checked" in (cb.get_attribute("class") or "")
            want = not any(u in host.lower() for u in untick)
            if checked != want:
                cb.click()
                page.wait_for_timeout(350)
                log(f"    pseudo {host!r} -> {want}")
        except Exception:
            pass
    page.wait_for_timeout(1000)
    log(f"  {label} checklist AFTER: "
        f"{json.dumps(dump_checklist(page), ensure_ascii=False)[:1500]}")
    shot(page, f"transition-{label.lower()}-checklist")

    go = page.locator(f'button[mat-flat-button]:has-text("{label}")').first
    go.wait_for(state="visible", timeout=10000)
    go.click()
    page.wait_for_timeout(3500)
    from utils.overlay_helper import confirm_abacus_prompt
    try:
        confirm_abacus_prompt(page)
    except Exception as exc:  # noqa: BLE001
        log(f"  abacus prompt helper: {exc}")
    page.wait_for_timeout(2500)


def phase_resume(page):
    """Drive the already-created Offered project forward with 'Use Abacus' UNTICKED.

    Offered -> Ordered is a silent no-op on this build while the Abacus item is ticked (it
    answers with 'An Abacus error has occurred' and the project stays Offered).
    """
    st = load_state()
    name = st.get("resume_name") or st.get("project_name")
    if not name:
        raise RuntimeError("no project name in state - run --phase build first")
    url = open_project_by_name(page, name)
    log(f"opened {name!r} -> {url}")
    save_state(project_name=name, project_url=url)

    body = page.locator("body").inner_text()
    stage = re.search(r"\((Offered|Ordered|Ready|Prepared|Active)\)", body)
    log(f"current stage: {stage.group(1) if stage else 'unknown'}")

    if stage and stage.group(1) == "Offered":
        transition(page, "Ordered")
        url = open_project_by_name(page, name)
        body = page.locator("body").inner_text()
        stage = re.search(r"\((Offered|Ordered|Ready|Prepared|Active)\)", body)
        log(f"after Ordered: {stage.group(1) if stage else 'unknown'}")
        shot(page, "03a-project-ordered")
        if not stage or stage.group(1) != "Ordered":
            raise RuntimeError("project did not reach Ordered")

    if stage and stage.group(1) == "Ordered":
        assign_device(page, name)
        url = open_project_by_name(page, name)
        transition(page, "Ready")
        url = open_project_by_name(page, name)
        body = page.locator("body").inner_text()
        stage = re.search(r"\((Offered|Ordered|Ready|Prepared|Active)\)", body)
        log(f"after Ready: {stage.group(1) if stage else 'unknown'}")
        shot(page, "03b-project-ready")

    transition(page, "Active")
    url = open_project_by_name(page, name)
    body = page.locator("body").inner_text()
    stage = re.search(r"\((Offered|Ordered|Ready|Prepared|Active)\)", body)
    log(f"after Active: {stage.group(1) if stage else 'unknown'}")
    shot(page, "03c-project-active")
    save_state(project_url=page.url.split("?")[0],
               stage=stage.group(1) if stage else None)
    if not stage or stage.group(1) != "Active":
        raise RuntimeError(f"project did not reach Active (stage={stage})")


def assign_device(page, name, device_name="S 150"):
    """Edit the Ordered project and drag a physical device onto its gantt row."""
    eb = page.locator('button:has(mat-icon:has-text("edit"))').first
    eb.wait_for(state="visible", timeout=15000)
    eb.scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    eb.click()
    page.wait_for_timeout(3500)
    dt = page.locator('a[mat-tab-link]:has-text("Devices")').first
    dt.wait_for(state="visible", timeout=15000)
    dt.click()
    page.wait_for_timeout(2500)

    dd = page.locator('mat-form-field.pr-20 mat-select').first
    if dd.count():
        dd.click()
        page.wait_for_timeout(1000)
        opt = page.locator(f'mat-option span.mat-option-text:has-text("{device_name}")').first
        if opt.count():
            opt.click()
            page.wait_for_timeout(1800)
        else:
            page.keyboard.press("Escape")
    first_device = page.locator('ul.devices-list li.device_drag').first
    first_device.wait_for(state="visible", timeout=15000)
    nodes = page.locator('mat-tree.gantt-chart-row mat-tree-node')
    slot = None
    for i in range(nodes.count()):
        node = nodes.nth(i)
        if node.get_attribute("aria-level") == "2":
            ns = node.locator("span.event-name")
            if ns.count() and ns.is_visible() and device_name in ns.inner_text():
                if i + 1 < nodes.count() and nodes.nth(i + 1).get_attribute("aria-level") == "3":
                    slot = nodes.nth(i + 1).locator(".event-period").first
                    break
    if slot is None:
        slot = page.locator(f'span.event-name:has-text("{name}")').first
    first_device.drag_to(slot)
    page.wait_for_timeout(2500)
    for lbl in ("Ok", "ok"):
        b = page.locator(f'button:has-text("{lbl}")').first
        if b.count() and b.is_visible():
            b.click()
            page.wait_for_timeout(1500)
            break
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(1000)
    sb = page.locator('button[mat-flat-button]:has-text("save")').first
    sb.wait_for(state="visible", timeout=15000)
    sb.click()
    page.wait_for_timeout(2500)
    for lbl in ("ok", "Ok"):
        b = page.locator(f'button[mat-flat-button]:has-text("{lbl}")').first
        if b.count() and b.is_visible():
            b.click()
            page.wait_for_timeout(1500)
            break
    log("  device assigned")


def phase_book(page):
    st = load_state()
    url = st["project_url"]
    booked = st.get("booked", {})
    for cid, purpose, date, frm, till, work, expect, segs in CASES:
        if cid in booked:
            log(f"{cid} already booked, skipping")
            continue
        log(f"booking {cid} ({purpose}) {date} {frm}-{till} workTime={work}")
        info = add_entry(page, url, cid, date, frm, till, work, expect)
        info.update({"purpose": purpose, "booked_date": date, "from": frm, "till": till,
                     "manual_workTime": work, "expected_segments": segs})
        booked[cid] = info
        save_state(booked=booked)
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(6000)
    shot(page, "04-timesheet-all-records-booked")


def sign_one_record(page, url, row_index):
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


def phase_sign(page):
    st = load_state()
    url = st["project_url"]
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(6000)
    n = page.locator("table tbody tr").count()
    log(f"time sheet has {n} row(s) before signing")
    shot(page, "05-timesheet-before-signing")
    for i in range(n):
        log(f"signing row {i} …")
        try:
            sign_one_record(page, url, i)
        except Exception as exc:  # noqa: BLE001
            log(f"  row {i} signing error: {exc}")
            H.close_dialog(page)
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    shot(page, "06-timesheet-after-signing")


def approval_rows(page):
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      return [...document.querySelectorAll('table tbody tr')].filter(vis).map((r,i)=>({
        i, text:(r.innerText||'').replace(/\s+/g,' ').trim(),
        buttons:[...r.querySelectorAll('button')].map(b=>(b.innerText||'').replace(/\s+/g,' ').trim()),
      }));
    }""")


def phase_confirm(page):
    """Approve ONLY this project's rows. Every row on the global page has its own Confirm."""
    st = load_state()
    name = st["project_name"]
    confirmed = []
    for _ in range(14):
        page.goto(f"{BASE}/projects/timeSheetsApproval", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(7000)
        # The list is paginated at 10 rows, so an older record sits on page 2+ and the loop
        # would stop early believing nothing of mine is left. Filter to THIS project first.
        try:
            box = page.locator("input.mat-input-element").first
            if box.count():
                box.click()
                box.fill(name)
                page.wait_for_timeout(800)
                box.press("Enter")
                page.wait_for_timeout(5000)
        except Exception as exc:  # noqa: BLE001
            log(f"  search box: {exc}")
        rows = approval_rows(page)
        mine = [r for r in rows if name in r["text"]]
        log(f"{len(rows)} approval row(s) total, {len(mine)} mine")
        if not mine:
            break
        target = mine[0]
        row = page.locator("table tbody tr").nth(target["i"])
        row_text = row.inner_text().replace("\n", " ")
        if name not in row_text:
            log(f"  row [{target['i']}] is no longer mine ({row_text[:110]}) - refusing to click")
            break
        btn = row.locator('button:has-text("Confirm"), button:has-text("Bestätigen")').first
        if not btn.count():
            log("  no Confirm button on that row - stopping")
            break
        log(f"  confirming [{target['i']}]: {row_text[:130]}")
        btn.click()
        page.wait_for_timeout(4000)
        for lbl in ("Ok", "ok", "Yes", "Ja"):
            b = page.locator(f'button:has-text("{lbl}")').first
            if b.count() and b.is_visible():
                b.click()
                page.wait_for_timeout(2500)
                break
        confirmed.append(row_text[:130])
    log(f"confirmed {len(confirmed)} row(s) for {name}")
    shot(page, "07-approval-page-after-confirm")
    save_state(confirmed=confirmed)


def open_invoicing(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    return H.open_project_tab(page, "Invoicing", "Fakturierung")


def open_billing_service(page):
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


def table_dump(page):
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      const tables=[...document.querySelectorAll('table')].filter(vis);
      return tables.map(t=>({
        head:[...t.querySelectorAll('thead tr')].map(r=>[...r.children].map(c=>(c.innerText||'').replace(/\s+/g,' ').trim())),
        body:[...t.querySelectorAll('tbody tr')].map(r=>[...r.children].map(c=>(c.innerText||'').replace(/\s+/g,' ').trim())),
        foot:[...t.querySelectorAll('tfoot tr')].map(r=>[...r.children].map(c=>(c.innerText||'').replace(/\s+/g,' ').trim())),
      }));
    }""")


def accumulate(page):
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


def phase_read(page):
    st = load_state()
    url = st["project_url"]
    log(f"opened tab: {open_invoicing(page, url)}")
    sub = open_billing_service(page)
    log(f"opened billing sub-tab: {sub}")
    accumulate(page)
    open_billing_service(page)
    page.wait_for_timeout(2500)
    shot(page, "08-invoicing-service-lines")
    dump = table_dump(page)
    log("SERVICE TABLES:\n" + json.dumps(dump, indent=2, ensure_ascii=False))
    totals = page.evaluate(r"""()=>[...document.querySelectorAll('.main-block-content-invoice strong, strong')]
        .map(s=>(s.innerText||'').replace(/\s+/g,' ').trim()).filter(t=>t)""")
    log(f"TOTALS: {totals}")
    save_state(service_tables=dump, service_totals=totals)


def phase_api(page):
    """Raw invoice records: each has its own date, quantity, price and the printed text."""
    st = load_state()
    url = st["project_url"]
    pid = url.rstrip("/").split("/")[-1]
    captured = []

    def on_response(r):
        try:
            if "/api/" in r.url and "json" in (r.headers.get("content-type") or ""):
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

    recs = []
    for u, body in captured:
        txt = json.dumps(body, ensure_ascii=False)
        if '"quantity"' in txt and '"text"' in txt:
            def walk(o):
                if isinstance(o, dict):
                    if "quantity" in o and "price" in o and "text" in o:
                        recs.append({k: o.get(k) for k in
                                     ("text", "date", "quantity", "price", "discount",
                                      "total", "invoiceType", "employee")})
                    for v in o.values():
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)
            walk(body)
    log(f"{len(recs)} invoice record(s) behind the Service view:")
    for r in recs:
        log(f"   REC date={r.get('date')!r} qty={r.get('quantity')!r} price={r.get('price')!r} "
            f"discount={r.get('discount')!r} text={r.get('text')!r}")

    raw = page.evaluate("""async (pid) => {
      const r = await fetch('/api/timeSheets?project=' + pid, {credentials:'include'});
      return {status: r.status, body: await r.text()};
    }""", pid)
    log(f"/api/timeSheets status={raw['status']}")
    docs = None
    try:
        docs = json.loads(raw["body"])
    except Exception:
        log(f"  body(400): {raw['body'][:400]}")
    items = []
    if docs is not None:
        items = docs if isinstance(docs, list) else (docs.get("timeSheets") or docs.get("data") or [])
        log(f"  {len(items)} timesheet doc(s)")
        for d in items:
            log(f"  TS date={d.get('date')!r} fromTime={d.get('fromTime')!r} "
                f"toTime={d.get('toTime')!r} workTime={d.get('workTime')!r} "
                f"price={d.get('price')!r} discount={d.get('discount')!r} "
                f"approval={d.get('approval')!r} bandPrices={d.get('bandPrices')!r}")
            for rec in (d.get("records") or []):
                log(f"      -> rec date={rec.get('date')!r} qty={rec.get('quantity')!r} "
                    f"price={rec.get('price')!r} text={rec.get('text')!r}")
    save_state(invoice_records=recs, timesheet_docs=items)


def phase_invoice(page):
    st = load_state()
    url = st["project_url"]
    open_invoicing(page, url)
    for lbl in ("Billing", "Verrechnung"):
        el = page.locator(f'span.mat-list-item-content:has-text("{lbl}")').first
        if el.count():
            el.click()
            page.wait_for_timeout(4000)
            break
    shot(page, "09-billing-before-invoice")
    log("BILLING BEFORE:\n" + json.dumps(table_dump(page), indent=2, ensure_ascii=False))

    from tests.invoicing._prep_flow_helpers import commit_preparation_if_present
    log(f"preparation committed: {commit_preparation_if_present(page)}")
    page.wait_for_timeout(2500)
    shot(page, "10-billing-after-preparation")

    btn = page.locator('button[mat-raised-button][color="primary"]:has-text("invoice"), '
                       'button[mat-raised-button][color="primary"]:has-text("Rechnung")').first
    if not btn.count():
        btn = page.locator('button:has-text("invoice"), button:has-text("Rechnung")').first
    log(f"invoice button count={btn.count()} enabled={btn.is_enabled() if btn.count() else None}")
    if btn.count() and btn.is_enabled():
        btn.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        btn.click()
        page.wait_for_timeout(3500)
        for lbl in ("ok", "Ok", "Yes", "Ja"):
            b = page.locator(f'button:has-text("{lbl}")').first
            if b.count() and b.is_visible():
                b.click()
                page.wait_for_timeout(4000)
                break
        from utils.overlay_helper import confirm_abacus_prompt
        try:
            confirm_abacus_prompt(page)
        except Exception as exc:  # noqa: BLE001
            log(f"abacus prompt helper: {exc}")
        page.wait_for_timeout(5000)
    shot(page, "11-billing-after-invoice")
    log("BILLING AFTER:\n" + json.dumps(table_dump(page), indent=2, ensure_ascii=False))
    save_state(billing_after=table_dump(page))


def phase_invoice2(page):
    """Retry the Invoice click with the network captured, then look for a created invoice."""
    st = load_state()
    url = st["project_url"]
    open_invoicing(page, url)
    for lbl in ("Billing", "Verrechnung"):
        el = page.locator(f'span.mat-list-item-content:has-text("{lbl}")').first
        if el.count():
            el.click()
            page.wait_for_timeout(4000)
            break

    seen = []

    def on_resp(r):
        try:
            if "/api/" in r.url and r.request.method in ("POST", "PUT"):
                seen.append({"url": r.url, "status": r.status, "body": r.text()[:900]})
        except Exception:
            pass

    page.on("response", on_resp)
    btn = page.locator('button:has-text("Invoice"), button:has-text("Rechnung")').first
    log(f"invoice button enabled={btn.is_enabled() if btn.count() else None}")
    if btn.count() and btn.is_enabled():
        btn.click()
        page.wait_for_timeout(3500)
        for lbl in ("ok", "Ok", "Yes", "Ja"):
            b = page.locator(f'button:has-text("{lbl}")').first
            if b.count() and b.is_visible():
                b.click()
                page.wait_for_timeout(4000)
                break
        from utils.overlay_helper import confirm_abacus_prompt
        try:
            confirm_abacus_prompt(page)
        except Exception:
            pass
        page.wait_for_timeout(6000)
    page.remove_listener("response", on_resp)
    for s in seen:
        log(f"  {s['status']} {s['url'].split('?')[0]} :: {s['body'][:500]}")
    err = page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      return [...document.querySelectorAll('.mat-snack-bar-container, simple-snack-bar, '
        +'app-error-dialog, mat-dialog-container')].filter(vis)
        .map(e=>(e.innerText||'').replace(/\s+/g,' ').trim()).filter(t=>t);
    }""")
    log(f"on-screen message: {err}")
    shot(page, "12-invoice-retry-abacus-rejection")
    log("BILLING NOW:\n" + json.dumps(table_dump(page), indent=2, ensure_ascii=False))

    # Reports -> Service: the itemised invoice document list, if one was created
    for lbl in ("Reports", "Berichte"):
        el = page.locator(f'span.mat-list-item-content:has-text("{lbl}"), b:has-text("{lbl}")').first
        if el.count():
            el.click()
            page.wait_for_timeout(3000)
            break
    page.wait_for_timeout(2000)
    log("AFTER Reports click:\n" + json.dumps(table_dump(page), indent=2, ensure_ascii=False)[:2500])
    shot(page, "13-invoicing-reports-view")
    save_state(invoice_attempt=seen, invoice_error=err)


def phase_addr(page):
    """Abacus rejects the posting with 'Entry of field Cust. addr. is mandatory'.
    List the Billing Address choices and try the next one, to see if any of them posts."""
    st = load_state()
    url = st["project_url"]
    open_invoicing(page, url)
    for lbl in ("Billing", "Verrechnung"):
        el = page.locator(f'span.mat-list-item-content:has-text("{lbl}")').first
        if el.count():
            el.click()
            page.wait_for_timeout(4000)
            break
    sel = page.locator('mat-select').last
    log(f"billing-address select count={page.locator('mat-select').count()}")
    sel.click()
    page.wait_for_timeout(1800)
    opts = [o.strip() for o in
            page.locator("div.cdk-overlay-pane mat-option").all_text_contents() if o.strip()]
    log(f"Billing Address options: {opts}")
    page.keyboard.press("Escape")
    page.wait_for_timeout(800)
    save_state(billing_address_options=opts)


def phase_report(page):
    """Open Invoicing > Reports > Service - the itemised service report for this project."""
    st = load_state()
    url = st["project_url"]
    open_invoicing(page, url)
    page.wait_for_timeout(2000)
    items = page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      return [...document.querySelectorAll('mat-action-list *, mat-nav-list *, '
        +'span.mat-list-item-content')].filter(vis)
        .map((e,i)=>({i, t:(e.innerText||'').replace(/\s+/g,' ').trim()}))
        .filter(o=>o.t && o.t.length<40);
    }""")
    log(f"invoicing nav: {json.dumps(items, ensure_ascii=False)[:1200]}")
    # the SECOND "Service" entry in the left rail is the one under the Reports heading
    svc = page.locator('span.mat-list-item-content:has-text("Service")')
    log(f"Service entries: {svc.count()}")
    if svc.count() >= 2:
        svc.nth(1).click()
        page.wait_for_timeout(5000)
    shot(page, "14-invoicing-reports-service")
    log("REPORT TABLES:\n" + json.dumps(table_dump(page), indent=2, ensure_ascii=False)[:6000])


PHASES = {"tiers": phase_tiers, "holidays": phase_holidays, "build": phase_build,
          "invoice2": phase_invoice2, "addr": phase_addr, "report": phase_report,
          "resume": phase_resume, "book": phase_book, "sign": phase_sign,
          "confirm": phase_confirm, "read": phase_read, "api": phase_api,
          "invoice": phase_invoice}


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
            log("DONE")
        except Exception as exc:  # noqa: BLE001
            log(f"!!! phase failed: {type(exc).__name__}: {exc}")
            shot(page, f"ERROR-{args.phase.replace(',', '_')}")
            raise
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
