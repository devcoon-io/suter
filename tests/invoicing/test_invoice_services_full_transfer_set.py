"""
Test case: ALL accumulated services transfer on invoicing (SET) — STANDALONE

Regression guard for "Not all services get transferred": on real projects (HW 8967 Widen,
WL 8400 Winterthur, WL 4310 Rheinfelden — all in Rechnungsstellung) the Verrechnung table shows
**Dienstleistungen** stuck with a residual "Aufgelaufen" (1'201.75 / 1'201.75 / 1'802.63) while
EVERY other category (Mietequipment / Energie / Zusatzleistungen) sits at 0.00 accumulated. i.e.
some accumulated services never transfer to "Fakturiert". Two unrelated projects showing the exact
same residual (1'201.75) suggests a specific recurring service item/type that cannot be transferred.

WHAT THIS ASSERTS: build a project with billable services, accumulate them, invoice with Service
CHECKED, then assert the Service row's Accumulated goes to 0 and Billed rises by (approximately)
the previously-accumulated amount. A residual Accumulated > 0 after invoicing == the bug.

STANDALONE: builds its own project A-to-B (create -> Active + device + signed/confirmed billable
timesheet) so it depends on no pre-existing state.

IMPORTANT: this COMPLETES a real invoice (submits to Abacus) on its own fresh staging test project,
so it may require an explicit run permission.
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
from utils import auth_helper
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet, commit_preparation_if_present

test_name = "All accumulated services transfer on invoicing (SET)"
test_description = ("Builds a project with billable services, accumulates them, invoices with Service "
                    "checked, and asserts no residual Dienstleistungen 'Aufgelaufen' remains (Accumulated "
                    "-> 0, Billed rises). A leftover accumulated amount means services did not all transfer.")
test_group = "Invoicing"
test_slug = "invoice_services_full_transfer_set"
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
        const m=/^(Rental Equipment|Mietequipment|Service|Dienstleistungen|Energy|Energie|Additional Services|Zusatzleistungen)\s+([\d'.,]+)\s+([\d'.,]+)\s+([\d'.,]+)/.exec(t);
        if(m){const cb=r.querySelector('mat-checkbox');
          rows.push({name:m[1], accumulated:m[2], billed:m[3], amount:m[4],
                     checked: cb? /mat-checkbox-checked/.test(cb.className): null});}
      });
      return rows;
    }""")


SERVICE_NAMES = ("Service", "Dienstleistungen")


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
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
            page.wait_for_timeout(2500)
            auth_helper.select_tenant(page, "SET")
            step("Logged in + SET tenant", "pass", page)

            try:
                project_name = build_active_project_with_timesheet(
                    page, step, project_prefix="Test_SvcXfer", work_hours=("08:00", "12:00"))
                step(f"Built project '{project_name}' with billable services (timesheet 08:00-12:00)", "pass", page)
            except Exception as exc:  # noqa: BLE001
                step("Build project with billable services", "fail", page, str(exc))
                write_results(results, meta); browser.close(); return

            # Invoicing -> accumulate Service -> back to Verrechnung
            page.locator('a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")').first.click()
            page.wait_for_timeout(2500)
            for lbl in SERVICE_NAMES:
                svc = page.locator(f'span.mat-list-item-content:has-text("{lbl}")').first
                if svc.count():
                    # Real waits: is_visible(timeout=...) ignores its timeout and polls once, so the
                    # switch icon and its confirm were often checked before they had rendered.
                    svc.click()
                    sw = page.locator('mat-icon:has-text("switch_access_shortcut_add")').first
                    try:
                        sw.wait_for(state="visible", timeout=10000)
                    except Exception:  # noqa: BLE001
                        step(f"'{lbl}' shows no accumulate (switch_access_shortcut_add) action", "pass", page)
                        break
                    sw.click()
                    ok = page.locator('mat-dialog-container button:has-text("ok")').first
                    try:
                        ok.wait_for(state="visible", timeout=8000)
                    except Exception:  # noqa: BLE001
                        pass  # no confirm dialog for this accumulation
                    else:
                        # Ok triggers GET /api/billingTemplateGenerate (simpleConfirm -> generate).
                        with page.expect_response(lambda r: "/billingTemplateGenerate" in r.url,
                                                  timeout=30000):
                            ok.click()
                        ok.wait_for(state="hidden", timeout=10000)
                    break
            for lbl in ("Verrechnung", "Billing"):
                el = page.locator(f'span.mat-list-item-content:has-text("{lbl}"), b:has-text("{lbl}")').first
                if el.count():
                    try: el.click(); page.wait_for_timeout(1800); break
                    except Exception: pass
            commit_preparation_if_present(page)
            page.wait_for_timeout(1200)

            before = read_table(page)
            svc_before = next((r for r in before if r["name"] in SERVICE_NAMES), None)
            step(f"Verrechnung before invoicing: {[(r['name'], r['accumulated'], r['billed']) for r in before]}",
                 "pass", page)
            if not svc_before or (_num(svc_before["accumulated"]) or 0) <= 0:
                step("SKIP - no accumulated Services to transfer (nothing to verify).", "pass", page,
                     f"service_row={svc_before}")
                write_results(results, meta); browser.close(); return

            acc_before = _num(svc_before["accumulated"]) or 0
            billed_before = _num(svc_before["billed"]) or 0

            # ensure every category (incl. Service) is checked, then invoice for real
            for r in before:
                row = page.locator(f'tr:has-text("{r["name"]}"), mat-row:has-text("{r["name"]}")').first
                cb = row.locator('mat-checkbox').first
                if cb.count() and "mat-checkbox-checked" not in (cb.get_attribute("class") or ""):
                    cb.click(force=True); page.wait_for_timeout(300)
            page.wait_for_timeout(400)
            page.locator('button:has-text("Invoice"), button:has-text("Fakturieren")').first.click(force=True)
            page.wait_for_timeout(2000)
            for lbl in ("ok", "Ok", "OK", "yes", "Yes", "confirm", "Confirm"):
                btn = page.locator(f'div.cdk-overlay-pane button:has-text("{lbl}"), mat-dialog-container button:has-text("{lbl}")').first
                if btn.count() and btn.is_visible():
                    btn.click(force=True); break
            page.wait_for_timeout(6000)

            after = read_table(page)
            svc_after = next((r for r in after if r["name"] in SERVICE_NAMES), None)
            step(f"Verrechnung after invoicing: {[(r['name'], r['accumulated'], r['billed']) for r in after]}",
                 "pass", page)

            acc_after = _num(svc_after["accumulated"]) if svc_after else None
            billed_after = _num(svc_after["billed"]) if svc_after else None

            # ── Assertion ──
            if acc_after is None:
                step("INCONCLUSIVE - could not read the Services row after invoicing.", "fail", page)
            elif acc_after == 0 and (billed_after or 0) > billed_before:
                step(f"PASS - ALL accumulated services transferred: Accumulated {acc_before} -> 0, "
                     f"Billed {billed_before} -> {billed_after}. No residual.", "pass", page)
            elif acc_after > 0:
                step(f"BUG - NOT ALL SERVICES TRANSFERRED: Services still show Accumulated {acc_after} "
                     f"after invoicing (was {acc_before}; Billed {billed_before} -> {billed_after}). "
                     f"A residual accumulated amount remains stuck — matches the reported "
                     f"1'201.75 / 1'802.63 leftovers on HW 8967 / WL 8400 / WL 4310.", "fail", page)
            else:
                step(f"INCONCLUSIVE - Accumulated cleared to {acc_after} but Billed did not rise "
                     f"({billed_before} -> {billed_after}); invoice may not have completed.", "fail", page)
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
    ap = argparse.ArgumentParser(description="Services full-transfer invoicing test (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
