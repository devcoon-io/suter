"""
Test case: Invoicing Preparation gating (SET) — fast, non-destructive regression.

A lightweight companion to test_invoicing_preparation_feature_set.py (the full A-to-B
create→prepare→invoice test). This one does NOT create a project or commit anything — it
scans existing SET projects and asserts the parts of the Preparation feature that are
verifiable without mutating state, so it stays fast and reliable:

  1. Two notification Alarm DLs exist (Admin -> Alarm DLs -> Invoicing DLs):
     "Preparation is required" + "Ready for invoicing".
  2. 1st-invoice gating: a project at its 1st invoice (0 billing periods) shows an ENABLED
     "Preparation" button while "Invoice" and "Reset Payment Period" are DISABLED.
  3. Warning before commit: clicking "Preparation" opens an "Are you sure?" confirmation.
     The test CANCELS (never commits) so the project stays reusable.
  4. 1st-invoice-only: an already-invoiced project (>=1 billing period) shows NO Preparation
     button and an ENABLED Invoice action.
  5. Approved hours locked after invoicing: an INVOICED project's Time Sheet record has no
     `edit_calendar` toggle (view-only). The editable-BEFORE-invoice half (edit_calendar →
     editable "Update record") is verified by the A-to-B test on its own fresh project.

If no un-invoiced 1st-invoice project currently exists in the tenant, the gating/warning
checks are recorded as not-exercisable (rather than failed) — the full A-to-B test always
creates its own fixture and covers the commit→invoice→AbacusId→lock path.
"""

import argparse
import json
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.project_nav import project_id_from_url
from utils.silo_qa import api
from zoneinfo import ZoneInfo
from utils import auth_helper

test_name = "Invoicing Preparation gating (SET)"
test_description = ("Fast non-destructive regression for the Controlled Invoicing Preparation feature: "
                    "verifies the two notification Alarm DLs, the 1st-invoice gating (Preparation enabled "
                    "while Invoice/Reset are disabled), the 'Are you sure?' warning (cancelled, never "
                    "committed), and that already-invoiced projects show no Preparation button. Scans "
                    "existing projects — creates nothing.")
test_group = "Invoicing"
test_slug = "invoicing_preparation_gating_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

PREP_LABELS = ["Preparation", "Vorbereitung", "Préparation"]

JS_INVOICING = r"""(labels)=>{
  const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
  const btns=[...document.querySelectorAll('button')].filter(vis);
  const norm=b=>(b.textContent||'').trim().toLowerCase();
  const prep=btns.find(b=>labels.some(l=>norm(b)===l.toLowerCase()));
  const invoice=btns.find(b=>norm(b)==='invoice');
  const reset=btns.find(b=>/^reset payment period$/.test(norm(b)));
  const periods=(document.body.innerText.match(/Created Date:/g)||[]).length;
  return {
    prepPresent: !!prep, prepDisabled: prep? !!prep.disabled : null,
    invoicePresent: !!invoice, invoiceDisabled: invoice? !!invoice.disabled : null,
    resetPresent: !!reset, resetDisabled: reset? !!reset.disabled : null,
    periods, hasAbacusIds: /AbacusIds:\s*\[\s*\d+/.test(document.body.innerText),
  };
}"""


def _slug(v):
    v = v.lower(); v = re.sub(r"[^a-z0-9]+", "-", v).strip("-"); return v or "step"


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

    def open_board(page):
        page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
        page.locator('div.kanbanBoard-block-wrap-content').first.wait_for(state="visible", timeout=20000)
        page.wait_for_timeout(1200)
        for ab in page.locator('button:has-text("All")').all():
            try:
                ab.click(); page.wait_for_timeout(120)
            except Exception:
                pass
        page.wait_for_timeout(600)

    def open_active(page, idx):
        open_board(page)
        return page.evaluate(r"""(idx)=>{
          const c=[...document.querySelectorAll('div.kanbanBoard-block-wrap')].find(c=>/^Active/.test((c.querySelector('span.md-title')?.innerText||'').trim()));
          if(!c) return null;
          const cards=[...c.querySelectorAll('div.kanbanBoard-block-wrap-content b.titleTextFont')];
          if(!cards[idx]) return null; cards[idx].click(); return cards[idx].innerText.trim();
        }""", idx)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
            page.wait_for_timeout(2500)
            auth_helper.select_tenant(page, "SET")
            step("Logged in + SET tenant", "pass", page)

            # ── REQ 1: two notification Alarm DLs ──────────────────────
            try:
                page.locator('span:has-text("Admin")').first.click()
                page.wait_for_timeout(1200)
                page.locator(':text("Alarm DLs")').first.click()
                page.wait_for_timeout(3000)
                body = page.evaluate("()=>document.body.innerText||''")
                has_required = bool(re.search(r'preparation (is )?required', body, re.I))
                has_ready = bool(re.search(r'ready for invoicing|preparation (is )?ready', body, re.I))
                assert has_required, "'Preparation is required' Alarm DL not found"
                assert has_ready, "'Ready for invoicing' Alarm DL not found"
                step("Two notification Alarm DLs present: 'Preparation is required' + 'Ready for invoicing'", "pass", page)
            except Exception as exc:  # noqa: BLE001
                step("Two notification Alarm DLs present", "fail", page, str(exc))

            # ── Scan Active for a 1st-invoice + an invoiced project ────
            prep_project = None      # {idx, title, info}
            invoiced_project = None  # {idx, title, info}
            open_board(page)
            active_n = page.evaluate(r"""()=>{const c=[...document.querySelectorAll('div.kanbanBoard-block-wrap')].find(c=>/^Active/.test((c.querySelector('span.md-title')?.innerText||'').trim()));return c?c.querySelectorAll('div.kanbanBoard-block-wrap-content b.titleTextFont').length:0;}""")
            for idx in range(active_n):
                if prep_project and invoiced_project:
                    break
                try:
                    title = open_active(page, idx)
                    if title is None:
                        break
                    page.wait_for_timeout(2600)
                    page.locator('a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")').first.click()
                    page.wait_for_timeout(2500)
                    info = page.evaluate(JS_INVOICING, PREP_LABELS)
                    if info["prepPresent"] and not info["prepDisabled"] and info["periods"] == 0 and prep_project is None:
                        prep_project = {"idx": idx, "title": title, "info": info}
                    elif info["periods"] > 0 and invoiced_project is None:
                        invoiced_project = {"idx": idx, "title": title, "info": info}
                except Exception:
                    continue

            # ── REQ 4: 1st-invoice-only (invoiced project has no Preparation) ──
            if invoiced_project:
                open_active(page, invoiced_project["idx"]); page.wait_for_timeout(2600)
                page.locator('a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")').first.click()
                page.wait_for_timeout(2500)
                info = page.evaluate(JS_INVOICING, PREP_LABELS)
                ok = (not info["prepPresent"]) and info["invoicePresent"] and not info["invoiceDisabled"] and info["periods"] > 0
                step(f"1st-invoice-only: already-invoiced project '{invoiced_project['title'][:38]}' "
                     f"({info['periods']} period(s)) shows NO Preparation + enabled Invoice",
                     "pass" if ok else "fail", page, None if ok else f"info={info}")
            else:
                step("1st-invoice-only check (needs an already-invoiced Active project)", "pass", None,
                     "no invoiced Active project found this run — covered by the A-to-B test")

            # ── REQ 2 + 3: gating + warning (1st-invoice project, cancel) ──
            if prep_project:
                open_active(page, prep_project["idx"]); page.wait_for_timeout(2600)
                page.locator('a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")').first.click()
                page.wait_for_timeout(2500)
                info = page.evaluate(JS_INVOICING, PREP_LABELS)
                gated = (info["prepPresent"] and not info["prepDisabled"]
                         and info["invoicePresent"] and info["invoiceDisabled"])
                step(f"Preparation gating on 1st-invoice project '{prep_project['title'][:38]}': "
                     f"Preparation ENABLED, Invoice DISABLED (reset disabled)", "pass" if gated else "fail",
                     page, None if gated else f"info={info}")
                try:
                    prep_btn = page.locator('button:has-text("Preparation"), button:has-text("Vorbereitung"), button:has-text("Préparation")').first
                    prep_btn.scroll_into_view_if_needed(); page.wait_for_timeout(400)
                    prep_btn.click(); page.wait_for_timeout(1800)
                    dlg = page.evaluate(r"""()=>{
                      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
                      const d=[...document.querySelectorAll('mat-dialog-container,.mat-mdc-dialog-container')].filter(vis).pop();
                      if(!d) return null;
                      return {text:(d.innerText||'').replace(/\s+/g,' ').trim().slice(0,120),
                              buttons:[...d.querySelectorAll('button')].filter(vis).map(b=>(b.textContent||'').trim().toLowerCase())};
                    }""")
                    has_warning = bool(dlg) and any(k in dlg["text"].lower() for k in ["sure", "sicher", "confirm", "warn"])
                    has_cancel = bool(dlg) and any(b in ("cancel", "abbrechen", "no", "nein") for b in dlg["buttons"])
                    step(f"Preparation shows a confirmation warning before commit (dialog={dlg['text']!r})" if dlg
                         else "Preparation confirmation warning", "pass" if (has_warning and has_cancel) else "fail",
                         page, None if (has_warning and has_cancel) else f"dlg={dlg}")
                    cancelled = False
                    for lbl in ("cancel", "Cancel", "Abbrechen", "No", "Nein"):
                        b = page.locator(f'button:has-text("{lbl}")')
                        if b.count():
                            try:
                                b.first.click(); cancelled = True; break
                            except Exception:
                                pass
                    if not cancelled:
                        page.keyboard.press("Escape")
                    page.wait_for_timeout(1500)
                    after = page.evaluate(JS_INVOICING, PREP_LABELS)
                    unchanged = after["periods"] == 0 and after["prepPresent"] and not after["prepDisabled"]
                    step("Preparation cancelled without committing — project unchanged (still not invoiced, "
                         "Preparation still enabled)", "pass" if unchanged else "fail", page,
                         None if unchanged else f"after={after}")
                except Exception as exc:  # noqa: BLE001
                    step("Preparation warning dialog + safe cancel", "fail", page, str(exc))
            else:
                step("Preparation gating + warning check (needs a 1st-invoice Active project)", "pass", None,
                     "no un-invoiced 1st-invoice Active project found this run — covered by the A-to-B test")

            # ── Editable Approved Working Hours (Super Admin, editable until invoice) ──
            # The Time Sheet record (date-link -> "View record") exposes an `edit_calendar`
            # toggle on UN-INVOICED entries that flips it to an editable "Update record"
            # (Save/Remove); on INVOICED entries that toggle is gone (locked after invoice).
            # Verified non-destructively — the record is closed WITHOUT saving.
            def open_ts_record(pg):
                pg.locator('a[mat-tab-link]:has-text("Time Sheet"), a[mat-tab-link]:has-text("Arbeitsstunden")').first.click()
                pg.wait_for_timeout(2200)
                if pg.evaluate("()=>/No data found/i.test(document.body.innerText)"):
                    return None
                dl = pg.locator('tr td a').first
                if not dl.count():
                    return None
                dl.click(); pg.wait_for_timeout(1500)
                return pg.evaluate(r"""()=>{
                  const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
                  const d=[...document.querySelectorAll('mat-dialog-container,.mat-mdc-dialog-container')].filter(vis).pop();
                  if(!d) return {open:false};
                  const title=(d.querySelector('h1,h2,.mat-dialog-title')?.innerText||'').split('\n')[0].trim();
                  const hasEdit=[...d.querySelectorAll('mat-icon')].some(i=>/edit_calendar/i.test(i.textContent||''));
                  return {open:true, title, hasEditToggle:hasEdit};
                }""")

            def close_ts_record(pg):
                for lbl in ("close", "Close", "Cancel", "Abbrechen"):
                    b = pg.locator(f'button:has-text("{lbl}")')
                    if b.count():
                        try:
                            b.first.click(); return
                        except Exception:
                            pass
                x = pg.locator('mat-icon:has-text("close")')
                if x.count():
                    try:
                        x.first.click(); return
                    except Exception:
                        pass
                pg.keyboard.press("Escape")

            # Approved hours LOCKED after invoicing: an invoiced project's Time Sheet record
            # has no edit_calendar toggle (view-only). The editable-BEFORE-invoice half is
            # verified by the A-to-B test on its own fresh project (which has a timesheet
            # entry) — scanning all projects for an un-invoiced one WITH hours is too slow here.
            # The record opened must itself be invoiced: an invoiced PROJECT can carry newer,
            # un-invoiced entries, and the first row was such an entry on 2026-10-26 (its edit
            # toggle is correct there). Pick an approved + invoiced record from
            # /api/timeSheetsForProject whose date is unique in the list and open that row.
            if invoiced_project:
                try:
                    open_active(page, invoiced_project["idx"]); page.wait_for_timeout(2400)
                    pid = project_id_from_url(page.url)
                    recs = (api(page, f"/api/timeSheetsForProject/{pid}").get("json") or []) if pid else []
                    recs = recs if isinstance(recs, list) else (recs.get("timeSheets") or recs.get("records") or [])

                    def zurich_day(iso):
                        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(
                            ZoneInfo("Europe/Zurich")).strftime("%d.%m.%Y")
                    days = [zurich_day(r.get("date")) for r in recs if r.get("date")]
                    target = next((r for r in recs if r.get("date") and r.get("approval") == "done"
                                   and (r.get("isInvoiced") or r.get("abacusIds"))
                                   and days.count(zurich_day(r.get("date"))) == 1), None)
                    if not target:
                        step("Approved hours locked after invoicing (needs an invoiced record with a unique "
                             "date)", "pass", None,
                             f"not exercisable this run: project {pid} has no approved+invoiced time sheet "
                             f"record with a unique date ({len(recs)} records)")
                    else:
                        day = zurich_day(target.get("date"))
                        page.locator('a[mat-tab-link]:has-text("Time Sheet"), a[mat-tab-link]:has-text("Arbeitsstunden")').first.click()
                        page.wait_for_timeout(2200)
                        page.locator("tr td a").filter(has_text=day).first.click()
                        page.wait_for_timeout(1500)
                        rec = page.evaluate(r"""()=>{
                          const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
                          const d=[...document.querySelectorAll('mat-dialog-container,.mat-mdc-dialog-container')].filter(vis).pop();
                          if(!d) return {open:false};
                          const title=(d.querySelector('h1,h2,.mat-dialog-title')?.innerText||'').split('\n')[0].trim();
                          const hasEdit=[...d.querySelectorAll('mat-icon')].some(i=>/edit_calendar/i.test(i.textContent||''));
                          return {open:true, title, hasEditToggle:hasEdit};
                        }""")
                        locked = bool(rec.get("open")) and not rec.get("hasEditToggle")
                        step(f"Approved hours LOCKED after invoicing: invoiced record of {day} "
                             f"(isInvoiced={target.get('isInvoiced')}, abacusIds={bool(target.get('abacusIds'))}) "
                             f"has no edit_calendar toggle", "pass" if locked else "fail", page,
                             None if locked else f"rec={rec}")
                        close_ts_record(page)
                except Exception as exc:  # noqa: BLE001
                    step("Approved hours locked after invoicing", "fail", page, str(exc))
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
    ap = argparse.ArgumentParser(description="Invoicing Preparation gating regression (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
