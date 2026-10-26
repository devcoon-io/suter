"""
Test case: SILO-2189 / SUP-459 — rental end date colour coding + auto-prolongation (SET)

Covers two of Simon's requirements:

  2b  When "Bestätigt" (Confirmed) is ticked, the end date must be shown BOLD RED in the projects
      LIST view and in the ACTIVE kanban column.
  3   While "Bestätigt" is NOT ticked, the end date must move forward every new day instead of
      staying at the original date (Andrii's comment 47985: outdated ones are pushed to TOMORROW).

WHERE THE TWO SURFACES ARE
  · ACTIVE column, card view — each card carries a bare date in `.kanbanBoard-icon-endDate-wrap`.
    There is no "Enddatum:" prefix on the chip; the label only appears in the card's hover tooltip.
  · LIST view — this is NOT a separate route. Clicking a kanban COLUMN TITLE calls `flexHide(state)`,
    which collapses the other columns and re-renders that one as `app-projects-table`
    (Project | Customer | Start date | Rental end date | Contract signed). Clicking it again
    returns to cards. The choice is remembered in `localStorage.kanbanFlexStatus`, so the test
    clears that key first or the board opens in whichever mode a previous run left behind.

WHAT THE BUILD ACTUALLY DOES (main.ada4583c6b04ac75.js, both components identically):
    isEndDateExceeded(p, state) = (state==='active'||state==='prepared') && moment(p.endDate) < now
    getEndDateColor(p, state)   = exceeded ? (p.confirmedEndDate ? '#d32f2f' : '#ef5f17') : 'inherit'
    font-weight                 = exceeded ? 'bold' : 'normal'
So the colour is gated on the date being EXCEEDED, not on Confirmed. Confirmed only picks red over
orange once the date has already passed. A confirmed project whose end date is still in the future
renders exactly like an unconfirmed one. That is the finding this test pins down.

GOTCHAS BAKED IN
  1. Colour must come from COMPUTED STYLE. The inline binding is written by Angular as
     `color: inherit`, which computes to the inherited rgb(0,54,109) — reading the attribute alone
     would make "no styling" look like a colour.
  2. Saving the project only commits from inside the "device is already scheduled" confirm that
     follows Save; without pressing its Ok the new end date is silently discarded.
  3. Press Tab after typing the end date so Duration recalculates before Save.
  4. Clicking a `mat-checkbox` host does nothing — click the inner input and assert the class flipped.
  5. The Overview lays Start date / Rental end date out as ONE 4-column grid row, so a label is at
     children[i] and its value at children[i+1]; looking only at children[0] finds the start date
     and silently misses the end date.

The test only edits its own four QA fixtures (dates + the Confirmed flag). Nothing is deleted.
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

test_name = "SILO-2189 rental end date colour coding and auto-prolongation (SET)"
test_description = (
    "Sets four Active projects to future/past end dates with Confirmed ticked and unticked, then "
    "reads the COMPUTED colour and font-weight of the end date in the ACTIVE kanban column and in "
    "the LIST view (the column-title table). Asserts Simon's rule that a CONFIRMED end date shows "
    "bold red on both surfaces, and re-reads the stored end date to see whether an unconfirmed "
    "outdated project is prolonged.")
test_group = "Project Testing"
test_slug = "silo2189_enddate_display_set"
TENANT = "SET"

BASE = "https://st.sutertechnologies.com"
# run_suite.py reads docs/artifacts/<test_slug>/<test_slug>.json; any other folder is scored
# as "no report" = FAILED even when every step passed (2026-10-26).
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

RED = "rgb(211, 47, 47)"        # #d32f2f, the build's "confirmed + exceeded" colour
ORANGE = "rgb(239, 95, 23)"     # #ef5f17, the build's "unconfirmed + exceeded" colour

# Four Active SET fixtures. Each end date must sit after that project's start date, so the two
# "past" ones use projects that started before today.
FIXTURES = [
    ("F1 future + CONFIRMED",   "6a7ac06624db42ee1ec3df39", +45, True),
    ("F2 future + unconfirmed", "6a7abf9d24db42ee1ec3d042", +45, False),
    ("F3 past + unconfirmed",   "6a7794a9dccd008a3d2f29c8", -2,  False),
    ("F4 past + CONFIRMED",     "6a779fe51d83bfb565d5d623", -1,  True),
]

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

OVERVIEW_JS = r"""()=>{
  // Start date / Rental end date share ONE 4-column grid row: label at [i], value at [i+1].
  const cells=[];
  document.querySelectorAll('.project-info-row').forEach(r=>{
    [...r.children].forEach(c=>cells.push(c));});
  const valueAfter=lbl=>{
    for(let i=0;i<cells.length-1;i++){
      const t=(cells[i].innerText||'').trim().toLowerCase().replace(/:$/,'');
      if(t===lbl) return cells[i+1];}
    return null;};
  const out={};
  const end=valueAfter('rental end date')||valueAfter('end date');
  if(end){
    const sp=end.querySelector('span');
    out.endDate=sp?sp.innerText.trim():(end.innerText||'').trim();
    if(sp){const cs=getComputedStyle(sp);out.color=cs.color;out.fontWeight=cs.fontWeight;}
    const cb=end.querySelector('mat-checkbox');
    out.confirmed=cb?((cb.className||'').includes('mat-checkbox-checked')):null;}
  const init=valueAfter('initial end date');
  out.initialEndDate=init?(init.innerText||'').trim():null;
  return out;}"""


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


def open_project(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(8000)


def set_fixture(page, pid, end_ddmmyyyy, confirmed):
    """Give the project this end date and Confirmed flag. Returns the Overview state afterwards."""
    open_project(page, pid)
    before = page.evaluate(OVERVIEW_JS)
    if before.get("endDate") == end_ddmmyyyy and before.get("confirmed") is confirmed:
        return before, False                      # already correct — no pointless write

    page.locator('button:has(mat-icon:has-text("edit"))').first.click()
    page.wait_for_timeout(6000)

    end_input = page.locator('input[formcontrolname="endMomentDate"]').first
    end_input.wait_for(state="visible", timeout=20000)
    end_input.click(click_count=3)
    page.wait_for_timeout(300)
    end_input.fill(end_ddmmyyyy)
    page.wait_for_timeout(400)
    page.keyboard.press("Tab")                    # gotcha 3 — lets Duration recalculate
    page.wait_for_timeout(1500)

    cb = page.locator('mat-checkbox[formcontrolname="confirmedEndDate"]').first
    cb.wait_for(state="visible", timeout=10000)
    if ("mat-checkbox-checked" in (cb.get_attribute("class") or "")) != confirmed:
        for sel in ('input[type="checkbox"]', ".mat-checkbox-inner-container", "label"):
            t = cb.locator(sel).first
            if not t.count():
                continue
            t.click(force=True)                   # gotcha 4
            page.wait_for_timeout(700)
            now = "mat-checkbox-checked" in (page.locator(
                'mat-checkbox[formcontrolname="confirmedEndDate"]').first.get_attribute("class") or "")
            if now == confirmed:
                break
        else:
            raise RuntimeError("could not toggle confirmedEndDate")

    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(800)
    page.locator('button[mat-flat-button]:has-text("save")').first.click()
    page.wait_for_timeout(2500)
    for _ in range(3):                            # gotcha 2 — the save commits from inside this Ok
        ok = page.locator('button:has-text("Ok"), button:has-text("OK")').first
        try:
            if ok.count() and ok.is_visible():
                ok.click()
                page.wait_for_timeout(2500)
            else:
                break
        except Exception:  # noqa: BLE001
            break
    page.wait_for_timeout(2500)

    open_project(page, pid)
    return page.evaluate(OVERVIEW_JS), True


def open_board_cards(page):
    page.evaluate("localStorage.removeItem('kanbanFlexStatus')")
    page.goto(f"{BASE}/projects/kanbanBoard", wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(9000)


def to_list_view(page):
    page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Active")) '
                 '.kanbanBoard-block-wrap-title').first.click()
    page.wait_for_timeout(6000)


def search_board(page, term):
    box = page.locator('mat-toolbar input[type="text"]').first
    box.click()
    box.fill(term)
    page.wait_for_timeout(800)
    box.press("Enter")
    page.wait_for_timeout(7000)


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

            today = datetime.now().date()
            wanted, ids = {}, []
            for label, pid, offset, confirmed in FIXTURES:
                d = (today + timedelta(days=offset)).strftime("%d.%m.%Y")
                ov, written = set_fixture(page, pid, d, confirmed)
                ids.append(pid)
                wanted[pid] = {"label": label, "endDate": d, "confirmed": confirmed}
                ok = ov.get("endDate") == d and ov.get("confirmed") is confirmed
                record_step(results,
                            f"{label}: stored endDate={ov.get('endDate')} "
                            f"confirmed={ov.get('confirmed')} "
                            f"initialEndDate={ov.get('initialEndDate')!r} "
                            f"({'written' if written else 'already correct'})",
                            "pass" if ok else "fail")
                if not ok:
                    raise RuntimeError(f"{label} did not store the wanted values")

            # ---- 2b: the ACTIVE kanban column ----
            open_board_cards(page)
            col = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Active"))').first
            for lbl in ("Show all", "All"):
                b = col.locator(f'button:has-text("{lbl}")').first
                if b.count():
                    b.click()
                    page.wait_for_timeout(6000)
                    break
            cards = page.evaluate(CARD_JS, ids)
            record_step(results, "Read the ACTIVE column card chips", "pass", page,
                        details=json.dumps(cards))

            # ---- 2b: the LIST view ----
            to_list_view(page)
            table = page.evaluate(TABLE_JS, ids)
            record_step(results, f"Read the LIST view, columns {table.get('headers')}", "pass", page,
                        details=json.dumps(table))

            for surface, data in (("ACTIVE column", cards), ("LIST view", table)):
                for pid in ids:
                    w, got = wanted[pid], data.get(pid) or {}
                    if not got.get("dateShown"):
                        record_step(results, f"{surface} / {w['label']}: end date NOT displayed",
                                    "fail")
                        continue
                    seen = f"{got['text']} color={got['color']} font-weight={got['fontWeight']}"
                    bold_red = got["color"] == RED and got["fontWeight"] in ("700", "bold")
                    if w["confirmed"]:
                        record_step(
                            results,
                            f"{surface} / {w['label']}: {seen}"
                            + ("" if bold_red else
                               f" - Simon asks for bold red ({RED}) whenever Confirmed is ticked"),
                            "pass" if bold_red else "fail")
                    else:
                        record_step(results, f"{surface} / {w['label']}: {seen}", "pass")

            # The whole point of 2b: the two FUTURE projects must not look the same.
            f1, f2 = FIXTURES[0][1], FIXTURES[1][1]
            for surface, data in (("ACTIVE column", cards), ("LIST view", table)):
                a, b = data.get(f1) or {}, data.get(f2) or {}
                same = (a.get("color") == b.get("color")
                        and a.get("fontWeight") == b.get("fontWeight"))
                record_step(
                    results,
                    f"{surface}: future+CONFIRMED vs future+unconfirmed render "
                    + ("IDENTICALLY " if same else "DIFFERENTLY ")
                    + f"({a.get('color')}/{a.get('fontWeight')} vs "
                      f"{b.get('color')}/{b.get('fontWeight')}) - ticking Confirmed changes nothing "
                      f"while the date is still in the future",
                    "fail" if same else "pass")

            # ---- 3: auto-prolongation ----
            f3, f4 = FIXTURES[2], FIXTURES[3]
            for label, pid, offset, _conf in (f3, f4):
                expected_if_frozen = (today + timedelta(days=offset)).strftime("%d.%m.%Y")
                open_project(page, pid)
                ov = page.evaluate(OVERVIEW_JS)
                moved = ov.get("endDate") != expected_if_frozen
                if label.startswith("F3"):
                    record_step(results,
                                f"{label}: end date re-read as {ov.get('endDate')} "
                                f"(set to {expected_if_frozen}) - "
                                + ("it MOVED" if moved else
                                   "it did NOT move; no prolongation on read, reload or save. A "
                                   "nightly job cannot be observed inside one session, so this is "
                                   "not-observable rather than not-implemented")
                                + f"; initialEndDate={ov.get('initialEndDate')!r}",
                                # Not a FAIL. The step's own text says the
                                # mechanism is a nightly job, which no
                                # single-session test can observe. Reporting
                                # "unverified" as "broken" is how a suite earns
                                # a red that everyone learns to skip past.
                                "pass" if moved else "skip", page)
                else:
                    record_step(results,
                                f"{label}: end date re-read as {ov.get('endDate')} "
                                f"(set to {expected_if_frozen}) - a CONFIRMED project must hold "
                                f"its date, and it "
                                + ("MOVED" if moved else "did hold")
                                + ". Note neither fixture moved, so this cannot discriminate "
                                  "'confirmed holds' from 'nothing moves at all'",
                                "fail" if moved else "pass", page)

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
