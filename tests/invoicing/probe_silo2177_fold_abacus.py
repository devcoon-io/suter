"""SILO-2177 comment 47927 item 3 — the Abacus FOLD, run against an Abacus-linked customer.

Two earlier attempts died at POST /api/billing with Abacus 5055 "Entry of field Cust. addr. is
mandatory" because the project's customer ("QA Test Kunde AG") was API-created and carries no
Abacus address. This run builds the project against the real, Abacus-linked customer
"Abacus Test Company" (6005 Luzern, Abacus Id 15238) so the posting actually reaches Abacus.

Repro from the comment, position "Assembly / disassembly WL" (DE "Montage / Demontage WL"),
tiers 110/135/140/150, graduation daytime, unit hour:
    A  Mon  09:00-11:00  2 h  @110
    B  Mon  13:00-17:00  4 h  @110   same day, same rate, DIFFERENT hours
    C  Tue  09:00-11:00  2 h  @110   control
All inside 07:00-18:00, so no band splitting. No price is ever typed.

Phases: recon | build | book | approve | read | invoice | after
"""
import argparse
import json
import re
import sys

sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H
from utils.overlay_helper import install_overlay_neutralizer

BASE = "https://st.sutertechnologies.com"
TENANT = "SET"
POSITION_EN = "Assembly / disassembly WL"
POSITION_DE = "Montage / Demontage WL"
# The record is stored WITH literal apostrophes: 'Abacus Test Company' (abacusId 15238).
# Type only the distinctive middle so the autocomplete matches regardless of the quoting.
CUSTOMER = "Abacus Test Company"
CUSTOMER_QUERY = "Abacus Test"
CUSTOMER_ID = "695cf453ccef4e13c0c3f0d4"
PREFIX = "QA2177AB"
ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2177_fold")
STATE = ART / "state.json"

# key, date, from, till  (today Mon 10.08.2026 -> most recent past Mon/Tue)
CASES = [
    ("A_mon_2h", "03.08.2026", "09:00", "11:00"),
    ("B_mon_4h", "03.08.2026", "13:00", "17:00"),
    ("C_tue_2h", "04.08.2026", "09:00", "11:00"),
]

FETCH_JS = r"""
async (url) => {
  const t = localStorage.getItem('token-staging') || localStorage.getItem('token');
  const r = await fetch(url, {
    headers: {Authorization: 'Bearer ' + t, 'Content-Type': 'application/json', Accept: 'application/json'},
    credentials: 'include'
  });
  let j = null;
  try { j = await r.json(); } catch (e) { j = {parseError: String(e)}; }
  return {status: r.status, data: j};
}
"""


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(**kw):
    s = load_state()
    s.update(kw)
    ART.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, indent=2, ensure_ascii=False, default=str))


def shot(page, name, full=False):
    ART.mkdir(parents=True, exist_ok=True)
    p = ART / f"{name}.jpeg"
    page.screenshot(path=str(p), full_page=full, type="jpeg", quality=70)
    print("SHOT", p)
    return str(p)


def browser_ctx(p, headless=True):
    browser = p.chromium.launch(headless=headless, args=["--window-size=1920,1080"])
    context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                  timezone_id="Europe/Zurich")
    install_overlay_neutralizer(context)
    return browser, context


def sign_in(page):
    last = None
    for _ in range(4):
        try:
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            break
        except Exception as e:  # noqa: BLE001
            last = e
            print("login retry:", e)
            page.wait_for_timeout(6000)
    else:
        raise last
    if not H.select_tenant(page, TENANT):
        raise RuntimeError("could not select tenant SET")


def api(page, url):
    return page.evaluate(FETCH_JS, url)


def dump_table(page):
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      const tables=[...document.querySelectorAll('table.mat-table, table[mat-table]')].filter(vis);
      return tables.map(t=>({
        head:[...t.querySelectorAll('thead th, tr.mat-header-row th')].map(c=>c.innerText.trim()),
        rows:[...t.querySelectorAll('tbody tr.mat-row, tr.mat-row')].map(
              r=>[...r.querySelectorAll('td')].map(c=>c.innerText.trim())),
        foot:[...t.querySelectorAll('tr.mat-footer-row td')].map(c=>c.innerText.trim()),
      }));
    }""")


def short_timestamps():
    """project-name input is maxlength=35; shorten the shared helper's 19-char stamp."""
    import tests.invoicing._prep_flow_helpers as PF
    from datetime import datetime as _dt

    class _FakeDT(_dt):
        @classmethod
        def now(cls, tz=None):
            real = _dt.now(tz)

            class _W:
                def __format__(self, spec):
                    return real.strftime("%d%m_%H%M%S")

                def strftime(self, f):
                    return real.strftime(f)

            return _W()

    PF.datetime = _FakeDT


class GuardedPage:
    """Page proxy that fixes two blind clicks in the shared build helper.

    1. `select_customer` clicks the FIRST mat-option of the customer autocomplete. This run
       needs the Abacus-linked "Abacus Test Company", so the customer input gets typed into
       and the matching option is picked instead.
    2. `click_confirm_timesheet` clicks the first Confirm button on the GLOBAL approval
       screen, which could approve a foreign project. Scope it to our row.
    """

    _CONFIRM = re.compile(r'has-text\("confirm"\)', re.I)

    def __init__(self, page, holder):
        object.__setattr__(self, "_page", page)
        object.__setattr__(self, "_holder", holder)

    def __getattr__(self, item):
        return getattr(object.__getattribute__(self, "_page"), item)

    def locator(self, selector, **kw):
        page = object.__getattribute__(self, "_page")
        holder = object.__getattribute__(self, "_holder")
        name = holder.get("name")

        # (1) customer autocomplete -> type the wanted name, then let the caller click
        #     mat-option (the filtered list's first entry is then ours; verified below).
        if 'aria-label="Project customer"' in selector:
            return _CustomerInput(page, holder)

        if 'aria-label="Project customer"' not in selector and \
                selector.strip() == "mat-option" and holder.get("await_customer"):
            holder["await_customer"] = False
            opt = page.locator(f'mat-option:has-text("{CUSTOMER}")')
            if opt.count():
                holder["customer_picked"] = (opt.first.inner_text() or "").strip()
                return opt
            raise RuntimeError(
                f'customer "{CUSTOMER}" not offered; options='
                f'{page.locator("mat-option").all_text_contents()}')

        if name and "mat-flat-button" in selector and self._CONFIRM.search(selector):
            rows = page.locator(f'tr.mat-row:has-text("{name}")')
            if rows.count():
                print(f"[guard] scoping confirm click to row for {name}")
                return rows.first.locator('button:has-text("confirm"), button:has-text("Bestätigen")')
            print("[guard] no row for this project on the approval screen; refusing blind confirm")
            return page.locator("tr.__no_such_row__")
        return page.locator(selector, **kw)


class _CustomerInput:
    """Proxy for the customer autocomplete input: clicking it also types the wanted name."""

    def __init__(self, page, holder):
        self._page = page
        self._holder = holder
        self._loc = page.locator('input[aria-label="Project customer"]:visible').first

    @property
    def first(self):
        return self

    def __getattr__(self, item):
        return getattr(self._loc, item)

    def click(self, **kw):
        self._loc.click(**kw)
        self._page.wait_for_timeout(800)
        self._loc.fill("")
        self._page.wait_for_timeout(400)
        self._loc.type(CUSTOMER_QUERY, delay=60)
        self._page.wait_for_timeout(2500)
        self._holder["await_customer"] = True


# ───────────────────────────────── recon ─────────────────────────────────
def phase_recon(page):
    sign_in(page)
    page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    bundles = page.evaluate(
        "()=>[...document.querySelectorAll('script[src]')].map(s=>s.src.split('/').pop())")
    print("BUNDLES:", bundles)

    # The customers screen is a CARD list, not a table. Read its text, not table rows.
    page.goto(f"{BASE}/customers", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(7000)
    body = page.locator("body").inner_text()
    print("CUSTOMER PAGE has 'Abacus Test Company':", CUSTOMER in body)
    print("PAGE TEXT (first 2500):", " | ".join(x.strip() for x in body.split("\n") if x.strip())[:2500])
    shot(page, "00-customers-page")

    found = {}
    for url in (f"{BASE}/api/customers?limit=500&pageIndex=0&pageSize=500",
                f"{BASE}/api/customers?search=Abacus",
                f"{BASE}/api/customers?filter=Abacus&limit=50",
                f"{BASE}/api/customers"):
        r = api(page, url)
        d = r["data"]
        rows = d.get("docs") if isinstance(d, dict) else d
        n = len(rows) if isinstance(rows, list) else None
        print(f"{url} -> {r['status']} n={n}")
        if isinstance(rows, list):
            for c in rows:
                if isinstance(c, dict) and c.get("name"):
                    found[c.get("_id") or c["name"]] = {
                        "name": c.get("name"), "_id": c.get("_id"),
                        "abacusId": c.get("abacusId"), "city": c.get("city") or c.get("town")}
    print("CUSTOMERS SEEN:", json.dumps(list(found.values()), ensure_ascii=False, indent=1))
    save_state(bundles=bundles, customers=list(found.values()),
               customer_on_page=CUSTOMER in body)


# ───────────────────────────────── build ─────────────────────────────────
def phase_build(page):
    sign_in(page)
    items = H.capture_price_lists(page)
    pos = H.find_position(items, POSITION_EN)
    tiers = [(t[0], t[1]) for t in H.tiers_of(pos)] if pos else []
    print("TIERS:", tiers, "graduation:", pos.get("graduation") if pos else None,
          "unit:", pos.get("unit") if pos else None)
    save_state(tiers=tiers, graduation=pos.get("graduation") if pos else None,
               unit=(pos.get("unit") if pos else None))

    short_timestamps()
    from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet

    holder = {}

    def step(msg, status="pass", pg=None, details=None):
        print("[step]", status, msg)
        m = re.match(r"Created project (\S+)", msg or "")
        if m:
            holder["name"] = m.group(1)

    guarded = GuardedPage(page, holder)
    try:
        name = build_active_project_with_timesheet(guarded, step, project_prefix=PREFIX)
    except Exception as exc:  # noqa: BLE001
        name = holder.get("name")
        print(f"build helper raised after project creation ({type(exc).__name__}: "
              f"{str(exc)[:300]}); continuing with {name}")
        if not name:
            raise
    url = page.url.split("?")[0]
    print("PROJECT:", name, url, "customer picked:", holder.get("customer_picked"))
    pid = url.rstrip("/").split("/")[-1]
    r = api(page, f"{BASE}/api/project?id={pid}")
    p = r["data"] if isinstance(r["data"], dict) else {}
    cust = p.get("customer") if isinstance(p.get("customer"), dict) else {}
    print("state:", p.get("state"), "abacusId:", p.get("abacusId"),
          "customer:", cust.get("name"), "customer.abacusId:", cust.get("abacusId"))
    save_state(project=name, url=url, project_id=pid, abacusId=p.get("abacusId"),
               customer_picked=holder.get("customer_picked"),
               customer_name=cust.get("name"), customer_abacusId=cust.get("abacusId"))
    shot(page, "01-project-active")


# ───────────────────────────────── book ─────────────────────────────────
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
      const g=fc=>{const e=dlg.querySelector(`input[formcontrolname="${fc}"]`);return e?e.value:null;};
      return {price:g('price'), date:g('date'), from:g('fromTime'), till:g('toTime'),
              workTime:g('workTime'),
              text:dlg.innerText.replace(/\n+/g,' | ').slice(0,1500)};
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
        chosen = None
        for lbl in (f"{POSITION_EN} (WA)", POSITION_EN, f"{POSITION_DE} (WA)", POSITION_DE):
            chosen = H.select_pricelist(page, lbl)
            if chosen:
                break
        if not chosen:
            raise RuntimeError(f"{key}: position not offered — options {H.pricelist_options(page)}")
        page.wait_for_timeout(1500)
        info = read_dialog(page)
        info["chosen"] = chosen
        print(key, json.dumps(info, ensure_ascii=False))
        shot(page, f"02-dialog-{key}")
        save = page.locator('button[mat-flat-button][color="primary"]:has-text("save")').first
        save.wait_for(state="visible", timeout=10000)
        save.click()
        page.wait_for_timeout(4500)
        out[key] = info
        save_state(booked=out)
    page.goto(f"{st['url']}?navItem=timeSheet", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    print("TIMESHEET:", json.dumps(dump_table(page), ensure_ascii=False))
    save_state(timesheet=dump_table(page))
    shot(page, "03-timesheet-bookings")


# ───────────────────────────────── approve ─────────────────────────────────
def sign_one_record(page, url, row_index):
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(5500)
    rows = page.locator("table tbody tr")
    if row_index >= rows.count():
        return False
    pencil = rows.nth(row_index).locator('mat-icon:text-is("edit")').first
    if not pencil.count():
        print(f"  row {row_index}: no signature pencil")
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
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      return [...document.querySelectorAll('table tbody tr')].filter(vis).map((r,i)=>({
        i, text:(r.innerText||'').replace(/\s+/g,' ').trim(),
        buttons:[...r.querySelectorAll('button')].map(b=>(b.innerText||'').replace(/\s+/g,' ').trim()),
      }));
    }""")


def phase_approve(page):
    st = load_state()
    sign_in(page)
    url, name = st["url"], st["project"]

    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    n = page.locator("table tbody tr").count()
    rows_txt = [page.locator("table tbody tr").nth(i).inner_text().replace("\n", " ")
                for i in range(n)]
    print("time sheet rows before signing:", n)
    for i, t in enumerate(rows_txt):
        print(f"  [{i}] {t[:140]}")
    shot(page, "04-timesheet-before-signing")
    # The shared build helper seeds ONE extra record (today, price typed 999.99). Leave it
    # unsigned so it never reaches approval and the invoice carries only the repro bookings.
    repro_dates = {c[1] for c in CASES}
    for i in range(n):
        if not any(d in rows_txt[i] for d in repro_dates):
            print(f"skipping row {i} (not a repro date): {rows_txt[i][:90]}")
            continue
        print("signing row", i)
        try:
            sign_one_record(page, url, i)
        except Exception as exc:  # noqa: BLE001
            print("  signing error:", exc)
            H.close_dialog(page)
    page.goto(f"{url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(5000)
    shot(page, "05-timesheet-after-signing")

    confirmed = []
    for _ in range(12):
        page.goto(f"{BASE}/projects/timeSheetsApproval",
                  wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(8000)
        rows = approval_rows(page)
        mine = [r for r in rows if name in r["text"]
                and any(d in r["text"] for d in repro_dates)]
        print(f"{len(rows)} approval row(s) total, {len(mine)} mine")
        if not mine:
            break
        target = mine[0]
        btn = page.locator("table tbody tr").nth(target["i"]).locator(
            'button:has-text("Confirm"), button:has-text("Bestätigen")').first
        if not btn.count():
            print("  no Confirm on that row — stopping:", target["text"][:150])
            break
        row_text = page.locator("table tbody tr").nth(target["i"]).inner_text().replace("\n", " ")
        if name not in row_text:
            print("  row no longer mine — refusing to click:", row_text[:150])
            break
        print("  confirming:", target["text"][:170])
        btn.click()
        page.wait_for_timeout(4000)
        for lbl in ("Ok", "ok", "Yes", "Ja"):
            b = page.locator(f'button:has-text("{lbl}")').first
            if b.count() and b.is_visible():
                b.click()
                page.wait_for_timeout(2500)
                break
        confirmed.append(target["text"][:170])
    print("confirmed", len(confirmed), "row(s)")
    save_state(confirmed=confirmed)
    shot(page, "06-approval-after-confirm")


# ───────────────────────────────── read ─────────────────────────────────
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
    print("sub-nav labels:", [btns.nth(i).inner_text().strip() for i in range(btns.count())])
    return False


def expand_invoice_note(page):
    """Open the posted-invoice note under the Billing summary.

    The note is NOT a `mat-expansion-panel` on this build — waiting for
    `mat-expansion-panel-header` times out and reports zero rows. The toggle is a bare
    `mat-icon` reading `expand_more` next to the "Created Date … AbacusIds: [ … ]" line.
    """
    icon = page.locator('mat-icon:text-is("expand_more")').first
    if not icon.count():
        print("no expand_more toggle on the billing view")
        return False
    icon.scroll_into_view_if_needed()
    page.wait_for_timeout(400)
    icon.click()
    page.wait_for_timeout(3500)
    return True


def phase_read(page):
    st = load_state()
    sign_in(page)
    open_invoicing(page, st["url"], ("service", "dienstleistungen", "work", "arbeit"))
    page.wait_for_timeout(2500)
    t = dump_table(page)
    print("SERVICE:", json.dumps(t, indent=1, ensure_ascii=False))
    save_state(service=t)
    shot(page, "07-service-lines-before-invoice", full=True)


# ───────────────────────────────── invoice ─────────────────────────────────
def phase_invoice(page):
    from tests.invoicing._prep_flow_helpers import commit_preparation_if_present
    from utils.overlay_helper import confirm_abacus_prompt
    st = load_state()
    sign_in(page)

    captured = {"request": None, "response": None, "status": None}

    def on_request(req):
        if req.url.endswith("/api/billing") and req.method == "POST":
            try:
                captured["request"] = json.loads(req.post_data or "{}")
            except Exception as e:  # noqa: BLE001
                captured["request"] = {"parseError": str(e), "raw": (req.post_data or "")[:4000]}

    def on_response(resp):
        if resp.url.endswith("/api/billing") and resp.request.method == "POST":
            captured["status"] = resp.status
            try:
                captured["response"] = resp.json()
            except Exception:
                try:
                    captured["response"] = resp.text()[:6000]
                except Exception as e:  # noqa: BLE001
                    captured["response"] = {"error": str(e)}

    page.on("request", on_request)
    page.on("response", on_response)

    open_invoicing(page, st["url"], ("billing", "verrechnung"))
    print("BILLING BEFORE:", json.dumps(dump_table(page), ensure_ascii=False))
    shot(page, "08-billing-before-invoice")
    print("prepared:", commit_preparation_if_present(page))
    page.wait_for_timeout(3000)
    shot(page, "09-billing-after-preparation")
    inv = page.locator('button:has-text("Invoice"), button:has-text("Rechnung")').first
    print("invoice present:", inv.count(), "enabled:", inv.count() and inv.is_enabled())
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
        page.wait_for_timeout(20000)

    print("POST /api/billing status:", captured["status"])
    req = captured["request"] or {}
    if req:
        print("REQ work:", json.dumps(req.get("work"), indent=1, ensure_ascii=False)[:8000])
        print("REQ prices:", {k: req.get(k) for k in
                              ("priceWork", "priceEnergy", "priceEquipment",
                               "priceAdditionalServices", "untilDate")})
    print("RESP:", json.dumps(captured["response"], ensure_ascii=False, default=str)[:8000])
    save_state(post_status=captured["status"], post_request=captured["request"],
               post_response=captured["response"])

    page.wait_for_timeout(3000)
    expand_invoice_note(page)
    page.wait_for_timeout(2500)
    after = dump_table(page)
    print("BILLING AFTER:", json.dumps(after, indent=1, ensure_ascii=False))
    save_state(billing_after=after)
    shot(page, "10-billing-after-invoice-expanded", full=True)
    body = page.locator("body").inner_text()
    print("BODY:", " | ".join(x for x in body.split("\n") if x.strip())[-4000:])


def phase_after(page):
    st = load_state()
    sign_in(page)
    pid = st.get("project_id")
    page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(5000)
    r = api(page, f"{BASE}/api/billings?id={pid}")
    d = r["data"]
    print("billings:", r["status"], len(d) if isinstance(d, list) else d)
    if isinstance(d, list):
        for b in d:
            print("createdAt", b.get("createdAt"), "abacusIds", b.get("abacusIds"),
                  "priceWork", b.get("priceWork"))
            print("work:", json.dumps(b.get("work"), indent=1, ensure_ascii=False)[:8000])
        save_state(billings=d)
    # Re-open the invoicing note in the UI and expand every panel
    open_invoicing(page, st["url"], ("billing", "verrechnung"))
    expand_invoice_note(page)
    page.wait_for_timeout(2000)
    print("BILLING NOTE:", json.dumps(dump_table(page), indent=1, ensure_ascii=False))
    save_state(billing_note=dump_table(page))
    shot(page, "11-invoice-note-expanded", full=True)


def phase_customer(page):
    """Full record for the Abacus-linked customer (address fields decide the 5055 error)."""
    sign_in(page)
    page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(5000)
    for url in (f"{BASE}/api/customer?id={CUSTOMER_ID}",
                f"{BASE}/api/customers?id={CUSTOMER_ID}"):
        r = api(page, url)
        print(url, "->", r["status"])
        if r["status"] == 200:
            print(json.dumps(r["data"], indent=1, ensure_ascii=False)[:5000])
            save_state(customer_doc=r["data"])
            break


PHASES = {"recon": phase_recon, "customer": phase_customer,
          "build": phase_build, "book": phase_book,
          "approve": phase_approve, "read": phase_read, "invoice": phase_invoice,
          "after": phase_after}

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
