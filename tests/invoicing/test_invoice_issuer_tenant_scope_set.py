"""
Test case: Invoice issuer (Rechnungssteller) list is tenant-scoped (SET)

Regression guard for the bug "Workspace: Billing entity / Invoicer": when editing a quote and
picking the billing entity / contact person (Rechnungssteller / "Invoice Issuer"), the dropdown
listed people from ALL tenants instead of only the current tenant's people. (Reported for every
tenant; dev reports it fixed.)

Verified FIXED 2026-07-17: the field is populated by /api/employeeUsers (86) and
/api/employeeUsersAvailableCompany (107) and EVERY returned person is associated with the current
tenant (companyId == current OR current company in the person's companyIds array). A person whose
PRIMARY companyId is another tenant is fine IFF they are also associated with the current tenant
(multi-company user); a person with NO current-tenant association would be a leak.

This test is READ-ONLY (opens the dropdown, inspects the people-list API responses, saves nothing)
and tenant-agnostic — it captures the current tenant's companyId from the /api/reLogin call, so it
can be pointed at any tenant. PASS = every listed person belongs to the current tenant; FAIL = at
least one pure other-tenant person is listed (the bug).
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

test_name = "Invoice issuer list is tenant-scoped (SET)"
test_description = ("When editing a quote, the Invoice Issuer / Rechnungssteller dropdown must list only "
                    "people belonging to the current tenant. Opens the dropdown, inspects the people-list "
                    "API responses, and asserts every person is associated with the current tenant's "
                    "companyId (no other-tenant people leak in). Read-only.")
test_group = "Invoicing"
test_slug = "invoice_issuer_tenant_scope_set"
TENANT = "SET"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"


def _slug(v):
    v = v.lower(); v = re.sub(r"[^a-z0-9]+", "-", v).strip("-"); return v or "step"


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

    current_company = {"id": None}
    people_responses = []   # Response objects that look like a people list

    def on_request(r):
        if "/api/reLogin" in r.url and r.method == "POST":
            try:
                body = json.loads(r.post_data or "{}")
                if body.get("companyId"):
                    current_company["id"] = body["companyId"]
            except Exception:
                pass

    def looks_like_people(txt):
        try:
            data = json.loads(txt)
        except Exception:
            return None
        if not isinstance(data, list) or not data:
            return None
        first = next((x for x in data if isinstance(x, dict)), None)
        if not first or "companyIds" not in first or not any(k in first for k in ("realName", "username", "email")):
            return None
        return data

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()
        page.on("request", on_request)
        page.on("response", lambda r: people_responses.append(r) if "/api/" in r.url and r.request.method == "GET" else None)

        try:
            # login
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=20000)
            page.wait_for_timeout(2500)
            # select tenant (captures companyId via /api/reLogin)
            page.locator("xpath=/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div").click()
            page.wait_for_timeout(1000)
            page.locator(f'mat-option:has-text("{TENANT}")').first.click()
            page.wait_for_timeout(2500)
            record_step(results, f"Logged in + selected {TENANT} (companyId={current_company['id']})", "pass", page)

            # open a project in edit mode (any project — the issuer list is tenant-wide, not project-specific)
            page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first.click()
            page.locator('div.kanbanBoard-block-wrap-content').first.wait_for(state="visible", timeout=25000)
            page.wait_for_timeout(1200)
            for ab in page.locator('button:has-text("All")').all():
                try: ab.click(); page.wait_for_timeout(120)
                except Exception: pass
            page.wait_for_timeout(600)
            card = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Offered")) b.titleTextFont').first
            if card.count() == 0:
                card = page.locator('b.titleTextFont').first
            card.wait_for(state="visible", timeout=15000)
            card.scroll_into_view_if_needed(); page.wait_for_timeout(300)
            card.click(); page.wait_for_timeout(3000)
            ov = page.locator('a[mat-tab-link]:has-text("Overview")').first
            if ov.count():
                ov.click(); page.wait_for_timeout(1500)
            page.locator('button:has(mat-icon:has-text("edit"))').first.click()
            page.wait_for_timeout(2500)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
            record_step(results, "Opened an existing project in edit mode", "pass", page)

            # open the Invoice Issuer dropdown -> triggers the people fetch
            field = page.locator('input[aria-label="Project invoice issuer"], '
                                 'input[aria-label*="invoice issuer" i], input[aria-label*="Rechnungssteller" i]').first
            field.wait_for(state="visible", timeout=10000)
            field.scroll_into_view_if_needed(); page.wait_for_timeout(400)
            field.click(); page.wait_for_timeout(2500)
            opts = [o.strip() for o in page.locator('div.cdk-overlay-pane mat-option').all_text_contents()]
            record_step(results, f"Opened Invoice Issuer dropdown ({len(opts)} options shown)", "pass", page)

            # collect the people-list API responses
            people_lists = []
            for r in people_responses:
                try:
                    txt = r.text()
                except Exception:
                    continue
                data = looks_like_people(txt)
                if data is not None:
                    people_lists.append((r.url.split("?")[0], data))

            if not current_company["id"]:
                record_step(results, "Could not capture current tenant companyId from /api/reLogin", "fail", page)
                write_results(results, meta); browser.close(); return
            if not people_lists:
                record_step(results, "Could not capture the invoice-issuer people-list API response", "fail", page)
                write_results(results, meta); browser.close(); return

            cid = current_company["id"]

            def associated(x):
                pc = x.get("companyId")
                if isinstance(pc, dict): pc = pc.get("_id") or pc.get("id")
                cids = x.get("companyIds") or []
                cids = [(c.get("_id") if isinstance(c, dict) else c) for c in cids] if isinstance(cids, list) else []
                return (str(pc) == cid) or (cid in [str(c) for c in cids])

            def nm(x):
                return x.get("realName") or x.get("username") or x.get("email") or x.get("_id")

            total = 0
            all_leaks = []
            per_endpoint = []
            for url, data in people_lists:
                leaks = [nm(x) for x in data if isinstance(x, dict) and not associated(x)]
                per_endpoint.append(f"{url.rsplit('/',1)[-1]}: {len(data)} people, {len(leaks)} not-in-tenant")
                total += len(data)
                all_leaks += leaks
            record_step(results, f"Inspected issuer people lists — {per_endpoint}", "pass", page)

            # close the edit without saving (non-destructive)
            try:
                page.keyboard.press("Escape"); page.wait_for_timeout(400)
            except Exception:
                pass

            if not all_leaks:
                record_step(results, f"PASS - Invoice Issuer list is tenant-scoped: all {total} listed people "
                            f"(across {len(people_lists)} endpoints) belong to the current tenant "
                            f"(companyId {cid}). No other-tenant people leak in.", "pass", page)
            else:
                record_step(results, f"REGRESSION - Invoice Issuer list leaks other tenants: "
                            f"{len(all_leaks)} listed people are NOT associated with the current tenant "
                            f"({cid}). Examples: {all_leaks[:15]}", "fail", page)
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
    ap = argparse.ArgumentParser(description="Invoice issuer tenant-scope test (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
