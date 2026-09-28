"""
Test case: Billing Dashboard phase queues (SET): structural regression, NON-DESTRUCTIVE.

Guards the three invoicing queues on /projects/billingDashboard (Initial Invoice, Recurring
Invoice, Closing Invoice). It creates nothing, prepares nothing and invoices nothing. It only
reads the dashboard and the API behind it (/api/billingDashboardByQuery) plus two independent
endpoints (/api/project, /api/billings) used as ground truth.

What it asserts (every check traces to a measured invariant, no invented rules):

  1. The phase dropdown exposes all three queues BY LABEL. The option list is rendered through
     the keyvalue pipe and therefore comes out ALPHABETICALLY (Closing, Initial, Recurring),
     which is NOT the logical order. Selecting by index silently reads the wrong queue, so the
     test always selects by visible label.
  2. UI paginator total == the `count` field of the /api/billingDashboardByQuery response the app
     itself received for that phase, and the number of rendered rows == min(pageSize, count).
     Read inside ONE page state: staging is shared and the counts drift between reloads.
  3. The three queues PARTITION the projects: the id sets are pairwise disjoint and
     count(initial) + count(recurring) + count(closing) == |union|.
  4. The queues COVER the universe: the union equals active + postProcessing from
     /api/projectsByState.
  5. Membership matches each project's own facts, read from independent endpoints:
     initial   -> billings == 0
     recurring -> billings >= 1 AND state != 'postProcessing'
     closing   -> state == 'postProcessing'
  6. Search composes with the phase filter: a project that lives in exactly one queue returns
     1 row under its own phase and 0 rows under any other.
  7. Pagination is lossless: sweeping every page of a phase yields exactly `count` distinct ids
     and the same set as one full pull.

KNOWN DEFECT, DELIBERATELY RED
  `filterByPhase()` (api/app/lib/calcInvoice.js:1659, duplicated verbatim in
  api/app/lib/invoicing/invoiceCalculation.js:657) tests only billings for `initial` and only
  state for `closing`:
      initial   = no billings                                (state ignored)
      recurring = has billings AND state !== 'postProcessing'
      closing   = state === 'postProcessing'                 (billings ignored)
  A project in postProcessing that was never invoiced satisfies BOTH `initial` and `closing`, so
  it is listed in two queues at once and can be picked up twice. The disjointness step and the
  partition-sum step below are therefore RED on purpose and name the offending projects; they go
  green the day `initial` gains `&& p.state !== 'postProcessing'` (in BOTH copies) and stay red
  until then. Nothing else in this file is expected to fail.

Checks that the tenant currently has no data for (e.g. a queue with no exclusive project to
search on) are recorded as NOT EXERCISABLE rather than failed.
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

test_name = "Billing Dashboard phase queues (SET)"
test_description = ("Non-destructive structural regression for the Billing Dashboard's three invoicing "
                    "queues: the phases must partition the projects (no project in two queues), the UI "
                    "paginator totals must equal the API counts, search must compose with the phase "
                    "filter, queue membership must match each project's own billings count and state, "
                    "and pagination must be lossless. The Initial/Closing overlap produced by "
                    "filterByPhase() is asserted as a failing check so it goes green when fixed.")
test_group = "Invoicing"
test_slug = "billing_dashboard_phases_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

BASE = LOGIN_URL.rsplit("/login", 1)[0]
API = BASE + "/api"
DASH_URL = BASE + "/projects/billingDashboard"

TENANT = "SET"
TENANT_XPATH = ("xpath=/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]"
                "/div[2]/div[1]/mat-form-field/div")

# billing.invoicePhase.* from api/app/config/locales/{en,de,fr}.json. The dropdown MUST be
# driven by these visible labels, never by option index (the list renders alphabetically).
PHASE_LABELS = {
    "initial": ("Initial Invoice", "Erstrechnung", "Facture initiale"),
    "recurring": ("Recurring Invoice", "Wiederkehrende Rechnung", "Facture récurrente"),
    "closing": ("Closing Invoice", "Letzte Rechnung", "Dernière facture"),
}
PHASES = ("initial", "recurring", "closing")

# The app's own token, so the probe reads exactly what the logged-in session reads.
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

# NOTE: the *matNoDataRow ("No data found") row also carries class="mat-row" but holds a single
# colspan cell, so real data rows are the ones with more than one <td>.
READ_ROWS_JS = r"""() => {
  const t = document.querySelector('table[mat-table]');
  if (!t) return {rows: null, names: []};
  const rows = [...t.querySelectorAll('tbody tr.mat-row')]
      .map(tr => [...tr.querySelectorAll('td')].map(td => td.innerText.trim()))
      .filter(cells => cells.length > 1);
  return {rows: rows.length, names: rows.map(r => r[0])};
}"""


def _slug(v):
    v = v.lower(); v = re.sub(r"[^a-z0-9]+", "-", v).strip("-"); return v or "step"


def parse_range(label):
    """Parse a mat-paginator range label into (start, end, total). '0 of 0' -> (0, 0, 0)."""
    s = (label or "").strip()
    m = re.search(r"(\d+)\s*[-–]\s*(\d+)\s+(?:of|von|de|sur)\s+([\d'’,.]+)", s)
    if m:
        return int(m.group(1)), int(m.group(2)), int(re.sub(r"[^\d]", "", m.group(3)))
    m = re.search(r"(\d+)\s+(?:of|von|de|sur)\s+([\d'’,.]+)", s)
    if m:
        return 0, 0, int(re.sub(r"[^\d]", "", m.group(2)))
    return None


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

        seen = []   # every /api/billingDashboardByQuery GET the APP itself made

        def on_response(r):
            if "billingDashboardByQuery" in r.url and r.request.method == "GET":
                try:
                    j = r.json()
                    seen.append({"url": r.url, "count": j.get("count"),
                                 "names": [x.get("name") for x in (j.get("projects") or [])]})
                except Exception:
                    pass

        page.on("response", on_response)

        def fetch(url):
            return page.evaluate(FETCH_JS, url)

        def dash_pull(phase, limit=1000, order="name", search=""):
            d = fetch(f"{API}/billingDashboardByQuery?page=1&limit={limit}&order={order}"
                      f"&search={search}&phase={phase}")
            data = d.get("data") or {}
            return {"status": d.get("status"), "count": data.get("count"),
                    "projects": [{"id": x.get("_id"), "name": x.get("name"), "state": x.get("state"),
                                  "nb": len(x.get("billings") or [])}
                                 for x in (data.get("projects") or [])]}

        def select_phase(phase):
            """Select the invoice-phase dropdown BY VISIBLE LABEL. Returns the option labels seen."""
            sel = page.locator("app-billing-dashboard mat-toolbar mat-select").first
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
            return texts

        def read_ui():
            rng = page.locator(".mat-paginator-range-label, .mat-mdc-paginator-range-label").first
            label = rng.inner_text().strip() if rng.count() else ""
            tbl = page.evaluate(READ_ROWS_JS)
            trigger = page.locator("app-billing-dashboard mat-toolbar mat-select").first.inner_text().strip()
            return {"label": label, "parsed": parse_range(label), "rows": tbl["rows"],
                    "names": tbl["names"], "trigger": trigger}

        def set_search(term):
            box = page.locator('app-billing-dashboard mat-toolbar input[type="text"]').first
            box.fill(term)
            box.press("End")   # the input is wired to (keyup); fill() alone never fires the request
            page.wait_for_timeout(6500)

        def nudge():
            """Force a fresh /billingDashboardByQuery for the CURRENT phase.

            Re-picking a phase that is already selected emits no selectionChange and therefore no
            request, so the search box (wired to keyup -> search()) is used to re-issue the query
            without changing what is being asked for.
            """
            box = page.locator('app-billing-dashboard mat-toolbar input[type="text"]').first
            box.click()
            box.press("End")
            page.wait_for_timeout(6500)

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
                    page.locator(TENANT_XPATH).click(timeout=12000)
                    page.wait_for_timeout(1200)
                    page.locator(f'mat-option:has-text("{TENANT}")').first.click()
                    page.wait_for_timeout(4000)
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
            base_ui = read_ui()
            assert base_ui["rows"] is not None, "Billing Dashboard table did not render"
            step(f"Billing Dashboard opened (default phase trigger {base_ui['trigger']!r}, "
                 f"paginator {base_ui['label']!r})", "pass", page)

            # ── 1. all three queues selectable BY LABEL ───────────────────────
            option_labels = None
            try:
                option_labels = select_phase("initial")
                found = {ph: any(t in PHASE_LABELS[ph] for t in option_labels) for ph in PHASES}
                trigger = read_ui()["trigger"]
                ok = all(found.values()) and trigger in PHASE_LABELS["initial"]
                step("Phase dropdown exposes all three queues by visible label (selection is BY LABEL, because "
                     "the option list renders alphabetically, so an index would read the wrong queue)",
                     "pass" if ok else "fail", page,
                     f"options rendered in order {option_labels!r}; found={found}; "
                     f"trigger after selecting 'initial' by label={trigger!r}")
            except Exception as exc:  # noqa: BLE001
                step("Phase dropdown exposes all three queues by visible label", "fail", page, str(exc))

            # ── 2. UI paginator total == the count the APP received, per phase ─
            for phase in PHASES:
                try:
                    seen.clear()
                    select_phase(phase)
                    if not [x for x in seen if f"phase={phase}" in x["url"]]:
                        nudge()   # phase was already selected -> no selectionChange -> no request
                    ui = read_ui()
                    mine = [x for x in seen if f"phase={phase}" in x["url"]]
                    app_count = mine[-1]["count"] if mine else None
                    parsed = ui["parsed"]
                    ui_total = parsed[2] if parsed else None
                    shown = (parsed[1] - parsed[0] + 1) if (parsed and parsed[1]) else 0
                    ok = (app_count is not None and ui_total == app_count
                          and ui["rows"] == shown
                          and ui["trigger"] in PHASE_LABELS[phase])
                    step(f"Phase '{phase}': UI paginator total {ui_total} == API count {app_count} "
                         f"(and {ui['rows']} rows rendered for range {ui['label']!r})",
                         "pass" if ok else "fail", page,
                         None if ok else (f"ui={ui['label']!r} rows={ui['rows']} app_count={app_count} "
                                          f"trigger={ui['trigger']!r} url={mine[-1]['url'] if mine else None}"))
                except Exception as exc:  # noqa: BLE001
                    step(f"Phase '{phase}': UI paginator total == API count", "fail", page, str(exc))

            # ── one tight snapshot of all three queues + the state census ─────
            # Staging is shared and the counts drift between reloads, so every set comparison
            # below is taken from THIS burst and never across a page reload.
            pull = {ph: dash_pull(ph) for ph in PHASES}
            ids = {ph: {x["id"] for x in pull[ph]["projects"]} for ph in PHASES}
            by_id = {}
            for ph in PHASES:
                for x in pull[ph]["projects"]:
                    by_id[x["id"]] = x
            census = {}
            for st in ("active", "postProcessing"):
                d = fetch(f"{API}/projectsByState?state={st}")
                arr = d.get("data") or []
                census[st] = {x.get("_id") for x in arr} if isinstance(arr, list) else set()
            union = ids["initial"] | ids["recurring"] | ids["closing"]
            pull_ok = all(pull[ph]["status"] == 200 for ph in PHASES) and all(
                pull[ph]["count"] == len(pull[ph]["projects"]) for ph in PHASES)
            step(f"Single-instant pull of the three queues: initial={pull['initial']['count']}, "
                 f"recurring={pull['recurring']['count']}, closing={pull['closing']['count']}; "
                 f"universe active={len(census['active'])} + postProcessing={len(census['postProcessing'])}",
                 "pass" if pull_ok else "fail", None,
                 None if pull_ok else f"counts vs returned rows disagree: "
                                      f"{ {ph: (pull[ph]['count'], len(pull[ph]['projects'])) for ph in PHASES} }")

            # ── 3. pairwise disjoint ──────────────────────────────────────────
            ir = ids["initial"] & ids["recurring"]
            step(f"initial ∩ recurring is empty ({len(ir)} shared)", "pass" if not ir else "fail", None,
                 None if not ir else f"shared: {sorted(by_id[i]['name'] for i in ir)[:10]}")

            rc = ids["recurring"] & ids["closing"]
            step(f"recurring ∩ closing is empty ({len(rc)} shared)", "pass" if not rc else "fail", None,
                 None if not rc else f"shared: {sorted(by_id[i]['name'] for i in rc)[:10]}")

            ic = ids["initial"] & ids["closing"]
            overlap_names = sorted(core_name(by_id[i]["name"]) for i in ic)
            offenders = [i for i in ic
                         if by_id[i]["state"] == "postProcessing" and by_id[i]["nb"] == 0]
            step(f"initial ∩ closing is empty. KNOWN DEFECT filterByPhase(): {len(ic)} project(s) are "
                 f"listed in BOTH the Initial Invoice and the Closing Invoice queue",
                 "pass" if not ic else "fail", None,
                 None if not ic else
                 (f"{len(ic)} double-listed project(s), {len(offenders)} of them state=postProcessing with "
                  f"0 billings (which is the exact defect: `initial` ignores state, `closing` ignores "
                  f"billings): {overlap_names}. Fix = add `&& p.state !== 'postProcessing'` to the "
                  f"`initial` predicate in BOTH copies of filterByPhase "
                  f"(api/app/lib/calcInvoice.js:1659 and api/app/lib/invoicing/invoiceCalculation.js:657)."))

            # ── 3b. the queues must sum without overlap ───────────────────────
            total = sum(pull[ph]["count"] or 0 for ph in PHASES)
            step(f"Queues sum without overlap: {pull['initial']['count']} + {pull['recurring']['count']} + "
                 f"{pull['closing']['count']} = {total} against a union of {len(union)} distinct projects",
                 "pass" if total == len(union) else "fail", None,
                 None if total == len(union) else
                 f"{total - len(union)} project(s) counted twice, same root cause as the "
                 f"initial ∩ closing overlap above")

            # ── 4. coverage ───────────────────────────────────────────────────
            universe = census["active"] | census["postProcessing"]
            missing = universe - union
            extra = union - universe
            cov_ok = not missing and not extra
            step(f"Queues cover the universe: union of the three queues ({len(union)}) == active + "
                 f"postProcessing ({len(universe)})", "pass" if cov_ok else "fail", None,
                 None if cov_ok else
                 f"invisible to invoicing (in no queue): {sorted(missing)[:10]}; "
                 f"shown but not active/postProcessing: {sorted(core_name(by_id[i]['name']) for i in extra)[:10]}")

            # ── 5. membership vs each project's OWN state and billing count ───
            # Ground truth comes from /api/project and /api/billings, not from the dashboard payload.
            sample = []
            for ph in PHASES:
                excl = [x for x in pull[ph]["projects"]
                        if all(x["id"] not in ids[o] for o in PHASES if o != ph)]
                sample += [(ph, x) for x in (excl or pull[ph]["projects"])[:3]]
            for i in sorted(ic)[:2]:
                sample.append(("initial+closing", by_id[i]))
            violations, checked = [], []
            for ph, proj in sample:
                pr = fetch(f"{API}/project?id={proj['id']}")
                bl = fetch(f"{API}/billings?id={proj['id']}")
                pdata = pr.get("data") if isinstance(pr.get("data"), dict) else {}
                barr = bl.get("data") if isinstance(bl.get("data"), list) else []
                state, nb = pdata.get("state"), len(barr)
                checked.append(f"{core_name(proj['name'])} [{ph}] state={state} billings={nb}")
                for q in ph.split("+"):
                    if q == "initial" and nb != 0:
                        violations.append(f"{core_name(proj['name'])} is in `initial` but has {nb} billing(s)")
                    if q == "recurring" and (nb < 1 or state == "postProcessing"):
                        violations.append(f"{core_name(proj['name'])} is in `recurring` with "
                                          f"billings={nb} state={state}")
                    if q == "closing" and state != "postProcessing":
                        violations.append(f"{core_name(proj['name'])} is in `closing` but state={state}")
            step(f"Queue membership matches each project's own state + billing count read from "
                 f"/api/project and /api/billings ({len(sample)} projects sampled, {len(violations)} violation(s))",
                 "pass" if not violations else "fail", None,
                 "; ".join(violations) if violations else "; ".join(checked))

            # ── 6. search composes with the phase filter ──────────────────────
            # Pick a project that lives in exactly ONE queue and whose name is a safe, unique
            # search term; assert 1 row under its own phase and 0 rows under another.
            cases, notex = [], []
            for ph in PHASES:
                pick = None
                for x in pull[ph]["projects"]:
                    if any(x["id"] in ids[o] for o in PHASES if o != ph):
                        continue
                    term = core_name(x["name"])
                    if not term or re.search(r"[\\^$.|?*+()\[\]{}]", term):
                        continue
                    if sum(1 for i in union if term.lower() in (by_id[i]["name"] or "").lower()) != 1:
                        continue
                    pick = (x, term)
                    break
                if pick:
                    other = next(o for o in PHASES if o != ph)
                    cases.append((ph, other, pick[0], pick[1]))
                else:
                    notex.append(ph)
            search_fail, search_ok = [], []
            for own, other, proj, term in cases:
                try:
                    select_phase(own)
                    set_search(term)
                    a = read_ui()
                    hit = (a["parsed"][2] if a["parsed"] else None) == 1 and a["rows"] == 1 and \
                        term.lower() in (a["names"][0] or "").lower()
                    select_phase(other)
                    b = read_ui()
                    miss = (b["parsed"][2] if b["parsed"] else None) == 0 and b["rows"] == 0
                    (search_ok if (hit and miss) else search_fail).append(
                        f"{term!r}: {own}->{a['label']!r}/{a['rows']} rows, {other}->{b['label']!r}/{b['rows']} rows")
                    if not (hit and miss):
                        page.screenshot(path=str(SCREENSHOT_DIR / f"{len(results) + 1:02d}-search-leak-"
                                                                  f"{_slug(term)}.jpeg"),
                                        type="jpeg", quality=45)
                    set_search("")
                except Exception as exc:  # noqa: BLE001
                    search_fail.append(f"{term!r}: {exc}")
                    try:
                        set_search("")
                    except Exception:
                        pass
            if cases:
                step(f"Search composes with the phase filter: {len(cases)} single-queue project(s) return "
                     f"1 row under their own phase and 0 rows under another "
                     f"({len(search_fail)} failure(s))", "pass" if not search_fail else "fail", page,
                     "; ".join(search_fail) if search_fail else "; ".join(search_ok))
            if notex:
                step(f"Search x phase composition for queue(s) {notex} (needs a project that lives in that "
                     f"queue ONLY and has a regex-safe, unique name)", "pass", None,
                     "NOT EXERCISABLE this run, the tenant has no such project in "
                     f"{notex}; the other queues were exercised")

            # ── 7. pagination is lossless ─────────────────────────────────────
            page_fail, page_ok = [], []
            for ph in PHASES:
                total_ph = pull[ph]["count"] or 0
                if not total_ph:
                    page_ok.append(f"{ph}: empty queue, nothing to sweep")
                    continue
                collected, npages = [], (total_ph + 9) // 10
                for pno in range(1, npages + 1):
                    d = fetch(f"{API}/billingDashboardByQuery?page={pno}&limit=10"
                              f"&order=-boardAccumulated&search=&phase={ph}")
                    collected += [x.get("_id") for x in ((d.get("data") or {}).get("projects") or [])]
                dupes = len(collected) - len(set(collected))
                lost = ids[ph] - set(collected)
                if dupes or lost or len(collected) != total_ph:
                    page_fail.append(f"{ph}: {npages} pages -> {len(collected)} rows for count {total_ph}, "
                                     f"{dupes} duplicate(s), {len(lost)} dropped")
                else:
                    page_ok.append(f"{ph}: {npages} pages -> {len(collected)}/{total_ph} rows, all distinct, "
                                   f"none dropped")
            step(f"Pagination is lossless: sweeping every page at limit=10 with the order the UI sends "
                 f"(-boardAccumulated) reproduces each queue exactly ({len(page_fail)} failure(s))",
                 "pass" if not page_fail else "fail", None,
                 "; ".join(page_fail) if page_fail else "; ".join(page_ok))

            page.screenshot(path=str(SCREENSHOT_DIR / f"{len(results) + 1:02d}-final-dashboard.jpeg"),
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
    ap = argparse.ArgumentParser(description="Billing Dashboard phase-queue regression (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
