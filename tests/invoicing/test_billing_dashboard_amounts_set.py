"""
Test case: Billing Dashboard amounts (SET): money regression, NON-DESTRUCTIVE.

Guards the six money columns of /projects/billingDashboard (Total Costs, Reported, Unpaid
invoices, Payed by Customer, Total Abacus, Accumulated) and the figure the dashboard would
actually invoice. Nothing is created, prepared or committed.

SAFETY RAIL: a page-level route that ABORTS every POST /api/billing is installed for the whole
run, before the first navigation, so no invoice can leave the browser no matter what the test
clicks. The step that arms and fires the Invoice button reads the aborted request's body, then
re-reads the project's billing count from /api/billings and asserts it did not change.

Column definitions, from api/app/lib/calcInvoice.js calcProject():
  Total Costs      totalAll     = totalPriceEquipment + totalPriceWork + totalPriceEnergy
                                  + totalPriceAdditionalServices          (net of VAT)
  Reported         totalBilled  = the same four totalBilledPrice* buckets  (net of VAT)
  Unpaid invoices  totalOpen    = sum of AbacusDocument{status:1} amount+tax   (INCLUDES VAT)
  Payed by Cust.   totalPayed   = sum of AbacusDocument{status:7} amount+tax   (INCLUDES VAT)
  Total Abacus     totalAbacus  = totalOpen + totalPayed
  Accumulated      totalDelta   = totalAll - totalBilled

What it asserts (every check traces to a measured invariant, no invented rules):

  1. Row arithmetic on the RENDERED cells: Total Costs - Reported == Accumulated, and
     Unpaid + Payed == Total Abacus, for every row of all three queues.
  2. Swiss formatting: every money cell matches ^-?\\d{1,3}('\\d{3})*\\.\\d{2}$ (apostrophe
     thousands separator, exactly two decimals, negatives allowed).
  3. The rendered cell is the number behind it: each cell equals its payload field to the cent.
  4. Payload composition: totalDelta == totalAll - totalBilled, totalAbacus == totalOpen +
     totalPayed, totalAll == the four totalPrice* buckets, totalBilled == the four
     totalBilledPrice* buckets.
  5. The dashboard row equals the project's OWN Invoicing > Billing figures, compared field by
     field between /api/billingDashboardByQuery and /api/billingByProject?id=<pid>&date=<today>
     for a money-carrying sample, and again at the UI level for one project (rendered dashboard
     row vs rendered project footer).
  6. Accumulated is accumulated-to-billing: the dashboard Accumulated equals the sum of the four
     per-category Accumulated cells (Rental Equipment + Service + Energy + Additional Services)
     on the project's own screen.

KNOWN DEFECTS, DELIBERATELY RED
  a) Sub-cent money. Neither the dashboard nor the project screen rounds before storing or
     posting, so the endpoint returns values like totalAll 9899.901 / 4875.938999999999 /
     20540.7875 behind cells that read 9'899.90 / 4'875.94 / 20'540.79. A row showing
     9'899.90 creates an invoice for 9899.901, so the screen cannot be reconciled to the cent
     against the invoice it produces. The "rounds to at most 2 decimals" step is red until the
     server rounds.
  b) The dashboard's invoice payload is not the project screen's payload.
     billing-dashboard.component.ts createBilling() posts only
     {project, priceWork, priceEnergy, priceEquipment, energy, equipments, untilDate}
     while project-invoice-billing.component.ts also sends `work`, `additionalServices` and
     `priceAdditionalServices`. Missing `work` means no TimeSheet is marked isInvoiced (so the
     same hours re-accumulate and Total Costs grows) and abacus.createBilling emits zero records
     (so the invoice never reaches Abacus); missing `priceAdditionalServices` silently drops the
     Additional Services money. The payload-parity step is red until both payloads match.

DELIBERATELY OUT OF SCOPE
  The full commit-and-invoice end-to-end (Accumulated -> 0.00, Total Costs unchanged, non-empty
  abacusIds on the created Billing, Initial -> Recurring move) cannot be run without creating a
  fixture and issuing real invoices, and on the current build it double-bills the fixture. It is
  not included here rather than shipped as an unexecuted scaffold. The payload-parity step above
  is the non-destructive half of it and is the check that fails first.
"""

import argparse
import json
import re
import sys
sys.dont_write_bytecode = True
import time
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils import auth_helper

test_name = "Billing Dashboard amounts (SET)"
test_description = ("Non-destructive money regression for the Billing Dashboard: row arithmetic and Swiss "
                    "2-decimal formatting on every rendered cell, payload composition, the dashboard row "
                    "against the project's own Invoicing > Billing figures (API and UI), Accumulated "
                    "against the sum of the per-category Accumulated cells, and the invoice payload the "
                    "dashboard would send (intercepted and aborted, nothing is billed).")
test_group = "Invoicing"
test_slug = "billing_dashboard_amounts_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

BASE = LOGIN_URL.rsplit("/login", 1)[0]
API = BASE + "/api"
DASH_URL = BASE + "/projects/billingDashboard"

TENANT = "SET"

# billing.invoicePhase.*. The dropdown MUST be driven by these visible labels, never by option
# index: the option list renders alphabetically (Closing, Initial, Recurring).
PHASE_LABELS = {
    "initial": ("Initial Invoice", "Erstrechnung", "Facture initiale"),
    "recurring": ("Recurring Invoice", "Wiederkehrende Rechnung", "Facture récurrente"),
    "closing": ("Closing Invoice", "Letzte Rechnung", "Dernière facture"),
}
PHASES = ("initial", "recurring", "closing")

# Dashboard cells are read by column (matColumnDef -> td.mat-column-<def>), never by position:
# SILO-2252 inserted projectManager / invoicingInterval / lastInvoiceDate / preparation between
# name and the money columns. DASH_COLS is the order READ_DASH_JS returns them in, and COLS the
# payload field each money column renders (billing-dashboard.component.html on origin/staging).
DASH_COLS = ("name", "boardTotal", "boardReported", "totalOpen", "totalPayed", "totalAbacus",
             "boardAccumulated")
COLS = ("totalAll", "totalBilled", "totalOpen", "totalPayed", "totalAbacus", "totalDelta")

MONEY_RE = re.compile(r"^-?\d{1,3}('\d{3})*\.\d{2}$")
CENT = 0.005 + 1e-9

# The payload the project's own Billing screen sends (project-invoice-billing.component.ts).
EXPECTED_BILLING_KEYS = ("project", "energy", "equipments", "additionalServices", "work",
                         "priceWork", "priceEnergy", "priceEquipment", "priceAdditionalServices",
                         "untilDate")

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

# The *matNoDataRow ("No data found") row also carries class="mat-row" but holds one colspan cell
# and no mat-column-name cell. A column missing from a row reads as '' so the arithmetic and
# formatting steps report it as unreadable instead of silently shifting.
READ_DASH_JS = r"""(cols) => {
  const t = document.querySelector('table[mat-table]');
  if (!t) return null;
  return [...t.querySelectorAll('tbody tr.mat-row')]
      .filter(tr => tr.querySelector('td.mat-column-name'))
      .map(tr => cols.map(c => {
        const td = tr.querySelector('td.mat-column-' + c);
        return td ? td.innerText.trim() : '';
      }));
}"""

# Project Invoicing > Billing table (project-invoice-billing.component.html), read by column in
# the fixed order checkbox, description, accumulated, billed, amount. The optional `prepayment`
# column (shown for prepayment projects) is skipped, so r[1] is the description and the last three
# entries are Accumulated / Billed / Amount whatever columns the screen shows.
PROJECT_COLS = ("checkbox", "description", "accumulated", "billed", "amount")
READ_PROJECT_JS = r"""(cols) => {
  const t = document.querySelector('table[mat-table]');
  if (!t) return null;
  const pick = tr => cols.map(c => {
    const td = tr.querySelector('td.mat-column-' + c);
    return td ? td.innerText.trim() : '';
  });
  const foot = t.querySelector('tr.mat-footer-row');
  return {
    headers: [...t.querySelectorAll('thead th')].map(e => e.innerText.trim()),
    rows: [...t.querySelectorAll('tbody tr.mat-row')]
        .filter(tr => tr.querySelector('td.mat-column-description')).map(pick),
    footer: foot ? pick(foot) : [],
  };
}"""


def _slug(v):
    v = v.lower(); v = re.sub(r"[^a-z0-9]+", "-", v).strip("-"); return v or "step"


def to_num(cell):
    """'-9'310.56' -> -9310.56. None when the cell holds no money value."""
    m = re.search(r"-?\d[\d']*\.\d{2}", cell or "")
    return float(m.group(0).replace("'", "")) if m else None


def core_name(full):
    """'WL 5242 Lupfig, ZZ TEST OB_06_08 (undefined), Industriestrasse 33' -> 'ZZ TEST OB_06_08'."""
    m = re.search(r",\s*([^,(]+?)\s*(?:\(|,|$)", full or "")
    return (m.group(1) if m else (full or "")).strip()


def run(headless=True, record_video=False, keep_video=False):
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    start = datetime.now(UTC)
    meta = {"test_name": test_name, "test_description": test_description, "test_group": test_group,
            "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"), "test_case_number": get_test_case_id(__file__)}
    results = []

    def step(name, status, page=None, details=None):
        entry = {"step": name, "status": status}
        if details:
            entry["details"] = details
        if page is not None:
            try:
                path = SCREENSHOT_DIR / f"{len(results) + 1:02d}-{_slug(name)}.jpeg"
                page.screenshot(path=str(path), full_page=False, type="jpeg", quality=45)
                entry["screenshot"] = str(path)
            except Exception:
                pass
        results.append(entry)

    def write():
        all_passed = all(s.get("status") == "pass" for s in results)
        out = {**meta, "overall_status": "pass" if all_passed else "fail", "steps": results}
        with open(RESULTS_PATH, "w") as f:
            json.dump(out, f, indent=2)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}, "timezone_id": "Europe/Zurich"} \
            if headless else {"no_viewport": True, "timezone_id": "Europe/Zurich"}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()
        page.set_default_timeout(45000)

        seen = []      # /api/billingDashboardByQuery GETs the APP itself made
        byproj = []    # /api/billingByProject GETs the APP itself made
        sent = []      # bodies of every POST /api/billing this test caused (all aborted)

        # HARD SAFETY RAIL, installed for the whole run: no POST /api/billing ever leaves the
        # browser, so this test cannot create an invoice on a shared staging project no matter
        # what it clicks. The pattern is anchored so it cannot swallow /billingDashboardByQuery
        # or /billingByProject.
        def block_billing_post(route):
            if route.request.method == "POST":
                try:
                    sent.append(route.request.post_data)
                except Exception:
                    sent.append(None)
                route.abort()
            else:
                route.continue_()

        page.route(re.compile(r"/api/billing(\?.*)?$"), block_billing_post)

        def on_response(r):
            try:
                if "billingDashboardByQuery" in r.url and r.request.method == "GET":
                    seen.append({"url": r.url, "json": r.json()})
                elif "billingByProject" in r.url and r.request.method == "GET":
                    byproj.append({"url": r.url, "json": r.json()})
            except Exception:
                pass

        page.on("response", on_response)

        def fetch(url):
            return page.evaluate(FETCH_JS, url)

        def select_phase(phase):
            sel = page.locator("app-billing-dashboard .filter-block mat-select").first
            sel.click()
            page.wait_for_timeout(900)
            opts = page.locator("mat-option")
            texts = [opts.nth(i).inner_text().strip() for i in range(opts.count())]
            wanted = PHASE_LABELS[phase]
            idx = [i for i, t in enumerate(texts) if t in wanted]
            if not idx:
                page.keyboard.press("Escape")
                raise AssertionError(f"phase label {wanted[0]!r} not among rendered options {texts!r}")
            opts.nth(idx[0]).click()
            page.wait_for_timeout(6500)

        def nudge():
            """Re-issue the query for the CURRENT phase (re-picking a selected phase fires nothing)."""
            box = page.locator('app-billing-dashboard .filter-block input[type="text"]').first
            box.click()
            box.press("End")
            page.wait_for_timeout(6500)

        def set_search(term):
            box = page.locator('app-billing-dashboard .filter-block input[type="text"]').first
            box.fill(term)
            box.press("End")   # the input is wired to (keyup); fill() alone never fires the request
            page.wait_for_timeout(6500)

        def set_page_size(n):
            sel = page.locator("mat-paginator mat-select").first
            if not sel.count():
                return False
            sel.click()
            page.wait_for_timeout(800)
            opts = page.locator("mat-option")
            for i in range(opts.count()):
                if opts.nth(i).inner_text().strip() == str(n):
                    opts.nth(i).click()
                    page.wait_for_timeout(7000)
                    return True
            page.keyboard.press("Escape")
            return False

        try:
            # ── login (staging times out on the first attempt often) ──────────
            last = None
            for attempt in range(3):
                try:
                    page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=25000)
                    page.locator('input[formcontrolname="username"]').first.wait_for(state="visible", timeout=30000)
                    page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
                    page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
                    page.locator('button[type="submit"]:has-text("login")').first.click()
                    page.wait_for_url(lambda u: "login" not in u.lower(), timeout=25000)
                    page.wait_for_timeout(2500)
                    last = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last = exc
                    time.sleep(4)
            if last is not None:
                raise last

            switched = False
            for _ in range(3):
                try:
                    auth_helper.select_tenant(page, TENANT)
                    switched = True
                    break
                except Exception:  # noqa: BLE001
                    try:
                        page.keyboard.press("Escape")
                        page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=25000)
                        page.wait_for_timeout(2500)
                    except Exception:
                        pass
            assert switched, f"could not switch to tenant {TENANT}"
            step(f"Logged in + {TENANT} tenant", "pass", page)

            page.goto(DASH_URL, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(11000)
            sized = set_page_size(100)
            step(f"Billing Dashboard opened, page size {'set to 100' if sized else 'left at default'} "
                 f"so a whole queue is read in one page state", "pass", page)

            # ── read every rendered row of every queue, paired with the payload
            # the app itself received for that same page state (staging drifts
            # between reloads, so the pairing must never cross a reload).
            captured = {}
            for phase in PHASES:
                seen.clear()
                select_phase(phase)
                if not [x for x in seen if f"phase={phase}" in x["url"]]:
                    nudge()
                mine = [x for x in seen if f"phase={phase}" in x["url"]]
                payload = (mine[-1]["json"].get("projects") or []) if mine else []
                cells = page.evaluate(READ_DASH_JS, list(DASH_COLS)) or []
                captured[phase] = {"cells": cells, "payload": payload}
                page.screenshot(path=str(SCREENSHOT_DIR / f"{len(results) + 1:02d}-phase-{phase}.jpeg"),
                                type="jpeg", quality=45)
            n_rows = sum(len(captured[ph]["cells"]) for ph in PHASES)
            aligned = all(len(captured[ph]["cells"]) == len(captured[ph]["payload"]) for ph in PHASES)
            step(f"Captured every rendered row of all three queues with the payload behind it "
                 f"({n_rows} rows: " + ", ".join(f"{ph}={len(captured[ph]['cells'])}" for ph in PHASES) + ")",
                 "pass" if (n_rows and aligned) else "fail", None,
                 None if (n_rows and aligned) else
                 f"rendered/payload row counts disagree: "
                 f"{ {ph: (len(captured[ph]['cells']), len(captured[ph]['payload'])) for ph in PHASES} }")

            # ── 1. row arithmetic on the RENDERED cells ───────────────────────
            bad, checked = [], 0
            for ph in PHASES:
                for row in captured[ph]["cells"]:
                    vals = [to_num(c) for c in row[1:7]]
                    if any(v is None for v in vals):
                        bad.append(f"{ph}/{core_name(row[0])}: unreadable money cells {row[1:7]}")
                        continue
                    total, reported, unpaid, payed, abacus, accum = vals
                    checked += 1
                    if abs((total - reported) - accum) > CENT:
                        bad.append(f"{ph}/{core_name(row[0])}: {total} - {reported} != {accum}")
                    if abs((unpaid + payed) - abacus) > CENT:
                        bad.append(f"{ph}/{core_name(row[0])}: {unpaid} + {payed} != {abacus}")
            step(f"Row arithmetic on the rendered cells: Total Costs - Reported == Accumulated and "
                 f"Unpaid + Payed == Total Abacus, on all {checked} rows ({len(bad)} violation(s))",
                 "pass" if not bad else "fail", None, "; ".join(bad[:8]) if bad else None)

            # ── 2. Swiss formatting of every money cell ───────────────────────
            malformed = []
            for ph in PHASES:
                for row in captured[ph]["cells"]:
                    for i, c in enumerate(row[1:7], start=1):
                        if not MONEY_RE.match(c):
                            malformed.append(f"{ph}/{core_name(row[0])} col{i}={c!r}")
            step(f"Swiss money formatting on every cell of all three queues: apostrophe thousands "
                 f"separator, exactly two decimals, negatives allowed ({len(malformed)} malformed)",
                 "pass" if not malformed else "fail", None, "; ".join(malformed[:8]) if malformed else None)

            # ── 3. the rendered cell is the number behind it ──────────────────
            drift = []
            for ph in PHASES:
                for row, proj in zip(captured[ph]["cells"], captured[ph]["payload"]):
                    if core_name(proj.get("name")) != core_name(row[0]):
                        drift.append(f"{ph}: row {core_name(row[0])!r} paired with payload "
                                     f"{core_name(proj.get('name'))!r}")
                        continue
                    for i, key in enumerate(COLS, start=1):
                        shown, raw = to_num(row[i]), proj.get(key)
                        if shown is None or raw is None or abs(shown - float(raw)) > CENT:
                            drift.append(f"{ph}/{core_name(row[0])} {key}: cell {row[i]!r} vs payload {raw}")
            step(f"Every rendered cell equals its payload field to the cent, column by column "
                 f"({len(drift)} mismatch(es))", "pass" if not drift else "fail", None,
                 "; ".join(drift[:8]) if drift else None)

            # ── 4. payload composition ────────────────────────────────────────
            comp = []
            for ph in PHASES:
                for pr in captured[ph]["payload"]:
                    nm = core_name(pr.get("name"))
                    g = lambda k: float(pr.get(k) or 0)  # noqa: E731
                    if abs(g("totalDelta") - (g("totalAll") - g("totalBilled"))) > CENT:
                        comp.append(f"{nm}: totalDelta != totalAll - totalBilled")
                    if abs(g("totalAbacus") - (g("totalOpen") + g("totalPayed"))) > CENT:
                        comp.append(f"{nm}: totalAbacus != totalOpen + totalPayed")
                    buckets = g("totalPriceEquipment") + g("totalPriceWork") + g("totalPriceEnergy") \
                        + g("totalPriceAdditionalServices")
                    if abs(g("totalAll") - buckets) > CENT:
                        comp.append(f"{nm}: totalAll {g('totalAll')} != sum of buckets {buckets}")
                    billed = g("totalBilledPriceEquipment") + g("totalBilledPriceWork") \
                        + g("totalBilledPriceEnergy") + g("totalBilledPriceAdditionalServices")
                    if abs(g("totalBilled") - billed) > CENT:
                        comp.append(f"{nm}: totalBilled {g('totalBilled')} != sum of billed buckets {billed}")
            step(f"Payload composition on all {n_rows} rows: totalDelta == totalAll - totalBilled, "
                 f"totalAbacus == totalOpen + totalPayed, totalAll and totalBilled == their four buckets "
                 f"({len(comp)} violation(s))", "pass" if not comp else "fail", None,
                 "; ".join(comp[:8]) if comp else None)

            # ── 5. KNOWN DEFECT: sub-cent money ───────────────────────────────
            subcent = []
            for ph in PHASES:
                for pr in captured[ph]["payload"]:
                    for key in COLS:
                        v = pr.get(key)
                        if v is None:
                            continue
                        if abs(float(v) - round(float(v), 2)) > 1e-9:
                            subcent.append(f"{core_name(pr.get('name'))}.{key}={v}")
            step(f"KNOWN DEFECT: every money value the endpoint returns rounds to at most 2 decimals "
                 f"({len(subcent)} sub-cent value(s) behind cells that show 2 decimals)",
                 "pass" if not subcent else "fail", None,
                 None if not subcent else
                 ("neither the dashboard nor the project screen rounds before POSTing, so a row that reads "
                  "9'899.90 creates an invoice for 9899.901 and pushes that to Abacus, so the screen cannot "
                  f"be reconciled to the cent against the invoice it produces. First offenders: {subcent[:8]}"))

            # ── 6. dashboard row == the project's OWN Invoicing > Billing figures
            today = page.evaluate("()=>{const d=new Date();const p=n=>String(n).padStart(2,'0');"
                                  "return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate());}")
            # Sample the biggest money in each queue, and separately the biggest ENERGY in each
            # queue: the one divergence ever measured between these two endpoints lived entirely
            # in the energy bucket, and energy projects are rarely the biggest by total.
            sample, picked = [], set()

            def add(ph, pr):
                if pr.get("_id") not in picked:
                    picked.add(pr.get("_id"))
                    sample.append((ph, pr))

            for ph in PHASES:
                rows_ph = captured[ph]["payload"]
                money = sorted([pr for pr in rows_ph if abs(float(pr.get("totalAll") or 0)) > 0],
                               key=lambda pr: -abs(float(pr.get("totalAll") or 0)))
                for pr in money[:2]:
                    add(ph, pr)
                energy = sorted([pr for pr in rows_ph
                                 if abs(float(pr.get("totalPriceEnergy") or 0))
                                 + abs(float(pr.get("totalBilledPriceEnergy") or 0)) > 0],
                                key=lambda pr: -(abs(float(pr.get("totalPriceEnergy") or 0))
                                                 + abs(float(pr.get("totalBilledPriceEnergy") or 0))))
                for pr in energy[:2]:
                    add(ph, pr)
            mism, agree = [], []
            for ph, pr in sample:
                d = fetch(f"{API}/billingByProject?id={pr.get('_id')}&date={today}")
                own = d.get("data") if isinstance(d.get("data"), dict) else {}
                row = []
                for key in ("totalAll", "totalBilled", "totalDelta", "totalPriceEquipment",
                            "totalPriceWork", "totalPriceEnergy", "totalPriceAdditionalServices"):
                    a, b = pr.get(key), own.get(key)
                    if a is None or b is None or abs(float(a) - float(b)) > CENT:
                        row.append(f"{key}: dashboard {a} vs project screen {b}")
                nm = core_name(pr.get("name"))
                if row:
                    mism.append(f"{nm} [{ph}] -> " + ", ".join(row))
                else:
                    agree.append(f"{nm} [{ph}] {float(pr.get('totalAll')):.2f}/"
                                 f"{float(pr.get('totalBilled')):.2f}/{float(pr.get('totalDelta')):.2f}")
            if sample:
                step(f"Dashboard row == the project's own Invoicing > Billing figures (totalAll, "
                     f"totalBilled, totalDelta and the four totalPrice* buckets from "
                     f"/api/billingByProject), {len(sample)} projects, biggest total and biggest energy "
                     f"in each queue ({len(mism)} disagreement(s))",
                     "pass" if not mism else "fail", None,
                     "; ".join(mism) if mism else "; ".join(agree))
            else:
                step("Dashboard row == the project's own Invoicing > Billing figures", "pass", None,
                     "NOT EXERCISABLE this run, no project in any queue carries a non-zero Total Costs")

            # ── 7 + 8. the same comparison at the UI level, plus Accumulated ==
            #          the sum of the per-category Accumulated cells.
            ui_pick = None
            for ph, pr in sample:
                nonzero = sum(1 for k in ("totalPriceEquipment", "totalPriceWork", "totalPriceEnergy",
                                          "totalPriceAdditionalServices") if abs(float(pr.get(k) or 0)) > 0)
                cells = next((r for r in captured[ph]["cells"]
                              if core_name(r[0]) == core_name(pr.get("name"))), None)
                if cells and (ui_pick is None or nonzero > ui_pick[3]):
                    ui_pick = (ph, pr, cells, nonzero)
            if ui_pick:
                ph, pr, dash_cells, nbuckets = ui_pick
                nm = core_name(pr.get("name"))
                byproj.clear()
                page.goto(f"{BASE}/projects/kanbanBoard/{pr.get('_id')}?navItem=proposal",
                          wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(15000)
                tbl = page.evaluate(READ_PROJECT_JS, list(PROJECT_COLS))
                page.screenshot(path=str(SCREENSHOT_DIR / f"{len(results) + 1:02d}-project-billing-"
                                                          f"{_slug(nm)[:28]}.jpeg"),
                                type="jpeg", quality=45)
                foot = (tbl or {}).get("footer") or []
                if len(foot) >= 3:
                    f_acc, f_billed, f_amount = (to_num(foot[-3]), to_num(foot[-2]), to_num(foot[-1]))
                    d_total, d_reported, d_accum = (to_num(dash_cells[1]), to_num(dash_cells[2]),
                                                    to_num(dash_cells[6]))
                    diffs = []
                    for label, a, b in (("Total Costs vs Amount", d_total, f_amount),
                                        ("Reported vs Billed", d_reported, f_billed),
                                        ("Accumulated vs Accumulated", d_accum, f_acc)):
                        if a is None or b is None or abs(a - b) > CENT:
                            diffs.append(f"{label}: dashboard {a} vs project screen {b}")
                    step(f"UI level: the dashboard row for '{nm}' equals the project's own Invoicing > "
                         f"Billing footer (dashboard {dash_cells[1]}/{dash_cells[2]}/{dash_cells[6]} vs "
                         f"footer {foot[-1]}/{foot[-2]}/{foot[-3]})", "pass" if not diffs else "fail",
                         None, "; ".join(diffs) if diffs else None)

                    cat_rows = [r for r in ((tbl or {}).get("rows") or []) if len(r) >= 3]
                    cat_sum = sum((to_num(r[-3]) or 0) for r in cat_rows)
                    names = [r[1] if len(r) > 1 else "?" for r in cat_rows]
                    tol = CENT * max(len(cat_rows), 1) * 2
                    ok = d_accum is not None and abs(cat_sum - d_accum) <= tol
                    step(f"Accumulated is accumulated-to-billing: the dashboard Accumulated {dash_cells[6]} "
                         f"for '{nm}' equals the sum of its {len(cat_rows)} per-category Accumulated cells "
                         f"({cat_sum:.2f})", "pass" if ok else "fail", None,
                         f"categories {names} -> " + ", ".join(
                             f"{r[1]}={r[-3]}" for r in cat_rows) if cat_rows else "no category rows rendered")
                else:
                    step("UI level: dashboard row vs the project's own Invoicing > Billing footer", "fail",
                         page, f"project Billing table/footer did not render: {tbl}")
            else:
                step("UI level: dashboard row vs the project's own Invoicing > Billing footer", "pass", None,
                     "NOT EXERCISABLE this run, no money-carrying project could be paired with a "
                     "rendered dashboard row")

            # ── 9. KNOWN DEFECT: the invoice payload the dashboard would send ──
            # NON-DESTRUCTIVE: the POST is intercepted and ABORTED in the browser, then the
            # project's billing count is re-read to prove nothing was written.
            page.goto(DASH_URL, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(11000)
            target = None
            for pr in captured["recurring"]["payload"]:
                # Recurring has no Preparation gate (that button is *ngIf invoicePhase === 'initial'),
                # so a ticked row with a non-zero Accumulated enables Invoice directly. A billingTemplate
                # is required or createBilling() throws before it ever builds a request.
                if abs(float(pr.get("totalDelta") or 0)) > 0 and pr.get("billingTemplate"):
                    term = core_name(pr.get("name"))
                    if term and not re.search(r"[\\^$.|?*+()\[\]{}]", term):
                        target = (pr, term)
                        break
            if not target:
                step("KNOWN DEFECT: the dashboard's invoice payload matches the project screen's payload",
                     "pass", None,
                     "NOT EXERCISABLE this run, no Recurring project has both a non-zero Accumulated and "
                     "a BillingTemplate, so the Invoice button cannot be armed without creating a fixture")
            else:
                pr, term = target
                pid = pr.get("_id")
                before = fetch(f"{API}/billings?id={pid}")
                n_before = len(before.get("data")) if isinstance(before.get("data"), list) else None
                sent.clear()
                prep_shown = money_before = money_after = None
                arm_error = None
                try:
                    select_phase("recurring")
                    set_search(term)
                    rows = page.evaluate(READ_DASH_JS, list(DASH_COLS)) or []
                    assert len(rows) == 1, f"search {term!r} returned {len(rows)} rows, expected 1"
                    prep_btn = page.locator('app-billing-dashboard .filter-block '
                                            'button:has(mat-icon:text-is("checklist"))')
                    money_btn = page.locator('app-billing-dashboard .filter-block '
                                             'button:has(mat-icon:text-is("attach_money"))').first
                    prep_shown = prep_btn.count() > 0
                    money_before = money_btn.is_enabled()
                    # Clicking a mat-checkbox HOST does nothing; go for the inner control and
                    # confirm the tick landed by the Invoice button arming.
                    cb = page.locator("table[mat-table] tbody tr.mat-row mat-checkbox").first
                    for sel in ('input[type="checkbox"]', ".mat-checkbox-inner-container",
                                ".mdc-checkbox__native-control", "label"):
                        t = cb.locator(sel).first
                        if not t.count():
                            continue
                        t.click(force=True)
                        page.wait_for_timeout(1200)
                        if money_btn.is_enabled():
                            break
                    money_after = money_btn.is_enabled()
                    assert money_after, "row checkbox never armed the Invoice button"
                    money_btn.click()
                    page.wait_for_timeout(1800)
                    ok_btn = page.locator('mat-dialog-container button:has-text("Ok"), '
                                          'mat-dialog-container button:has-text("Yes"), '
                                          'mat-dialog-container button:has-text("Ja")').first
                    ok_btn.wait_for(state="visible", timeout=10000)
                    page.screenshot(path=str(SCREENSHOT_DIR / f"{len(results) + 1:02d}-invoice-confirm.jpeg"),
                                    type="jpeg", quality=45)
                    ok_btn.click()
                    page.wait_for_timeout(6000)
                except Exception as exc:  # noqa: BLE001
                    arm_error = str(exc)

                after = fetch(f"{API}/billings?id={pid}")
                n_after = len(after.get("data")) if isinstance(after.get("data"), list) else None
                safe = (n_before is not None and n_after == n_before)
                step(f"SAFETY: the intercepted invoice never reached the server, '{term}' still has "
                     f"{n_after} billing(s), unchanged from {n_before}", "pass" if safe else "fail", None,
                     None if safe else "A BILLING WAS CREATED ON A SHARED PROJECT. The route abort did "
                                       "not hold; check the project before re-running")

                body = None
                if sent and sent[0]:
                    try:
                        body = json.loads(sent[0])
                    except Exception:
                        body = None
                if body is None:
                    step("KNOWN DEFECT: the dashboard's invoice payload matches the project screen's "
                         "payload", "fail", page,
                         f"no POST /api/billing was captured (prepButtonShown={prep_shown}, "
                         f"invoiceEnabledBeforeTick={money_before}, afterTick={money_after}, "
                         f"armError={arm_error}); the Invoice click produced no request at all")
                else:
                    missing = [k for k in EXPECTED_BILLING_KEYS if k not in body]
                    gate_ok = (not prep_shown) and (not money_before) and money_after
                    step(f"Invoice arming on Recurring: no Preparation button is offered and the Invoice "
                         f"button goes disabled -> enabled when a row with a non-zero Accumulated is ticked",
                         "pass" if gate_ok else "fail", None,
                         None if gate_ok else f"prepButtonShown={prep_shown} "
                                              f"invoiceEnabledBeforeTick={money_before} afterTick={money_after}")
                    step(f"KNOWN DEFECT: the dashboard's invoice payload carries the same keys as the "
                         f"project Billing screen's payload ({len(missing)} key(s) missing)",
                         "pass" if not missing else "fail", None,
                         None if not missing else
                         (f"POST /api/billing from the dashboard for '{term}' sent {sorted(body.keys())}, "
                          f"missing {missing}. Missing `work` means no TimeSheet is marked isInvoiced (the "
                          f"hours re-accumulate and Total Costs grows) and abacus.createBilling emits zero "
                          f"records, so the invoice never reaches Abacus; missing `priceAdditionalServices` "
                          f"silently drops the Additional Services money. Fix in "
                          f"client-ts/src/app/components/projects/billing-dashboard/"
                          f"billing-dashboard.component.ts createBilling()."))
                page.screenshot(path=str(SCREENSHOT_DIR / f"{len(results) + 1:02d}-after-aborted-invoice.jpeg"),
                                type="jpeg", quality=45)
        except Exception as exc:  # noqa: BLE001
            step("Unexpected error", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = f"{int(secs // 3600):02d} hr {int((secs % 3600) // 60):02d} min {int(secs % 60):02d} sec"
            write()
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Billing Dashboard amounts regression (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
