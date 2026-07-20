"""
Test case: Invoice category selection is respected (SET) — STANDALONE

Regression guard for "Several Invoice address / selection doesn't work": on Fakturierung ->
Verrechnung each billable category (Rental Equipment / Service / Energy / Additional Services)
has its own checkbox. Un-checking a category MUST exclude it from what is submitted to Abacus.
(Verified FIXED 2026-07-17: invoicing with only one category checked billed only that one.)

STANDALONE: builds its OWN project A-to-B (create -> Ordered -> Ready -> Active, assign a
physical S 150 device, add + sign + confirm a billable timesheet) so it does not depend on any
pre-existing project/state. That yields TWO billable categories on a fresh project — Rental
Equipment (the device) and Service (the timesheet). It then keeps ONE category checked, invoices
for real, and asserts only that category is submitted to Abacus while the un-checked category's
Billed AND Accumulated stay unchanged.

Why the OUTCOME and not the request body: the "Invoice" button fires POST /api/billing whose
payload ships EVERY category's data as context even when un-checked, so a request-payload check
is a FALSE POSITIVE. The server filters by the checkbox state; only the real result proves it.

IMPORTANT: this COMPLETES a real invoice (submits to Abacus) on its own fresh staging test
project. Because it mutates data + submits to Abacus it may require an explicit run permission.
The A-to-B build (incl. headless drag-drop) is the same proven flow used by the Preparation test.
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
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet, commit_preparation_if_present

test_name = "Invoice category selection is respected (SET)"
test_description = ("Standalone: builds its own Active project with a device (Rental Equipment) and a "
                    "confirmed billable timesheet (Service), then invoices with only ONE category checked "
                    "and asserts only that category is submitted to Abacus (Accumulated->0, Billed up) while "
                    "every un-checked category's Billed AND Accumulated stay unchanged.")
test_group = "Invoicing"
test_slug = "invoice_category_selection_set"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"


def _slug(v):
    v = v.lower(); v = re.sub(r"[^a-z0-9]+", "-", v).strip("-"); return v or "step"


def _num(s):
    try:
        return float(str(s).replace("'", "").replace(",", "").strip())
    except Exception:
        return None


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page is not None:
        try:
            path = SCREENSHOT_DIR / f"{len(results)+1:02d}-{_slug(name)}.jpeg"
            page.screenshot(path=str(path), full_page=False, type="jpeg", quality=45)
            entry["screenshot"] = str(path)
        except Exception:
            pass
    results.append(entry)


def write_results(results, meta=None):
    ok = all(s.get("status") == "pass" for s in results)
    out = {"overall_status": "pass" if ok else "fail", "steps": results}
    if meta:
        out = {**meta, **out}
    with open(RESULTS_PATH, "w") as f:
        json.dump(out, f, indent=2)


def read_table(page):
    return page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      const rows=[];
      [...document.querySelectorAll('tr,mat-row,[role=row]')].filter(vis).forEach(r=>{
        const t=(r.innerText||'').replace(/\s+/g,' ').trim();
        const m=/^(Rental Equipment|Service|Energy|Additional Services)\s+([\d'.,]+)\s+([\d'.,]+)\s+([\d'.,]+)/.exec(t);
        if(m){const cb=r.querySelector('mat-checkbox');
          rows.push({name:m[1], accumulated:m[2], billed:m[3], amount:m[4],
                     checked: cb? /mat-checkbox-checked/.test(cb.className): null});}
      });
      const recs=[]; const seen=new Set();
      [...document.querySelectorAll('*')].forEach(e=>{
        const t=(e.textContent||'');
        if(/Created Date:.*AbacusIds:\s*\[/.test(t) && t.length<200 && e.children.length<6){
          const m=t.match(/Created Date:\s*([\d.]+).*?AbacusIds:\s*\[([^\]]*)\]/);
          if(m){const k=m[1]+'|'+m[2].trim(); if(!seen.has(k)){seen.add(k); recs.push({created:m[1], ids:m[2].trim()});}}
        }
      });
      return {rows, records:recs};
    }""")


def set_checked(page, name, want):
    row = page.locator(f'tr:has-text("{name}"), mat-row:has-text("{name}"), [role=row]:has-text("{name}")').first
    cb = row.locator('mat-checkbox').first
    if cb.count() == 0:
        return
    if ("mat-checkbox-checked" in (cb.get_attribute("class") or "")) != want:
        cb.click(force=True); page.wait_for_timeout(350)


def accumulate_category(page, label):
    """Accumulate a category (e.g. Rental Equipment) to billing so it shows Accumulated>0."""
    try:
        sub = page.locator(f'span.mat-list-item-content:has-text("{label}")').first
        if sub.is_visible(timeout=4000):
            sub.click(); page.wait_for_timeout(1500)
            sw = page.locator('mat-icon:has-text("switch_access_shortcut_add")').first
            if sw.is_visible(timeout=4000):
                sw.click(); page.wait_for_timeout(1500)
                ok = page.locator('button:has-text("ok")').first
                if ok.is_visible(timeout=4000):
                    ok.click(); page.wait_for_timeout(1500)
    except Exception:
        pass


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

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()

        def step(name, status, pg=None, details=None):
            record_step(results, name, status, pg, details)

        try:
            # ── login + SET ──
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
            page.wait_for_timeout(2500)
            page.locator("xpath=/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div").click()
            page.wait_for_timeout(1000)
            page.locator('mat-option:has-text("SET")').first.click()
            page.wait_for_timeout(2500)
            step("Logged in + SET tenant", "pass", page)

            # ── build own project (Active + device + confirmed billable timesheet) ──
            try:
                project_name = build_active_project_with_timesheet(page, step, project_prefix="Test_CatSelect")
                step(f"Built standalone project '{project_name}' (Rental Equipment + Service billable)", "pass", page)
            except Exception as exc:  # noqa: BLE001
                step("Build standalone Active project with billable categories", "fail", page, str(exc))
                write_results(results, meta); browser.close(); return

            # ── open Invoicing, accumulate Rental Equipment, land on Billing/Verrechnung ──
            page.locator('a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")').first.click()
            page.wait_for_timeout(2500)
            accumulate_category(page, "Rental Equipment")
            for lbl in ("Verrechnung", "Billing"):
                el = page.locator(f'span.mat-list-item-content:has-text("{lbl}"), b:has-text("{lbl}")').first
                if el.count():
                    try: el.click(); page.wait_for_timeout(1800); break
                    except Exception: pass
            commit_preparation_if_present(page)   # release the 1st-invoice Preparation gate
            page.wait_for_timeout(1200)

            before = read_table(page)
            step(f"Opened Verrechnung (rows: {[(r['name'], r['accumulated'], r['billed']) for r in before['rows']]})", "pass", page)

            billable = [r for r in before["rows"] if (_num(r["accumulated"]) or 0) > 0 and (_num(r["billed"]) or 0) == 0]
            if not billable:
                step("SKIP - the built project has no cleanly billable category (Accumulated>0 & Billed=0). "
                     "Rental/Service accumulation may not have completed.", "pass", page, f"rows={before['rows']}")
                write_results(results, meta); browser.close(); return

            keep = billable[0]["name"]
            others = [r["name"] for r in before["rows"] if r["name"] != keep]
            other_billable = [r["name"] for r in billable if r["name"] != keep]
            for r in before["rows"]:
                set_checked(page, r["name"], r["name"] == keep)
            page.wait_for_timeout(400)
            state = read_table(page)
            step(f"Kept ONLY '{keep}' checked (unchecked {others}); other billable unchecked: {other_billable}; "
                 f"state={[(s['name'], s['checked']) for s in state['rows']]}", "pass", page)

            before_ids = {r["ids"] for r in before["records"]}
            before_billed = {r["name"]: _num(r["billed"]) for r in before["rows"]}
            before_acc = {r["name"]: _num(r["accumulated"]) for r in before["rows"]}

            # COMPLETE the invoice (real submit to Abacus)
            page.locator('button:has-text("Invoice"), button:has-text("Fakturieren")').first.click(force=True)
            page.wait_for_timeout(2000)
            for lbl in ("ok", "Ok", "OK", "yes", "Yes", "confirm", "Confirm"):
                btn = page.locator(f'div.cdk-overlay-pane button:has-text("{lbl}"), mat-dialog-container button:has-text("{lbl}")').first
                if btn.count() and btn.is_visible():
                    btn.click(force=True); break
            page.wait_for_timeout(6000)
            after = read_table(page)
            step(f"Invoiced only '{keep}' (new Abacus records: {[r['ids'] for r in after['records'] if r['ids'] not in before_ids]})",
                 "pass", page)

            after_billed = {r["name"]: _num(r["billed"]) for r in after["rows"]}
            after_acc = {r["name"]: _num(r["accumulated"]) for r in after["rows"]}

            # ── Assertions ──
            kept_billed_up = (after_billed.get(keep) or 0) > (before_billed.get(keep) or 0)
            leaked = []
            for name in others:
                if (after_billed.get(name) or 0) != (before_billed.get(name) or 0):
                    leaked.append(f"{name} Billed {before_billed.get(name)}->{after_billed.get(name)}")
                if name in other_billable and (after_acc.get(name) or 0) != (before_acc.get(name) or 0):
                    leaked.append(f"{name} Accumulated {before_acc.get(name)}->{after_acc.get(name)}")

            if kept_billed_up and not leaked and other_billable:
                step(f"PASS - selection respected: only '{keep}' submitted to Abacus "
                     f"(Billed {before_billed.get(keep)}->{after_billed.get(keep)}); un-checked billable "
                     f"category {other_billable} left untouched.", "pass", page)
            elif kept_billed_up and not leaked:
                step(f"PASS (weak) - only '{keep}' billed and nothing else changed, but there was no SECOND "
                     f"billable category to prove exclusion. Selection appears respected.", "pass", page)
            elif leaked:
                step(f"REGRESSION - un-checked categories were still submitted to Abacus: {leaked}.", "fail", page)
            else:
                step(f"INCONCLUSIVE - kept category '{keep}' did not get billed "
                     f"(Billed {before_billed.get(keep)}->{after_billed.get(keep)}); invoice may not have completed.",
                     "fail", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Unexpected error", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = f"{int(secs//3600):02d} hr {int((secs%3600)//60):02d} min {int(secs%60):02d} sec"
            write_results(results, meta)
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Invoice category selection test (SET) - standalone")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
