"""SILO-2177 comment 47927 item 3: does the Abacus posting fold same-day, same-rate work lines?

Phases:
  recon          : bundle hash + customers and their Abacus link.
  recon_projects : projects that already carry an abacusId (i.e. Abacus project creation works).
  build          : fresh Warm-Air project driven to Active. The shared helper's "confirm" click
                   is row-scoped here (the raw helper confirms whatever row is top of the global
                   approval list, which would hijack another run's project).
  book           : the exact repro from the comment
                       A  Mon 03.08.2026  09:00-11:00  2 h @ 110
                       B  Mon 03.08.2026  13:00-17:00  4 h @ 110   same date + rate, DIFFERENT hours
                       C  Tue 04.08.2026  09:00-11:00  2 h @ 110   control
                   All three sit inside Mo-Fr 07:00-18:00, so no band splitting is involved.
  approve        : confirm those records on the global approval screen, scoped by project name.
  read           : the Service sub-tab lines before invoicing.
  invoice        : Preparation -> Invoice, capturing the POST /api/billing request AND response,
                   then expand the billing note and read every posted line + the AbacusIds list.

Everything is read from the live app; no API call is replayed with a stale token.
"""
import argparse
import json
import os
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
PREFIX = "QA2177FOLD"
ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2177_recheck")
STATE = ART / "fold_state.json"

# key, date, from, till   (today is Mon 10.08.2026; these are the most recent past Mon/Tue)
CASES = [
    ("A_mon_2h", "03.08.2026", "09:00", "11:00"),
    ("B_mon_4h", "03.08.2026", "13:00", "17:00"),
    ("C_tue_control_2h", "04.08.2026", "09:00", "11:00"),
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
    p = ART / f"fold_{name}.jpeg"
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
    for _ in range(3):
        try:
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            break
        except Exception as e:  # noqa: BLE001
            last = e
            print("login retry:", e)
            page.wait_for_timeout(5000)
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
    """Page proxy that makes the shared build helper's blind `confirm` click row-scoped.

    `_prep_flow_helpers.click_confirm_timesheet` clicks the FIRST
    `button[mat-flat-button][color="primary"]:has-text("confirm")` on the GLOBAL approval
    screen, where every row has one. With other runs writing to the same tenant that
    approves a foreign project. Once the helper reports the created name, the click is
    redirected to the row carrying it.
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
        if name and "mat-flat-button" in selector and self._CONFIRM.search(selector):
            rows = page.locator(f'tr.mat-row:has-text("{name}")')
            if rows.count():
                print(f"[guard] scoping confirm click to row for {name}")
                return rows.first.locator('button:has-text("confirm"), button:has-text("Bestätigen")')
            print("[guard] no row for this project on the approval screen; refusing blind confirm")
            return page.locator("tr.__no_such_row__")
        return page.locator(selector, **kw)


# ───────────────────────────────── recon ─────────────────────────────────
def phase_recon(page):
    sign_in(page)
    page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(6000)
    bundles = page.evaluate(
        "()=>[...document.querySelectorAll('script[src]')].map(s=>s.src.split('/').pop())")
    print("BUNDLES:", bundles)
    out = {"bundles": bundles}
    r = api(page, f"{BASE}/api/customers?limit=500&pageIndex=0&pageSize=500")
    data = r["data"]
    rows = data.get("docs") if isinstance(data, dict) else data
    cust = [{"name": c.get("name"), "_id": c.get("_id"), "abacusId": c.get("abacusId")}
            for c in (rows or []) if isinstance(c, dict)]
    print("customers:", json.dumps(cust, ensure_ascii=False))
    out["customers"] = cust
    save_state(recon=out)


def phase_recon_projects(page):
    sign_in(page)
    page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(5000)
    r = api(page, f"{BASE}/api/projects?limit=200&pageIndex=0&pageSize=200")
    d = r["data"]
    docs = (d.get("docs") if isinstance(d, dict) else None) or (d if isinstance(d, list) else [])
    found = [{"state": p.get("state"), "name": p.get("subName") or p.get("name"),
              "_id": p.get("_id"), "abacusId": p.get("abacusId"),
              "dontUseAbacus": p.get("dontUseAbacus")}
             for p in docs if isinstance(p, dict)]
    with_ab = [p for p in found if p.get("abacusId")]
    print("PROJECTS with abacusId:", len(with_ab), "of", len(found))
    print(json.dumps(with_ab, indent=1, ensure_ascii=False))
    save_state(projects_with_abacus=with_ab, projects_scanned=len(found))


# ───────────────────────────────── build ─────────────────────────────────
def phase_build(page):
    sign_in(page)
    items = H.capture_price_lists(page)
    pos = H.find_position(items, POSITION_EN)
    tiers = [(t[0], t[1]) for t in H.tiers_of(pos)] if pos else []
    print("TIERS:", tiers, "graduation:", pos.get("graduation") if pos else None,
          "unit:", pos.get("unit") if pos else None)
    save_state(tiers=tiers, graduation=pos.get("graduation") if pos else None)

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
        # The tail of the helper only signs + confirms its own seed timesheet. The project is
        # already Active by then, which is all this probe needs; my three records get signed
        # and approved by the approve phase.
        name = holder.get("name")
        print(f"build helper raised after the project was created ({type(exc).__name__}: "
              f"{str(exc)[:200]}); continuing with {name}")
        if not name:
            raise
    url = page.url.split("?")[0]
    print("PROJECT:", name, url)
    save_state(project=name, url=url)

    pid = url.rstrip("/").split("/")[-1]
    r = api(page, f"{BASE}/api/project?id={pid}")
    p = r["data"] if isinstance(r["data"], dict) else {}
    print("abacusId:", p.get("abacusId"), "dontUseAbacus:", p.get("dontUseAbacus"),
          "state:", p.get("state"), "customer.abacusId:",
          (p.get("customer") or {}).get("abacusId") if isinstance(p.get("customer"), dict) else None)
    save_state(project_id=pid, abacusId=p.get("abacusId"), dontUseAbacus=p.get("dontUseAbacus"))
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
              total:(dlg.innerText.match(/Total.*/)||[''])[0].trim(),
              text:dlg.innerText.replace(/\n+/g,' | ').slice(0,1200)};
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
    shot(page, "03-timesheet-three-bookings")


# ───────────────────────────────── approve ─────────────────────────────────
def sign_one_record(page, url, row_index):
    """Run the signature wizard for one Time Sheet row. Records start approval='open' and only
    reach the global approval screen once signed."""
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
    rows_txt = [page.locator("table tbody tr").nth(i).inner_text().replace("\n", " ")
                for i in range(page.locator("table tbody tr").count())]
    n_rows = len(rows_txt)
    print("time sheet rows before signing:", n_rows)
    for i, t in enumerate(rows_txt):
        print(f"  [{i}] {t[:120]}")
    shot(page, "04-timesheet-before-signing")
    only = {c[1] for c in CASES} if os.getenv("FOLD_ONLY_REPRO") else None
    for i in range(n_rows):
        if only and not any(d in rows_txt[i] for d in only):
            print(f"skipping row {i} (not one of the repro dates {sorted(only)})")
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
        mine = [r for r in rows if name in r["text"]]
        if only:
            mine = [r for r in mine if any(d in r["text"] for d in only)]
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
        print("  confirming:", target["text"][:150])
        btn.click()
        page.wait_for_timeout(4000)
        for lbl in ("Ok", "ok", "Yes", "Ja"):
            b = page.locator(f'button:has-text("{lbl}")').first
            if b.count() and b.is_visible():
                b.click()
                page.wait_for_timeout(2500)
                break
        confirmed.append(target["text"][:150])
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
                    captured["response"] = resp.text()[:5000]
                except Exception as e:  # noqa: BLE001
                    captured["response"] = {"error": str(e)}

    page.on("request", on_request)
    page.on("response", on_response)

    open_invoicing(page, st["url"], ("billing", "verrechnung"))
    print("BILLING BEFORE:", json.dumps(dump_table(page), ensure_ascii=False))
    shot(page, "08-billing-before-invoice")
    print("prepared:", commit_preparation_if_present(page))
    page.wait_for_timeout(3000)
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
        page.wait_for_timeout(15000)

    print("POST /api/billing status:", captured["status"])
    req = captured["request"] or {}
    if req:
        slim = {k: v for k, v in req.items() if k not in ("project", "proposal")}
        print("REQ work:", json.dumps(slim.get("work"), indent=1, ensure_ascii=False)[:6000])
        print("REQ prices:", {k: req.get(k) for k in
                              ("priceWork", "priceEnergy", "priceEquipment",
                               "priceAdditionalServices", "untilDate")})
    print("RESP:", json.dumps(captured["response"], ensure_ascii=False, default=str)[:6000])
    save_state(post_status=captured["status"], post_request=captured["request"],
               post_response=captured["response"])

    page.wait_for_timeout(3000)
    hdr = page.locator("mat-expansion-panel-header")
    for i in range(hdr.count()):
        try:
            hdr.nth(i).click()
            page.wait_for_timeout(1500)
        except Exception:
            pass
    page.wait_for_timeout(2500)
    print("BILLING AFTER:", json.dumps(dump_table(page), indent=1, ensure_ascii=False))
    save_state(billing_after=dump_table(page))
    shot(page, "09-billing-after-invoice-expanded", full=True)
    body = page.locator("body").inner_text()
    print("BODY:", " | ".join(x for x in body.split("\n") if x.strip())[-3000:])


def phase_after(page):
    """Re-read the billing record straight from the API (abacusIds + stored records)."""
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
            print("records:", json.dumps(b.get("records"), indent=1, ensure_ascii=False)[:6000])
            print("work:", json.dumps(b.get("work"), indent=1, ensure_ascii=False)[:6000])
        save_state(billings=d)


PHASES = {"recon": phase_recon, "recon_projects": phase_recon_projects, "build": phase_build,
          "book": phase_book, "approve": phase_approve, "read": phase_read,
          "invoice": phase_invoice, "after": phase_after}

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
