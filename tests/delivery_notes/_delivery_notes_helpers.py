"""Shared steps for the delivery note tests (SILO-2355, 2318, 2332, 2192).

Source (origin/staging, read 2026-10-28):
- api/app/controllers/materialList.js deleteLog: role check first (403 "Your role is not allowed to
  delete a delivery or return."), then the optional ?storage= (400 "Unknown storage." when it is not
  an ObjectId of this tenant's storages), then MaterialList.deleteLog (404, 409 invoiced, STORAGE_REQUIRED).
- api/app/models/materialList.js: each delivered heater/silo row keeps `storage`, captured by
  approveEquipments right before the device's own storage is cleared; deleting the delivery puts the
  device back into that storage and returns approved peripheral quantities to their storage.
- project-material-list.component.html: per row a date link (dd.MM.yyyy), a pdf button
  (mattooltip="pdf"), a delete button aria-label "delete delivery or return" (roles 1, 2, 3, 7;
  disabled when the row is invoiced).
"""

from __future__ import annotations

import io
import re
from datetime import date

from config.credentials import LOGIN_URL, load_role_credentials
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet
from utils import auth_helper
from utils import delivery_flow as D
from utils.delivery_helper import peripherals_with_stock
from utils.helpers import login, logout, wait_for_logged_in
from utils.overlay_helper import install_overlay_neutralizer
from utils.silo_qa import BASE, api

UNKNOWN_STORAGE = "Unknown storage."
NULL_OBJECT_ID = "000000000000000000000000"
ROW_DELETE = 'button[aria-label="delete delivery or return"]'
DEVICE_KINDS = (("heaters", "heater"), ("silos", "silo"))


# ── session ───────────────────────────────────────────────────────────────────

def j(page, path):
    for attempt in (1, 2, 3):
        try:
            res = api(page, path)
            break
        except Exception as exc:  # noqa: BLE001
            # the page was still navigating (fetch aborted / context destroyed); wait and ask again
            if attempt == 3 or not re.search(r"Failed to fetch|context was destroyed|navigat", str(exc)):
                raise
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:  # noqa: BLE001
                pass
    if res.get("status") != 200:
        raise RuntimeError(f"GET {path} answered {res.get('status')}: {res.get('text') or res.get('json')}")
    return res.get("json")


def sign_in(s, tenant, role="super_user", first=True):
    """Log in with the role's .env credentials, switch tenant, prove it via /api/company alias.
    first=False logs the current user out before."""
    if first:
        install_overlay_neutralizer(s.context)
    else:
        # a dialog left open by a failed step would block the logout icon
        for dlg in s.page.locator('mat-dialog-container button[aria-label="close dialog"]').all():
            try:
                dlg.click(timeout=3000)
            except Exception:  # noqa: BLE001
                pass
        if s.page.locator("mat-dialog-container").count():
            s.page.keyboard.press("Escape")
        logout(s.page)
    email, password = load_role_credentials(role)
    login(s.page, email, password, login_url=LOGIN_URL)
    wait_for_logged_in(s.page, timeout=30000)
    alias = (j(s.page, "/api/company") or {}).get("alias")
    if alias != tenant:
        auth_helper.select_tenant(s.page, tenant)
        alias = (j(s.page, "/api/company") or {}).get("alias")
    if alias != tenant:
        raise RuntimeError(f"/api/company alias is {alias!r} after switching to {tenant}")
    return alias


def switch(page, tenant):
    auth_helper.select_tenant(page, tenant)
    alias = (j(page, "/api/company") or {}).get("alias")
    if alias != tenant:
        raise RuntimeError(f"/api/company alias is {alias!r} after switching to {tenant}")


def builder_step(s):
    """Adapter: the project builder calls step(name, status, page=None, details=None)."""
    return lambda name, status, page=None, details=None: s.step(name, status, details=details, page=page)


# ── data ──────────────────────────────────────────────────────────────────────

def build_project(s, prefix, start: date, device_name="S 150", on_step_two=None, tenant=None):
    """Fresh Active Warm Air project (device + silo assigned by the builder). Returns {"id","name"}.

    The builder's state moves sometimes do not land on staging (2026-10-28: once "not (Ordered)", api
    status None, while other forks ran Abacus calls); one retry with a new project, reported as a step."""
    step_two_failed = []

    def step_two(page):
        try:
            on_step_two(page)
        except Exception:
            step_two_failed.append(True)
            raise

    for attempt in (1, 2):
        try:
            return build_active_project_with_timesheet(s.page, builder_step(s), project_prefix=prefix,
                                                       start_date=start, device_name=device_name,
                                                       stop_after="active", tenant=tenant,
                                                       on_step_two=step_two if on_step_two else None,
                                                       return_ids=True)
        except Exception as exc:  # noqa: BLE001
            # no retry for a data gap or for our own step-2 callback failing (no project was made)
            if attempt == 2 or type(exc).__name__ == "TenantDataGap" or step_two_failed:
                raise
            s.step(f"Builder attempt 1 did not reach Active ({str(exc)[:200]}); that project stays on staging, "
                   f"retrying once with a new project", "pass")


def qa_peripheral_stock(page):
    stock = [p for p in peripherals_with_stock(page) if p["description"].startswith("QA-PERI")]
    if not stock:
        raise RuntimeError("no QA-PERI peripheral with free stock in this tenant")
    return stock[0]


def free_stock(page, peripheral_id, storage_id):
    """Free pieces of one peripheral in one storage (same formula as the delivery dialog)."""
    for p in peripherals_with_stock(page):
        if p["peripheral_id"] == peripheral_id and p["storage_id"] == storage_id:
            return p["available"]
    return 0


def _id(value):
    if isinstance(value, dict):
        return value.get("_id")
    return value


def log_devices(log):
    """[(kind, device id, captured storage id)] for the heater and silo rows of a log."""
    out = []
    for field, kind in DEVICE_KINDS:
        for row in log.get(field) or []:
            out.append((kind, _id(row.get(kind)), _id(row.get("storage"))))
    return out


def device(page, kind, device_id):
    return j(page, f"/api/{kind}?id={device_id}") or {}


def device_storage(page, kind, device_id):
    return _id(device(page, kind, device_id).get("storage"))


def storages(page):
    body = j(page, "/api/storages")
    return body if isinstance(body, list) else []


def storage_name(page, storage_id):
    return next((s.get("name") for s in storages(page) if s.get("_id") == storage_id), storage_id)


# ── material list UI ──────────────────────────────────────────────────────────

def row_for_date(page, day):
    """The Material List row whose date link reads dd.MM.yyyy."""
    text = D.ddmmyyyy(day)
    return page.locator("app-project-material-list tr.mat-row").filter(
        has=page.locator("td a", has_text=re.compile(rf"^\s*{re.escape(text)}\s*$"))).first


PDF_RETRIES = []  # (day, console errors) for every PDF click that produced no download the first time


def download_row_pdf(page, day):
    """Click the row's pdf button; returns the PDF bytes.

    The click first loads the project's time sheets (getHoursLogList), then builds the PDF in the
    browser. On 2026-10-28 two clicks out of ~20 produced no download within 90 s; the button is
    clicked a second time then and the console errors seen are kept in PDF_RETRIES for the report."""
    row = row_for_date(page, day)
    row.wait_for(state="visible", timeout=30000)
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:  # noqa: BLE001
        pass
    btn = row.locator('button[mattooltip="pdf"]').first
    errors = []
    listener = lambda m: errors.append(m.text[:300]) if m.type == "error" and "ERR_" not in m.text else None  # noqa: E731
    page.on("console", listener)
    try:
        for attempt in (1, 2):
            try:
                with page.expect_download(timeout=60000 if attempt == 1 else 90000) as dl:
                    btn.click()
                break
            except Exception:  # noqa: BLE001
                if attempt == 2:
                    raise RuntimeError(f"no PDF download after two clicks; console errors: {errors[:5]}")
                PDF_RETRIES.append((D.ddmmyyyy(day), list(errors)))
    finally:
        page.remove_listener("console", listener)
    with open(dl.value.path(), "rb") as fh:
        return fh.read()


def pdf_pages_text(data: bytes):
    from pypdf import PdfReader
    return [(p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages]


def norm(text):
    return " ".join((text or "").split())


def fetch(page, url):
    """GET a same-site file with the browser context (cookies, no token needed)."""
    resp = page.context.request.get(url if url.startswith("http") else f"{BASE}{url}", timeout=60000)
    if resp.status != 200:
        raise RuntimeError(f"GET {url} answered {resp.status}")
    return resp.body()


# ── project overview / offer ──────────────────────────────────────────────────

EDIT = 'button:has(mat-icon:text-is("edit"))'
EDIT_FORM = "app-project-edit"
LANGUAGE_LABEL = {"de": r"German|Deutsch", "en": r"English|Englisch", "fr": r"French|Franz"}


def proposals(page, pid):
    body = j(page, f"/api/proposalsByProject?id={pid}")
    return body if isinstance(body, list) else (body.get("proposals") or [] if isinstance(body, dict) else [])


def offer_language(page, pid):
    props = proposals(page, pid)
    if not props:
        raise RuntimeError("the project has no offer")
    return max(props, key=lambda p: p.get("version") or 0).get("offerLanguage")


def open_overview_edit(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=overview", wait_until="domcontentloaded")
    page.locator(EDIT).first.wait_for(state="visible", timeout=45000)
    page.locator(EDIT).first.click()
    page.locator(EDIT_FORM).first.wait_for(state="visible", timeout=20000)


def save_overview_edit(page):
    """Save the inline project form (answers a double-booking confirm when it shows)."""
    save = page.locator(f"{EDIT_FORM} button").filter(has_text=re.compile(r"^\s*Save\s*$", re.I)).first
    with page.expect_response(lambda r: r.url.rstrip("/").endswith("/api/project") and r.request.method == "PUT",
                              timeout=60000) as resp:
        save.click()
        ok = page.locator("mat-dialog-container button").filter(has_text=re.compile(r"^\s*Ok\s*$", re.I)).first
        try:
            ok.wait_for(state="visible", timeout=4000)
            ok.click()
        except Exception:  # noqa: BLE001
            pass  # no confirm on this project
    if resp.value.status != 200:
        raise RuntimeError(f"PUT /api/project answered {resp.value.status}: {resp.value.text()[:300]}")
    page.locator(EDIT_FORM).first.wait_for(state="hidden", timeout=30000)


def set_offer_language(page, pid, code):
    """Overview edit > Project language, confirm the warning, Save; waits until the offer stores it."""
    current = offer_language(page, pid)
    if current == code:
        return code
    open_overview_edit(page, pid)
    sel = page.locator(f'{EDIT_FORM} mat-select[formcontrolname="offerLanguage"]').first
    # The edit form loads the offer asynchronously and then patches offerLanguage; a choice made
    # before that is overwritten and Save keeps the old language (seen 2026-10-28, EN -> FR).
    # Wait until the select shows the stored language first.
    page.wait_for_function(
        "([sel, re]) => { const e = document.querySelector(sel); return !!e && new RegExp(re, 'i').test(e.innerText); }",
        arg=[f'{EDIT_FORM} mat-select[formcontrolname="offerLanguage"]', LANGUAGE_LABEL[current]], timeout=20000)
    sel.click()
    panel = page.locator(".mat-select-panel").first
    panel.wait_for(state="visible", timeout=10000)
    panel.locator("mat-option").filter(has_text=re.compile(LANGUAGE_LABEL[code], re.I)).first.click()
    ok = page.locator("mat-dialog-container button").filter(has_text=re.compile(r"^\s*Ok\s*$", re.I)).first
    ok.wait_for(state="visible", timeout=10000)
    ok.click()
    ok.wait_for(state="hidden", timeout=10000)
    shown = sel.inner_text()
    if not re.search(LANGUAGE_LABEL[code], shown, re.I):
        raise RuntimeError(f"Project language shows {shown!r} after choosing {code!r} and confirming")
    save_overview_edit(page)
    # the offer itself is updated after PUT /api/project (updateProposal), so poll the stored value
    for _ in range(40):
        got = offer_language(page, pid)
        if got == code:
            return got
        page.wait_for_timeout(500)
    raise RuntimeError(f"offerLanguage after Save is {got!r}, expected {code!r}")


def set_offer_language_retry(page, pid, code):
    """set_offer_language; when the first Save does not reach the offer, try once more.
    Returns (stored language, first-attempt error or None).

    App race (origin/staging project-edit.component.ts ok()): the offer update waits for
    translateService.getTranslation(<new lang>) and is piped through takeUntil(untilDestroy$), while
    PUT /api/project closes the edit form (changeState 'view'). When the project save answers before
    the translation file arrives, the offer update is cancelled and the offer keeps the old language."""
    try:
        return set_offer_language(page, pid, code), None
    except RuntimeError as exc:
        if "offerLanguage after Save" not in str(exc):
            raise
        return set_offer_language(page, pid, code), str(exc)


# ── delivery dialog on a saved row ────────────────────────────────────────────

TRANSPORT = "Transport costs for heating, silo"


def open_row_dialog(page, pid, day):
    """Material List, click the row's date link (view mode); returns the dialog locator."""
    D.open_material_list(page, pid)
    row = row_for_date(page, day)
    row.wait_for(state="visible", timeout=30000)
    row.locator("td a").first.click()
    dialog = page.locator(D.DELIVERY_DIALOG).first
    dialog.wait_for(state="visible", timeout=20000)
    dialog.locator('input[formcontrolname="billingDate"]').first.wait_for(state="visible", timeout=30000)
    return dialog


def start_approved_edit(dialog):
    btn = dialog.locator('button:has(mat-icon:text-is("edit_calendar"))').first
    btn.wait_for(state="visible", timeout=15000)
    btn.click()
    dialog.locator(".mat-dialog-actions button").filter(
        has_text=re.compile(r"^\s*Save\s*$", re.I)).first.wait_for(state="visible", timeout=10000)


def transport_controls_state(dialog):
    """{control: enabled?} for the approved-edit form fields."""
    def enabled(sel):
        loc = dialog.locator(sel).first
        if loc.count() == 0:
            return None
        if loc.get_attribute("disabled") is not None or loc.get_attribute("aria-disabled") == "true":
            return False
        return "mat-checkbox-disabled" not in (loc.get_attribute("class") or "") and \
            "mat-select-disabled" not in (loc.get_attribute("class") or "")
    return {
        "billingDate": enabled('input[formcontrolname="billingDate"]'),
        "staticWork": enabled('mat-select[formcontrolname="staticWork"]'),
        "countToPay": enabled('input[formcontrolname="countToPay"]'),
        "billable": enabled('mat-checkbox[formcontrolname="billable"]'),
    }


def save_approved_edit(page, dialog):
    """Save in approved-edit mode; returns the POST /api/materialListUpdate response status."""
    save = dialog.locator(".mat-dialog-actions button").filter(has_text=re.compile(r"^\s*Save\s*$", re.I)).first
    with page.expect_response(lambda r: "/api/materialListUpdate" in r.url and r.request.method == "POST",
                              timeout=60000) as resp:
        save.click()
    dialog.wait_for(state="hidden", timeout=20000)
    return resp.value.status


def close_dialog(dialog):
    dialog.locator('button[aria-label="close dialog"]').first.click()
    dialog.wait_for(state="hidden", timeout=15000)


def delete_row_ui(page, pid, day):
    """Row delete button + confirm Ok; returns the DELETE response status."""
    D.open_material_list(page, pid)
    row = row_for_date(page, day)
    row.wait_for(state="visible", timeout=30000)
    row.locator(ROW_DELETE).first.click()
    ok = page.locator("mat-dialog-container button").filter(has_text=re.compile(r"^\s*Ok\s*$", re.I)).first
    ok.wait_for(state="visible", timeout=10000)
    with page.expect_response(lambda r: re.search(r"/api/materialList/[0-9a-f]{24}/log", r.url)
                              and r.request.method == "DELETE", timeout=60000) as resp:
        ok.click()
    return resp.value.status


def row_delete_state(page, pid, day):
    """'missing', 'disabled' or 'enabled' for the row's delete button."""
    D.open_material_list(page, pid)
    row = row_for_date(page, day)
    row.wait_for(state="visible", timeout=30000)
    btn = row.locator(ROW_DELETE)
    if btn.count() == 0:
        return "missing"
    return "disabled" if btn.first.is_disabled() else "enabled"


def update_api(page, log_id, **fields):
    """POST /api/materialListUpdate the way the API test does: {_id, sales: [], tools: [], ...fields}."""
    return api(page, "/api/materialListUpdate", "POST", {"_id": log_id, "sales": [], "tools": [], **fields})


# ── invoicing ─────────────────────────────────────────────────────────────────

def billings(page, pid):
    body = j(page, f"/api/billings?id={pid}")
    return body if isinstance(body, list) else []


def _billing_failures(page):
    """Failed billing calculation answers seen since open_invoicing: [(status, path, body)]."""
    return getattr(page, "_dn_billing_failures", [])


def _raise_billing_failure(page, what):
    bad = _billing_failures(page)
    if bad:
        status, path, body = bad[0]
        raise RuntimeError(f"{what}: GET {path} answered {status} {body}")


def open_invoicing(page, pid, side_label):
    failures = []
    page._dn_billing_failures = failures

    def on_response(r):
        if re.search(r"/api/billing(ByProject|Work)\b", r.url) and r.status >= 400:
            try:
                body = r.text()[:300]
            except Exception:  # noqa: BLE001
                body = ""
            failures.append((r.status, r.url.split(".com")[-1][:120], body))
    page.on("response", on_response)
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=overview", wait_until="domcontentloaded")
    tab = page.locator('a[mat-tab-link]:has-text("Invoicing")').first
    tab.wait_for(state="visible", timeout=45000)
    tab.click()
    page.locator("app-project-invoice-common").first.wait_for(state="visible", timeout=30000)
    btn = page.locator("app-project-invoice-common button[mat-list-item]").filter(
        has_text=re.compile(rf"^\s*{re.escape(side_label)}\s*$")).first
    btn.wait_for(state="visible", timeout=15000)
    btn.click()


def invoice_once(page, pid):
    """Invoicing > Billing > Invoice > Ok, once. Waits on POST /api/billing; returns its JSON."""
    from tests.invoicing._prep_flow_helpers import commit_preparation_if_present
    before = len(billings(page, pid))
    open_invoicing(page, pid, "Billing")
    invoice = page.locator('button[mat-raised-button][color="primary"]').filter(
        has_text=re.compile(r"^\s*invoice\s*$", re.I)).first
    invoice.wait_for(state="visible", timeout=30000)
    try:
        page.wait_for_load_state("networkidle", timeout=20000)
    except Exception:  # noqa: BLE001
        pass
    _raise_billing_failure(page, "Invoicing > Billing cannot be calculated, invoice not attempted")
    if invoice.is_disabled():
        # First invoice: "Preparation" has to be committed. Its button renders a moment after the
        # Invoice button (2026-10-28: committing too early did nothing and Invoice stayed disabled).
        prep = page.locator("button").filter(has_text=re.compile(r"^\s*(Preparation|Vorbereitung)\s*$", re.I)).first
        try:
            prep.wait_for(state="visible", timeout=20000)
            page.wait_for_function("(b) => !b.disabled", arg=prep.element_handle(), timeout=20000)
        except Exception:  # noqa: BLE001
            pass
        commit_preparation_if_present(page)
        page.wait_for_function("(b) => !b.disabled", arg=invoice.element_handle(), timeout=45000)
    with page.expect_response(lambda r: r.url.split("?")[0].endswith("/api/billing") and r.request.method == "POST",
                              timeout=180000) as resp:
        invoice.click()
        ok = page.locator("mat-dialog-container button").filter(has_text=re.compile(r"^\s*Ok\s*$", re.I)).first
        try:
            ok.wait_for(state="visible", timeout=8000)
            ok.click()
        except Exception:  # noqa: BLE001
            pass  # no confirm on this tenant
    if resp.value.status != 200:
        raise RuntimeError(f"POST /api/billing answered {resp.value.status}: {resp.value.text()[:400]}")
    for _ in range(30):
        now = billings(page, pid)
        if len(now) > before:
            return now[-1] if now else resp.value.json()
        page.wait_for_timeout(1000)
    raise RuntimeError("POST /api/billing answered 200 but GET /api/billings shows no new billing")


# ── delivery note services (SILO-2192) ────────────────────────────────────────

SERVICE_ROW = ".material-row:has(mat-form-field.query-form-field mat-select)"


def add_offer_service(page, group, price_class, amount=None):
    """Wizard step 2: Service table add_circle > Category Work > Group > Price class [> Amount (days)] > Ok."""
    table = page.locator("app-step-two table").filter(
        has=page.locator("strong", has_text=re.compile(r"^\s*Service\s*$"))).first
    table.wait_for(state="visible", timeout=20000)
    table.locator('mat-icon:text-is("add_circle")').first.click()
    dialog = page.locator('mat-dialog-container:has(mat-select[formcontrolname="class"])').first
    dialog.wait_for(state="visible", timeout=10000)
    # typeGroup is preset to Service and disabled; Category (`class`) must be "Work", then Group, then
    # Price class (labels in the UI language, EN for the test user).
    for control, label in (("class", "Work"), ("group", group), ("priceList", price_class)):
        sel = dialog.locator(f'mat-select[formcontrolname="{control}"]').first
        sel.wait_for(state="visible", timeout=10000)
        page.wait_for_function("(e) => e.getAttribute('aria-disabled') !== 'true'", arg=sel.element_handle(),
                               timeout=10000)
        panel = page.locator(".mat-select-panel").first
        for _ in range(3):  # the options load after the previous choice; an empty select does not open
            sel.click()
            try:
                panel.wait_for(state="visible", timeout=4000)
                break
            except Exception:  # noqa: BLE001
                page.wait_for_timeout(1000)
        panel.wait_for(state="visible", timeout=5000)
        panel.locator("mat-option").filter(has_text=re.compile(rf"^\s*{re.escape(label)}\s*$")).first.click()
        panel.wait_for(state="detached", timeout=10000)
    if amount is not None:
        days = dialog.locator('input[formcontrolname="days"]').first
        days.click(click_count=3)
        days.fill(str(amount))
        days.press("Tab")
    ok = dialog.locator('mat-dialog-actions button[color="primary"]:not([disabled])').first
    ok.wait_for(state="visible", timeout=10000)
    ok.click()
    dialog.wait_for(state="hidden", timeout=10000)


def offer_service_lines(page, pid, price_list_ids):
    """{price list id: {"qty", "days", "price"}} from the latest offer version."""
    props = proposals(page, pid)
    prop = max(props, key=lambda p: p.get("version") or 0)
    out = {}
    for obj in prop.get("objects") or []:
        for eq in obj.get("equipments") or []:
            pl = _id(eq.get("priceList"))
            if pl in price_list_ids:
                out[pl] = {"qty": eq.get("qty"), "days": eq.get("days"), "price": eq.get("price"),
                           "discount": eq.get("discount")}
    return out


def dialog_services(dialog):
    """[{label, qty (str or None), equipment (select text or None)}] for the service rows of an open dialog."""
    rows = dialog.locator(SERVICE_ROW)
    out = []
    for i in range(rows.count()):
        row = rows.nth(i)
        label = norm(row.locator("mat-form-field.query-form-field mat-select").first.inner_text())
        qty = row.locator("mat-form-field.number-form-field input")
        eq = row.locator("mat-form-field.storage-form-field mat-select")
        out.append({"index": i, "label": label,
                    "qty": qty.first.input_value() if qty.count() else None,
                    "equipment": norm(eq.first.inner_text()) if eq.count() else None})
    return out


def set_service_qty(dialog, index, value):
    inp = dialog.locator(SERVICE_ROW).nth(index).locator("mat-form-field.number-form-field input").first
    inp.fill(str(value))
    inp.press("Tab")


def pick_service_equipment(page, dialog, index, contains):
    sel = dialog.locator(SERVICE_ROW).nth(index).locator("mat-form-field.storage-form-field mat-select").first
    sel.click()
    panel = page.locator(".mat-select-panel").first
    panel.wait_for(state="visible", timeout=10000)
    opts = [norm(t) for t in panel.locator("mat-option").all_inner_texts()]
    panel.locator("mat-option").filter(has_text=contains).first.click()
    panel.wait_for(state="detached", timeout=10000)
    return opts


def open_new_delivery_dialog(page, pid):
    D.open_material_list(page, pid)
    page.locator('button:has(mat-icon:text-is("local_shipping"))').first.click()
    dialog = page.locator(D.DELIVERY_DIALOG).first
    dialog.wait_for(state="visible", timeout=20000)
    dialog.locator('input[formcontrolname="date"]').first.wait_for(state="visible", timeout=30000)
    return dialog


def invoicing_rows(page, pid, side_label):
    """Rows of the Invoicing side view table as [[cell text, ...], ...] (header and total excluded)."""
    open_invoicing(page, pid, side_label)
    try:
        page.wait_for_function(
            "() => document.querySelectorAll('app-project-invoice-common tr.mat-row, app-project-invoice-common tr[mat-row]').length > 0",
            timeout=45000)
    except Exception:
        _raise_billing_failure(page, f"Invoicing > {side_label} shows no rows")
        raise
    page.wait_for_function("() => !document.querySelector('app-project-invoice-common mat-progress-bar')",
                           timeout=45000)
    return page.evaluate("""() => [...document.querySelectorAll(
            'app-project-invoice-common tr.mat-row, app-project-invoice-common tr[mat-row]')]
        .map(tr => [...tr.querySelectorAll('td')].map(td => td.innerText.replace(/\\s+/g, ' ').trim()))""")


def swiss_number(text):
    """'1'100.00' or '1.100,00' -> 1100.0 (CHF tenants use the Swiss format)."""
    t = (text or "").replace("'", "").replace("’", "").strip()
    if re.search(r",\d{2}$", t):
        t = t.replace(".", "").replace(",", ".")
    return float(t) if t else 0.0


def find_dicts(value, predicate, path=""):
    """Every dict in a JSON value for which predicate(dict) is true, with its path."""
    found = []
    if isinstance(value, dict):
        if predicate(value):
            found.append((path, value))
        for k, v in value.items():
            found += find_dicts(v, predicate, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            found += find_dicts(v, predicate, f"{path}[{i}]")
    return found
