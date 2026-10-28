"""Shared steps for the SILO-2156 rental stop ("Mietstopp") tests.

Source (origin/staging, read 2026-10-28):
- api/app/controllers/rentalPause.js: POST /api/rentalPause {project, materials:[{heater|silo|peripheral: id}],
  startDate, endDate, chargePercent, comment}; PUT|DELETE /api/rentalPause/<id>;
  PUT /api/rentalSchedule/<pid>/enabled {enabled}; GET /api/rentalSchedule/<pid> -> {rows, pauses, billedUntil,
  pricing, isEditable}; GET /api/rentalStopStatus/<pid>. Writes need isInvoiceEditor (else 403
  rentalPause.errorForbidden). Validation order: errorStartRequired, errorEndBeforeStart (400),
  errorChargePercent (400, outside 0..100), errorNotOnSite (400), errorOverlap (409), errorInvoiced (409).
  Switching off with pauses: 409 errorSwitchOffWithPauses. pricing only exists once the billing template
  is generated (Rental Equipment > Auto create).
- client project-rental-schedule.component.html: `.label-row` per device (serial, mat-checkbox),
  `button.add-pause`, `.read-only-hint`, table rows with `button.edit-pause` / `button.delete-pause`
  (delete disabled + `mat-icon.lock` when the stop is inside the invoiced period).
- rental-pause-dialog: `.price-card` per device with `.price-line.estimate`; estimate per price line =
  pausedPieceDays x dayPrice x charge% x (100 - projectDiscount)%, summed per card.
- project-overview: `.rental-stop-management mat-slide-toggle` (only for Active projects).
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet
from utils import delivery_flow as D
from utils.delivery_helper import peripherals_with_stock
from utils.silo_qa import BASE, api



def untick_transport_billable(page, dialog):
    """Delivery dialog: leave the default transport price list, untick its Billable box."""
    box = dialog.locator('mat-checkbox[formcontrolname="billable"]').first
    if not box.count():
        return              # no transport line in this dialog: nothing billable
    if "mat-checkbox-checked" in (box.get_attribute("class") or ""):
        box.locator("label").first.click()
    page.wait_for_function("el => !el.classList.contains('mat-checkbox-checked')", arg=box.element_handle(),
                           timeout=5000)


def iso(d: date) -> str:
    return d.strftime("%Y-%m-%d")


def dmy(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def day_of(value) -> date | None:
    """API dates come as UTC ISO strings of Zurich midnight (e.g. 2026-10-03T22:00:00.000Z)."""
    if not value:
        return None
    from datetime import datetime
    from zoneinfo import ZoneInfo
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt.astimezone(ZoneInfo("Europe/Zurich")).date()


# ── data ──────────────────────────────────────────────────────────────────────

PERIPHERAL = "QA-PERI-1"                      # SET, group "Cable reel 230V, 25m", day priced
PERIPHERAL_LINE = ("eripher", "Cable reel 230V", "230V")   # wizard step 2: class, group, price class


def _pick_in_dialog(page, dialog, control, wanted):
    """Open the dialog's mat-select (its options load after the previous pick) and pick `wanted`."""
    sel = dialog.locator(f'mat-select[formcontrolname="{control}"]').first
    sel.wait_for(state="visible", timeout=10000)
    page.wait_for_function("el => el.getAttribute('aria-disabled') !== 'true'", arg=sel.element_handle(),
                           timeout=10000)
    panel = page.locator(".cdk-overlay-container .mat-select-panel")
    for attempt in range(3):
        sel.click()
        try:
            panel.first.wait_for(state="visible", timeout=5000)
            break
        except Exception:
            if attempt == 2:
                raise
    opt = panel.first.locator("mat-option").filter(has_text=re.compile(re.escape(wanted), re.I)).first
    opt.wait_for(state="visible", timeout=10000)
    text = opt.inner_text().strip()
    opt.click()
    panel.first.wait_for(state="detached", timeout=10000)
    return text


def add_peripheral_price_line(page):
    """Wizard step 2: add the day-priced peripheral price class, so the billing template carries a
    peripheral line (else the delivered peripheral is 'not on the billing template' and never billed)."""
    rows = page.locator("app-step-two tr.mat-row")
    before = rows.count()
    page.locator('app-step-two mat-icon:text-is("add_circle")').first.click()
    dialog = page.locator('mat-dialog-container:has(mat-select[formcontrolname="priceList"])').first
    dialog.wait_for(state="visible", timeout=15000)
    cls, grp, pl = PERIPHERAL_LINE
    _pick_in_dialog(page, dialog, "class", cls)
    _pick_in_dialog(page, dialog, "group", grp)
    _pick_in_dialog(page, dialog, "priceList", pl)
    dialog.locator("mat-dialog-actions button[color=primary]").first.click()
    dialog.wait_for(state="hidden", timeout=15000)
    page.wait_for_function("n => document.querySelectorAll('app-step-two tr.mat-row').length > n", arg=before,
                           timeout=15000)


def build_delivered_project(page, step, *, prefix, start: date, delivery: date, with_peripheral=True):
    """Fresh Active Warm Air S 150 project started on `start`, delivered on `delivery` (heater + silo of
    the project, plus 1 piece of QA-PERI-1 with its day price class on the offer when asked),
    transport not billable, confirmed and approved. Returns {"id", "name", "log", "peripheral"}."""
    peri = None
    if with_peripheral:
        stock = [s for s in peripherals_with_stock(page) if s["description"] == PERIPHERAL]
        if not stock:
            raise RuntimeError(f"no free stock of {PERIPHERAL} in this tenant")
        peri = stock[0]
    built = build_active_project_with_timesheet(
        page, step, project_prefix=prefix, start_date=start, stop_after="active", return_ids=True,
        on_step_two=add_peripheral_price_line if with_peripheral else None)
    log = D.deliver_and_approve(page, built["id"], on_date=delivery, peripherals=[(peri, 1)] if peri else [],
                                before_save=untick_transport_billable)
    if log.get("billable"):
        raise RuntimeError("the delivery transport was saved as billable although it was unticked")
    return {"id": built["id"], "name": built["name"], "log": log, "peripheral": peri}


def open_invoicing(page, pid, side_label=None):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=overview", wait_until="domcontentloaded")
    tab = page.locator('a[mat-tab-link]:has-text("Invoicing")').first
    tab.wait_for(state="visible", timeout=45000)
    tab.click()
    page.locator("app-project-invoice-common").first.wait_for(state="visible", timeout=30000)
    if side_label:
        btn = page.locator("app-project-invoice-common button[mat-list-item]").filter(
            has_text=re.compile(rf"^\s*{re.escape(side_label)}\s*$")).first
        btn.wait_for(state="visible", timeout=15000)
        btn.click()


def auto_create_rental_template(page, pid):
    """Rental Equipment > Auto create > Ok: generates the billing template the invoice and the
    rental stop pricing read (GET /api/billingTemplateGenerate?id=<pid>&status=equipment)."""
    open_invoicing(page, pid, "Rental Equipment")
    btn = page.locator('app-project-invoice-equipment button:has(mat-icon:text-is("switch_access_shortcut_add"))').first
    btn.wait_for(state="visible", timeout=30000)
    btn.click()
    ok = page.locator('mat-dialog-container button:has-text("Ok")').first
    ok.wait_for(state="visible", timeout=10000)
    with page.expect_response(lambda r: "/billingTemplateGenerate" in r.url, timeout=60000) as resp:
        ok.click()
    if resp.value.status != 200:
        raise RuntimeError(f"billingTemplateGenerate answered {resp.value.status}")


# ── API ───────────────────────────────────────────────────────────────────────

def schedule(page, pid):
    r = api(page, f"/api/rentalSchedule/{pid}")
    if r.get("status") != 200:
        raise RuntimeError(f"GET /api/rentalSchedule answered {r.get('status')}: {r.get('json') or r.get('text')}")
    return r["json"]


def status(page, pid):
    return api(page, f"/api/rentalStopStatus/{pid}").get("json") or {}


def create_pause(page, pid, materials, start, end=None, charge=0, comment="QA_2156"):
    body = {"project": pid, "materials": materials, "startDate": iso(start) if start else None,
            "endDate": iso(end) if end else None, "chargePercent": charge, "comment": comment}
    return api(page, "/api/rentalPause", "POST", body)


def update_pause(page, pause_id, start, end=None, charge=0, comment="QA_2156"):
    body = {"startDate": iso(start), "endDate": iso(end) if end else None, "chargePercent": charge,
            "comment": comment}
    return api(page, f"/api/rentalPause/{pause_id}", "PUT", body)


def delete_pause(page, pause_id):
    return api(page, f"/api/rentalPause/{pause_id}", "DELETE")


def set_enabled_api(page, pid, enabled):
    return api(page, f"/api/rentalSchedule/{pid}/enabled", "PUT", {"enabled": enabled})


def message(resp):
    j = resp.get("json")
    return j.get("message") if isinstance(j, dict) else None


def device_rows(sched):
    """{kind: [row, ...]} of the schedule rows (heater, silo, peripheral ...)."""
    out = {}
    for row in sched.get("rows") or []:
        out.setdefault(row.get("kind"), []).append(row)
    return out


def day_prices(sched, device_id):
    """[dayPrice, ...] of every price line the device carries on the billing template."""
    return [round(float((line.get("basis") or {}).get("dayPrice") or 0), 2)
            for line in (sched.get("pricing") or {}).get(str(device_id), [])]


def discounts(sched, device_id):
    return [float(line.get("discount") or 0) for line in (sched.get("pricing") or {}).get(str(device_id), [])]


def expected_estimate(sched, device_id, days, pct, qty=1):
    """Same formula as rental-pause-dialog buildPriceLine, summed over the device's price lines."""
    total = 0.0
    for line in (sched.get("pricing") or {}).get(str(device_id), []):
        p = float((line.get("basis") or {}).get("dayPrice") or 0)
        stop = round(p * pct / 100, 2)
        total += round(days * qty * stop * (100 - float(line.get("discount") or 0)) / 100, 2)
    return round(total, 2)


def parse_amount(text: str) -> float:
    """'360.00', "1'360.00" (CH) or '435,00' / '1.435,00' (DE) -> float."""
    t = re.sub(r"[^\d.,'\s]", "", text or "").strip().replace("'", "").replace(" ", "")
    if "," in t and (t.rfind(",") > t.rfind(".")):
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", "")
    return float(t)


# ── UI ────────────────────────────────────────────────────────────────────────

def toggle_rental_stop_ui(page, pid, enabled: bool):
    """Overview slide toggle; waits for PUT /api/rentalSchedule/<pid>/enabled and returns its status."""
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=overview", wait_until="domcontentloaded")
    toggle = page.locator(".rental-stop-management mat-slide-toggle").first
    toggle.wait_for(state="visible", timeout=45000)
    page.wait_for_function("el => !el.classList.contains('mat-disabled')", arg=toggle.element_handle(),
                           timeout=20000)
    is_on = "mat-checked" in (toggle.get_attribute("class") or "")
    if is_on == enabled:
        return 200
    with page.expect_response(lambda r: "/enabled" in r.url and "/rentalSchedule/" in r.url
                              and r.request.method == "PUT", timeout=30000) as resp:
        toggle.locator("label").first.click()
    return resp.value.status


def open_rental_tab(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=rentalSchedule", wait_until="domcontentloaded")
    page.locator(".rental-schedule").first.wait_for(state="visible", timeout=45000)


def select_device_row(page, serial):
    row = page.locator(".label-row").filter(has=page.locator(".serial", has_text=re.compile(
        rf"^\s*{re.escape(serial)}\s*$"))).first
    row.wait_for(state="visible", timeout=15000)
    row.locator("mat-checkbox label").first.click()


def _fill_dialog_date(dialog, control, value: str):
    inp = dialog.locator(f'input[formcontrolname="{control}"]').first
    inp.click(click_count=3)
    inp.fill(value)
    inp.press("Tab")


def open_add_dialog(page, serials):
    for s in serials:
        select_device_row(page, s)
    page.locator("button.add-pause").first.click()
    dialog = page.locator("mat-dialog-container:has(input[formcontrolname='startDate'])").first
    dialog.wait_for(state="visible", timeout=15000)
    return dialog


def fill_dialog(dialog, start: date, end: date | None, pct: int | None, comment="QA_2156"):
    _fill_dialog_date(dialog, "startDate", dmy(start))
    if end:
        _fill_dialog_date(dialog, "endDate", dmy(end))
    box = dialog.locator('mat-checkbox[formcontrolname="isBillable"]').first
    checked = "mat-checkbox-checked" in (box.get_attribute("class") or "")
    if pct:
        if not checked:
            box.locator("label").first.click()
        cp = dialog.locator('input[formcontrolname="chargePercent"]').first
        cp.wait_for(state="visible", timeout=5000)
        cp.fill(str(pct))
        cp.press("Tab")
    elif checked:
        box.locator("label").first.click()
    dialog.locator('textarea[formcontrolname="comment"]').first.fill(comment)


def price_card(page, dialog, serial):
    return dialog.locator(".price-card").filter(has=page.locator(".serial", has_text=re.compile(
        rf"^\s*{re.escape(serial)}\s*$"))).first


def read_estimate(page, dialog, serial, expected_days):
    """(label, amount text) of the device card's estimate once it shows `expected_days` days."""
    est = price_card(page, dialog, serial).locator(".price-line.estimate").filter(
        has_text=re.compile(rf"\b{expected_days}\b")).first
    est.wait_for(state="visible", timeout=10000)
    return est.locator(".label").first.inner_text().strip(), est.locator("span").last.inner_text().strip()


def save_dialog(page, dialog):
    save = dialog.locator('mat-dialog-actions button[color="primary"]:not([disabled])').first
    save.wait_for(state="visible", timeout=10000)
    with page.expect_response(lambda r: "/api/rentalPause" in r.url and r.request.method in ("POST", "PUT"),
                              timeout=30000) as resp:
        save.click()
    dialog.wait_for(state="hidden", timeout=15000)
    return resp.value.status


def cancel_dialog(dialog):
    dialog.locator('mat-dialog-actions button[mat-dialog-close]').first.click()
    dialog.wait_for(state="hidden", timeout=10000)


def cleanup_pauses_and_switch_off(page, pid):
    """Delete every deletable pause, then switch rental stop off. Returns what remains."""
    sched = schedule(page, pid)
    left = []
    for p in sched.get("pauses") or []:
        r = delete_pause(page, p["_id"])
        if r.get("status") != 200:
            left.append({"pause": p["_id"], "status": r.get("status"), "message": message(r)})
    off = set_enabled_api(page, pid, False) if not left else None
    return {"pauses_left": left, "switch_off": off and off.get("status")}


# ── session ───────────────────────────────────────────────────────────────────

def sign_in(page, tenant, role="super_user", context=None):
    """Log in with the role's .env credentials, switch tenant, prove it via /api/company alias."""
    from config.credentials import LOGIN_URL, load_role_credentials
    from utils import auth_helper
    from utils.helpers import login, wait_for_logged_in
    from utils.overlay_helper import install_overlay_neutralizer
    if context is not None:
        install_overlay_neutralizer(context)
    email, password = load_role_credentials(role)
    login(page, email, password, login_url=LOGIN_URL)
    wait_for_logged_in(page, timeout=30000)
    auth_helper.select_tenant(page, tenant)
    alias = (api(page, "/api/company").get("json") or {}).get("alias")
    if alias != tenant:
        raise RuntimeError(f"/api/company alias is {alias!r} after switching to {tenant} as {role}")
    return alias


def builder_step(s):
    """Adapter: the project builder calls step(name, status, page=None, details=None)."""
    return lambda name, status, page=None, details=None: s.step(name, status, details=details, page=page)


def billings(page, pid):
    r = api(page, f"/api/billings?id={pid}")
    body = r.get("json")
    return body if isinstance(body, list) else []


# ── invoicing ─────────────────────────────────────────────────────────────────

BILLING = "app-project-invoice-billing"


def _confirm_ok(page):
    ok = page.locator('mat-dialog-container button:has-text("Ok")').last
    ok.wait_for(state="visible", timeout=10000)
    return ok


def open_billing_until(page, pid, until: date):
    """Invoicing > Billing, date set to `until`; returns the GET /api/billingByProject body for that date."""
    open_invoicing(page, pid, "Billing")
    inp = page.locator(f"{BILLING} mat-toolbar input[matinput], {BILLING} mat-toolbar input.mat-datepicker-input").first
    inp.wait_for(state="visible", timeout=30000)
    page.wait_for_function("() => !document.querySelector('app-project-invoice-billing mat-progress-bar')",
                           timeout=60000)
    with page.expect_response(lambda r: "/api/billingByProject" in r.url and f"date={iso(until)}" in r.url,
                              timeout=60000) as resp:
        inp.click(click_count=3)
        inp.fill(dmy(until))
        inp.press("Tab")
    page.wait_for_function("() => !document.querySelector('app-project-invoice-billing mat-progress-bar')",
                           timeout=60000)
    return resp.value.json()


def billing_row_cells(page, row_index=0):
    """Texts of the Billing table row (0 = Rental Equipment): {accumulated, billed, amount}."""
    row = page.locator(f"{BILLING} tr.mat-row").nth(row_index)
    row.wait_for(state="visible", timeout=15000)
    return {c: row.locator(f"td.mat-column-{c}").first.inner_text().strip()
            for c in ("description", "accumulated", "billed", "amount")}


def prepare_and_invoice(page):
    """Preparation (+ Ok) when offered, then Invoice (+ Ok). Waits for POST /api/billing; returns its status."""
    prep = page.locator(f'{BILLING} button[color="accent"]').filter(has_text=re.compile(r"Preparation", re.I)).first
    invoice = page.locator(f'{BILLING} button[mat-raised-button][color="primary"]').filter(
        has_text=re.compile(r"^\s*Invoice\s*$", re.I)).first
    invoice.wait_for(state="visible", timeout=15000)
    if prep.count() and prep.is_visible():
        prep.click()
        with page.expect_response(lambda r: r.request.method in ("PUT", "POST") and "repar" in r.url,
                                  timeout=30000) as rp:
            _confirm_ok(page).click()
        if rp.value.status != 200:
            raise RuntimeError(f"Preparation answered {rp.value.status}")
    page.wait_for_function("el => !el.disabled", arg=invoice.element_handle(), timeout=30000)
    invoice.click()
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.rstrip("/").endswith("/api/billing"),
                              timeout=120000) as rb:
        _confirm_ok(page).click()
    return rb.value.status, (rb.value.text() or "")[:500]
