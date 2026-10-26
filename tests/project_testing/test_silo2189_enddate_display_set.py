"""
Test case: SILO-2189 / SILO-2299 - rental end date colour and weight on Active projects (SET)

AGREED RULE (origin/staging df9579ba1 SILO-2189, e2f5b4e89 SILO-2299; kanban-board and
projects-table identical; confirmed with Simon and Roman, Largo Q-20261026-1):
  red  rgb(211, 47, 47) bold     Confirmed AND rental end date passed
  orange rgb(239, 95, 23) bold   NOT Confirmed AND initial end date passed
  normal rgb(0, 54, 109) bold    Confirmed AND end date still in the future
  normal rgb(0, 54, 109) normal  otherwise (unconfirmed, initial end date in the future)
Only the Active and Ready (prepared) columns colour; Invoicing never does.

HOW
  Fixtures are picked at run time from GET /api/projectsByStateByQuery?state=active: one Active
  project per case, with its dates at least 36 h away from now so the day boundary cannot flip
  the verdict. The test writes nothing. Each project is searched on the board, then read in the
  ACTIVE column card and in the LIST view (clicking the column title re-renders it as
  app-projects-table). Colour and weight come from COMPUTED style.
  A case with no Active project on staging (SET has no Confirmed project with a future end date
  on 2026-10-26) is reported as not exercisable, not as passed.

  Requirement 3 (unconfirmed end dates pushed forward) is a nightly job; one session can only
  report Active, unconfirmed projects whose initial end date passed but whose end date did not
  move, so that check is informational.

History: until 2026-10-26 this test wrote dates on four fixed project ids. Two of them had moved
to Invoicing, so their cards were never on screen ("found: false") and the test failed for that
reason, not because of the app.
"""
import argparse
import json
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, timedelta, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from utils.overlay_helper import install_overlay_neutralizer
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H
from utils.silo_qa import api

test_name = "SILO-2189 rental end date colour and weight on Active projects (SET)"
test_description = (
    "Picks one Active SET project per end-date case from the API (confirmed/unconfirmed, end or "
    "initial end date passed/future) and checks the computed colour and weight of its end date "
    "in the ACTIVE kanban column and in the LIST view against the agreed SILO-2189/SILO-2299 rule. "
    "Writes no data.")
test_group = "Project Testing"
test_slug = "silo2189_enddate_display_set"
TENANT = "SET"

BASE = "https://st.sutertechnologies.com"
# run_suite.py reads docs/artifacts/<test_slug>/<test_slug>.json; any other folder is scored
# as "no report" = FAILED even when every step passed (2026-10-26).
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

RED = "rgb(211, 47, 47)"        # #d32f2f, confirmed + end date passed
ORANGE = "rgb(239, 95, 23)"     # #ef5f17, unconfirmed + initial end date passed
NORMAL = "rgb(0, 54, 109)"      # inherited text colour
MARGIN = timedelta(hours=36)    # keep fixtures away from the day boundary

# (case label, expected colour, expected weight)
CASES = {
    "confirmed_past": ("Confirmed + end date passed", RED, "700"),
    "unconfirmed_initial_past": ("Not confirmed + initial end date passed", ORANGE, "700"),
    "confirmed_future": ("Confirmed + end date in the future", NORMAL, "700"),
    "unconfirmed_future": ("Not confirmed + initial end date in the future", NORMAL, "400"),
}

CARD_JS = r"""(ids)=>{
  const res={};
  ids.forEach(id=>{
    const a=[...document.querySelectorAll('a[href]')]
       .find(x=>(x.getAttribute('href')||'').endsWith('/'+id));
    if(!a){res[id]={found:false};return;}
    const colEl=a.closest('.kanbanBoard-block-wrap');
    const col=colEl?((colEl.querySelector('span.md-title')||{}).innerText||'').trim():'?';
    const card=a.closest('.kanbanBoard-block-wrap-content-text');
    if(!card){res[id]={found:true,col,card:false};return;}
    const wrap=card.querySelector('.kanbanBoard-icon-endDate-wrap');
    if(!wrap){res[id]={found:true,col,dateShown:false};return;}
    const cands=[...wrap.children].filter(c=>/\d{2}\.\d{2}\.\d{4}/.test(c.innerText||''));
    const el=cands[cands.length-1];
    if(!el){res[id]={found:true,col,dateShown:false};return;}
    const cs=getComputedStyle(el);
    res[id]={found:true,col,dateShown:true,text:(el.innerText||'').trim(),
             color:cs.color,fontWeight:cs.fontWeight};
  });
  return res;}"""

TABLE_JS = r"""(ids)=>{
  const res={headers:[...document.querySelectorAll('table th')].map(t=>t.innerText.trim())};
  ids.forEach(id=>{
    const a=[...document.querySelectorAll('table a[href]')]
       .find(x=>(x.getAttribute('href')||'').endsWith('/'+id));
    if(!a){res[id]={found:false};return;}
    const tr=a.closest('tr');
    const td=tr?tr.querySelector('td.mat-column-endDate'):null;
    if(!td){res[id]={found:true,dateShown:false};return;}
    const cs=getComputedStyle(td);
    res[id]={found:true,dateShown:true,text:(td.innerText||'').trim(),
             color:cs.color,fontWeight:cs.fontWeight};
  });
  return res;}"""

def _slug(v):
    v = re.sub(r"[^a-z0-9]+", "-", (v or "").lower()).strip("-")
    return v or "step"


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page is not None:
        try:
            path = SCREENSHOT_DIR / f"{len(results) + 1:02d}-{_slug(name)[:70]}.jpeg"
            page.screenshot(path=str(path), full_page=False, type="jpeg", quality=70)
            entry["screenshot"] = str(path)
        except Exception:  # noqa: BLE001
            pass
    results.append(entry)


def write_results(results, meta=None):
    # "skip" means the condition is not decidable inside one browser session
    # (a nightly job, for instance). That is UNVERIFIED, not a defect, and
    # colouring it red trains people to ignore this test's red.
    ok = all(s.get("status") in ("pass", "skip") for s in results)
    out = {"overall_status": "pass" if ok else "fail", "steps": results}
    if meta:
        out = {**meta, **out}
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(RESULTS_PATH, "w") as f:
        json.dump(out, f, indent=2)


def login_retry(page, attempts=3):
    last = None
    for _ in range(attempts):
        try:
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            return
        except Exception as exc:  # noqa: BLE001
            last = exc
            page.wait_for_timeout(5000)
    raise last


def _dt(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def pick_fixtures(page):
    """One Active SET project per case from the API, dates at least MARGIN away from now."""
    res = api(page, "/api/projectsByStateByQuery?state=active&page=1&limit=1000&order=&search=")
    rows = (res.get("json") or {}).get("projects") or []
    now = datetime.now(UTC)
    picked, lagging = {}, []
    for p in rows:
        end, init, conf = _dt(p.get("endDate")), _dt(p.get("initialEndDate")), bool(p.get("confirmedEndDate"))
        if not end:
            continue
        if conf and end < now - MARGIN:
            case = "confirmed_past"
        elif conf and end > now + MARGIN:
            case = "confirmed_future"
        elif not conf and init and init < now - MARGIN:
            case = "unconfirmed_initial_past"
            if end < now:
                lagging.append(p)
        elif not conf and init and init > now + MARGIN and end > now + MARGIN:
            case = "unconfirmed_future"
        else:
            continue
        picked.setdefault(case, p)
    return picked, lagging, len(rows)


def search_token(name):
    """A distinctive part of the project name for the board search: the part after the town."""
    part = name.split(", ")[1] if ", " in name else name
    return part.split(" (")[0].strip()


def open_board_cards(page):
    page.evaluate("localStorage.removeItem('kanbanFlexStatus')")
    page.goto(f"{BASE}/projects/kanbanBoard", wait_until="domcontentloaded", timeout=40000)
    page.locator("div.kanbanBoard-block-wrap-content").first.wait_for(state="visible", timeout=60000)


def search_board(page, term):
    with page.expect_response(lambda r: "projectsByStateByQuery" in r.url and "state=active" in r.url,
                              timeout=60000):
        box = page.locator('mat-form-field input[type="text"]').first
        box.click()
        box.fill(term)
        box.press("Enter")
    page.wait_for_timeout(1500)  # let Angular render the answer


def to_list_view(page):
    page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Active")) '
                 '.kanbanBoard-block-wrap-title').first.click()
    page.locator("app-projects-table table").first.wait_for(state="visible", timeout=30000)
    page.wait_for_timeout(1000)


def run(headless=True, record_video=False, keep_video=False):
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    start = datetime.now(UTC)
    meta = {"test_name": test_name, "test_description": test_description, "test_group": test_group,
            "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"),
            "test_case_number": get_test_case_id(__file__)}
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless,
                                    args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}, "timezone_id": "Europe/Zurich"}
        if not headless:
            ctx_opts = {"no_viewport": True, "timezone_id": "Europe/Zurich"}
        context = browser.new_context(**ctx_opts)
        install_overlay_neutralizer(context)
        page = context.new_page()
        try:
            login_retry(page)
            if not H.select_tenant(page, TENANT):
                raise RuntimeError(f"could not select tenant {TENANT}")
            bundle = page.evaluate(
                "()=>[...document.querySelectorAll('script[src]')]"
                ".map(s=>s.src.split('/').pop()).find(n=>n.startsWith('main.'))")
            record_step(results, f"Logged in on {TENANT}, bundle {bundle}", "pass", page)

            picked, lagging, total = pick_fixtures(page)
            record_step(results, f"Read {total} Active {TENANT} projects from the API; cases found: "
                                 f"{sorted(picked)}", "pass")

            for case, (label, want_color, want_weight) in CASES.items():
                proj = picked.get(case)
                if not proj:
                    record_step(results, f"{label}: not exercisable - no Active {TENANT} project in "
                                         f"this case on staging (the test writes no data)", "skip")
                    continue
                pid, name = proj["_id"], proj.get("name") or ""
                facts = (f"endDate={proj.get('endDate', '')[:10]} initialEndDate="
                         f"{(proj.get('initialEndDate') or '')[:10]} confirmed={bool(proj.get('confirmedEndDate'))}")
                open_board_cards(page)
                search_board(page, search_token(name))
                card = page.evaluate(CARD_JS, [pid]).get(pid) or {}
                to_list_view(page)
                row = page.evaluate(TABLE_JS, [pid]).get(pid) or {}
                for surface, got in (("ACTIVE column", card), ("LIST view", row)):
                    if not got.get("dateShown"):
                        record_step(results, f"{surface} / {label}: end date not on screen "
                                             f"({json.dumps(got)}) for {name} [{facts}]", "fail", page)
                        continue
                    ok = got["color"] == want_color and got["fontWeight"] == want_weight
                    record_step(results,
                                f"{surface} / {label}: {got['text']} color={got['color']} "
                                f"weight={got['fontWeight']} (want {want_color} / {want_weight}) "
                                f"- {name} [{facts}]",
                                "pass" if ok else "fail", page)

            # Requirement 3 is a nightly job: only report what one session can see.
            if lagging:
                record_step(results,
                            f"Requirement 3 (informational): {len(lagging)} Active unconfirmed "
                            f"project(s) with a passed initial end date still have a past end date "
                            f"(not moved forward yet): "
                            + ", ".join(f"{p['_id']} end={p.get('endDate', '')[:10]}" for p in lagging[:5]),
                            "skip")
            else:
                record_step(results, "Requirement 3: every Active unconfirmed project with a passed "
                                     "initial end date has an end date that is not in the past", "pass")

        except Exception as exc:  # noqa: BLE001
            record_step(results, f"ERROR: {type(exc).__name__}: {str(exc)[:300]}", "fail", page)
        finally:
            meta["finished_at"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
            write_results(results, meta)
            context.close()
            browser.close()

    for s in results:
        print(f"[{s['status']:4s}] {s['step']}")
    return all(s["status"] in ("pass", "skip") for s in results)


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
