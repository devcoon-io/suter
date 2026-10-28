"""Shared steps for the Abacus transfer tests (SILO-2313, 2311, 2371, 2327).

Source (origin/staging, read 2026-10-28):
- project-overview.component: the refresh button (mat-icon `autorenew`) exists only when the project
  has an abacusId; it is disabled while checkSyncWithAbacus() finds the project's billing/customer/
  owner/insurance address abacusIds equal to GET /api/projectAbacusFindOne?id=<abacusId>, else the
  "ABACUS data is outdated" error snackbar shows and the button is enabled. Clicking it posts
  /api/projectAbacusSynchronizeOne.
- project-edit.component: inline form (app-project-edit), billing address autocomplete
  `input[formcontrolname=billingAddress]`, start date `input[formcontrolname=startMomentDate]`, Save
  calls PUT /api/project; the response carries `abacusStartDateSyncError` when Abacus refused the
  new start date.
- payment-term.component: expansion panel "Payment term: <name>" with a mat-select, on wizard step 2
  and on the project Proposal tab; the tab's Save posts /api/proposalPostByProject (a new version).
"""

from __future__ import annotations

import re

from config.credentials import LOGIN_URL, load_role_credentials
from utils import auth_helper
from utils.helpers import login, wait_for_logged_in
from utils.overlay_helper import install_overlay_neutralizer
from utils.silo_qa import BASE, api

REFRESH = 'button:has(mat-icon:text-is("autorenew"))'
EDIT = 'button:has(mat-icon:text-is("edit"))'
EDIT_FORM = "app-project-edit"
OUTDATED_TEXT = "ABACUS data is outdated"


def j(page, path):
    res = api(page, path)
    if res.get("status") != 200:
        raise RuntimeError(f"GET {path} answered {res.get('status')}: {res.get('text') or res.get('json')}")
    return res.get("json")


def sign_in(s, tenant, role="super_user"):
    """Log in with the role's .env credentials, switch tenant, prove it via /api/company alias."""
    install_overlay_neutralizer(s.context)
    email, password = load_role_credentials(role)
    login(s.page, email, password, login_url=LOGIN_URL)
    wait_for_logged_in(s.page, timeout=30000)
    auth_helper.select_tenant(s.page, tenant)
    alias = (j(s.page, "/api/company") or {}).get("alias")
    if alias != tenant:
        raise RuntimeError(f"/api/company alias is {alias!r} after switching to {tenant}")
    return alias


def customer_by_name(page, name):
    body = j(page, "/api/customersByQuery?page=1&limit=1000") or {}
    hits = [c for c in body.get("customers", []) if (c.get("name") or "").strip() == name]
    if not hits:
        raise RuntimeError(f"customer {name!r} not found in this tenant")
    return hits[0]


def project(page, pid):
    return j(page, f"/api/project?id={pid}")


def abacus_find_one(page, abacus_id, wait_s=0):
    """GET /api/projectAbacusFindOne. Right after Ordered the new Abacus project can answer 500
    "Project fail" for a short while (seen 2026-10-28, fine a minute later); wait_s polls for it."""
    import time
    deadline = time.time() + wait_s
    while True:
        res = api(page, f"/api/projectAbacusFindOne?id={abacus_id}")
        if res.get("status") == 200 or time.time() >= deadline:
            break
        page.wait_for_timeout(3000)
    if res.get("status") != 200:
        raise RuntimeError(f"GET /api/projectAbacusFindOne?id={abacus_id} answered {res.get('status')}: "
                           f"{res.get('text') or res.get('json')}")
    return res.get("json")


def billings(page, pid):
    body = j(page, f"/api/billings?id={pid}")
    return body if isinstance(body, list) else []


def proposals(page, pid):
    body = j(page, f"/api/proposalsByProject?id={pid}")
    return body if isinstance(body, list) else (body.get("proposals") or [] if isinstance(body, dict) else [])


def latest_proposal(page, pid):
    props = proposals(page, pid)
    if not props:
        raise RuntimeError("the project has no offer versions")
    return max(props, key=lambda p: p.get("version") or 0)


def open_overview(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=overview", wait_until="domcontentloaded")
    page.locator(EDIT).first.wait_for(state="visible", timeout=45000)


def refresh_button(page):
    return page.locator(REFRESH).first


def wait_refresh_state(page, enabled, timeout=30000):
    """The button state is set by checkSyncWithAbacus() once projectAbacusFindOne answers."""
    page.wait_for_function(
        """(want) => { const i = [...document.querySelectorAll('button mat-icon')]
                .find(m => m.textContent.trim() === 'autorenew');
            if (!i) return false; const b = i.closest('button');
            return want ? !b.disabled : b.disabled; }""", arg=enabled, timeout=timeout)


def open_edit(page):
    page.locator(EDIT).first.click()
    page.locator(EDIT_FORM).first.wait_for(state="visible", timeout=20000)


def save_edit(page):
    """Save the inline project form; answer the double-booking "Are you sure?" confirm if it shows.
    Returns the JSON body of PUT /api/project."""
    save = page.locator(f"{EDIT_FORM} button").filter(has_text=re.compile(r"^\s*Save\s*$", re.I)).first
    with page.expect_response(lambda r: r.url.rstrip("/").endswith("/api/project") and r.request.method == "PUT",
                              timeout=60000) as resp:
        save.click()
        ok = page.locator('mat-dialog-container button').filter(has_text=re.compile(r"^\s*Ok\s*$", re.I)).first
        try:
            ok.wait_for(state="visible", timeout=4000)
            ok.click()
        except Exception:  # noqa: BLE001
            pass  # no double-booking warning on this project
    if resp.value.status != 200:
        raise RuntimeError(f"PUT /api/project answered {resp.value.status}: {resp.value.text()[:300]}")
    page.locator(EDIT_FORM).first.wait_for(state="hidden", timeout=30000)
    try:
        return resp.value.json()
    except Exception:  # noqa: BLE001
        return {}


def set_billing_address(page, name):
    inp = page.locator(f'{EDIT_FORM} input[formcontrolname="billingAddress"]').first
    inp.click(click_count=3)
    inp.fill(name.strip("'"))
    opt = page.locator(".mat-autocomplete-panel mat-option").filter(has_text=name.strip("'")).first
    opt.wait_for(state="visible", timeout=15000)
    opt.click()


def set_start_date(page, ddmmyyyy):
    inp = page.locator(f'{EDIT_FORM} input[formcontrolname="startMomentDate"]').first
    inp.click(click_count=3)
    inp.fill(ddmmyyyy)
    inp.press("Tab")


def click_refresh(page):
    """Click the Overview refresh; returns (status, body text) of POST /api/projectAbacusSynchronizeOne."""
    with page.expect_response(lambda r: "/api/projectAbacusSynchronizeOne" in r.url, timeout=90000) as resp:
        refresh_button(page).click()
    return resp.value.status, resp.value.text()


def snackbar_text(page, contains, timeout=15000):
    loc = page.locator("simple-snack-bar, snack-bar-container, .mat-snack-bar-container").filter(has_text=contains).first
    loc.wait_for(state="visible", timeout=timeout)
    return " ".join(loc.inner_text().split())


def iso_day(value):
    """'2026-10-03T22:00:00.000Z' -> the Zurich calendar day as 'YYYY-MM-DD'."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    if not value:
        return None
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt.astimezone(ZoneInfo("Europe/Zurich")).strftime("%Y-%m-%d")


def builder_step(s):
    """Adapter: the project builder calls step(name, status, page=None, details=None)."""
    return lambda name, status, page=None, details=None: s.step(name, status, details=details, page=page)


def pick_payment_term(page, name, scope="body"):
    """Open the "Payment term: <current>" panel (app-payment-term) under scope and pick the exact term."""
    panel = page.locator(f"{scope} app-payment-term mat-expansion-panel").first
    panel.scroll_into_view_if_needed()
    header = panel.locator("mat-expansion-panel-header").first
    if (header.get_attribute("aria-expanded") or "") != "true":
        header.click()
    sel = panel.locator("mat-select").first
    sel.wait_for(state="visible", timeout=10000)
    sel.click()
    opts = page.locator(".mat-select-panel mat-option")
    opts.first.wait_for(state="visible", timeout=10000)
    opt = opts.filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$")).first
    opt.click()
    page.locator(".mat-select-panel").first.wait_for(state="detached", timeout=10000)
    page.wait_for_function(
        """([scope, want]) => { const t = document.querySelector(scope + ' app-payment-term mat-panel-title');
            return t && t.textContent.trim().endsWith(want); }""", arg=[scope, name], timeout=10000)


def open_proposal_tab(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal", wait_until="domcontentloaded")
    page.locator("app-project-proposal app-payment-term mat-panel-title").first.wait_for(state="visible", timeout=45000)


def save_proposal(page):
    """Proposal tab Save (createProposalByProject); returns the POST /api/proposalPostByProject JSON."""
    save = page.locator("app-project-proposal button[mat-raised-button]").filter(
        has_text=re.compile(r"^\s*Save\s*$", re.I)).first
    save.scroll_into_view_if_needed()
    with page.expect_response(lambda r: "/api/proposalPostByProject" in r.url and r.request.method == "POST",
                              timeout=60000) as resp:
        save.click()
    if resp.value.status != 200:
        raise RuntimeError(f"POST /api/proposalPostByProject answered {resp.value.status}: {resp.value.text()[:300]}")
    return resp.value.json()


def open_billing(page, pid):
    """Project -> Invoicing tab -> Billing (the invoice view)."""
    open_overview(page, pid)
    page.locator('a[mat-tab-link]:has-text("Invoicing")').first.click()
    billing = page.get_by_text("Billing", exact=True).first
    billing.wait_for(state="visible", timeout=30000)
    billing.click()
    page.locator('button[mat-raised-button][color="primary"]:has-text("invoice")').first.wait_for(
        state="visible", timeout=30000)


def invoice_once(page):
    """Release the first-invoice Preparation gate if needed, click invoice, Ok.
    Returns (status, json or None, text) of POST /api/billing."""
    from tests.invoicing._prep_flow_helpers import commit_preparation_if_present
    btn = page.locator('button[mat-raised-button][color="primary"]:has-text("invoice")').first
    if btn.is_disabled():
        commit_preparation_if_present(page)
        page.wait_for_function(
            """() => { const b = [...document.querySelectorAll('button[mat-raised-button][color=primary]')]
                .find(x => /invoice/i.test(x.textContent)); return b && !b.disabled; }""", timeout=30000)
    btn.scroll_into_view_if_needed()
    with page.expect_response(lambda r: r.url.split("?")[0].rstrip("/").endswith("/api/billing")
                              and r.request.method == "POST", timeout=180000) as resp:
        btn.click()
        ok = page.locator('mat-dialog-container button').filter(has_text=re.compile(r"^\s*ok\s*$", re.I)).first
        ok.wait_for(state="visible", timeout=10000)
        ok.click()
    r = resp.value
    text = r.text()
    try:
        body = r.json()
    except Exception:  # noqa: BLE001
        body = None
    return r.status, body, text
