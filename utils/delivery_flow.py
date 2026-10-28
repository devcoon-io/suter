"""Material List deliveries driven through the UI, read back through the API.

Source (origin/staging, read 2026-10-28):
- project-material-list.component.html: header button with mat-icon `local_shipping` opens the
  delivery dialog; per row `Confirm` (approval open -> done, opens the "Select vehicle" dialog) and
  `Approve` (done -> approved, only when validateDate(row)); delete button (roles 1, 2, 3, 7).
- material-list-project-delivery.component.html: Responsible `mat-select[formcontrolname=employee]`
  (a search box inside the panel; Escape closes the whole dialog), dates `date`, `movedDate`,
  `billingDate` (DD.MM.YYYY, min = project start), transport `staticWork` select + `countToPay` +
  `billable` checkbox, the project's assigned heaters/silos are listed automatically, peripherals
  via the first add_circle (storage select + autocomplete + quantity per row), Save is disabled
  until the form is valid. Save posts /api/materialListChange.
- material-list-vehicle.component.html: `mat-select[name=vehicle]` + Save; posts /api/materialListApprove.

Every function waits on the request it triggers and reads the result back from
GET /api/materialListLogs?id=<project>&date=.
"""

from __future__ import annotations

import re
from datetime import date, datetime

from utils.delivery_helper import select_peripheral_from_stock
from utils.silo_qa import BASE, api

DELIVERY_DIALOG = 'mat-dialog-container:has(mat-select[formcontrolname="employee"])'
VEHICLE_DIALOG = 'mat-dialog-container:has(mat-select[name="vehicle"])'


def ddmmyyyy(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, datetime):
        value = value.date()
    return value.strftime("%d.%m.%Y")


def logs(page, project_id):
    body = api(page, f"/api/materialListLogs?id={project_id}&date=").get("json") or []
    return body if isinstance(body, list) else []


def log_by_id(page, project_id, log_id):
    return next((l for l in logs(page, project_id) if l.get("_id") == log_id), None)


def open_material_list(page, project_id):
    page.goto(f"{BASE}/projects/kanbanBoard/{project_id}?navItem=materialList", wait_until="domcontentloaded")
    page.locator('button:has(mat-icon:text-is("local_shipping"))').first.wait_for(state="visible", timeout=45000)
    # the log table renders after its own progress bar
    page.wait_for_function("() => !document.querySelector('app-project-material-list mat-progress-bar')",
                           timeout=45000)


def _pick_employee(page, dialog, employee):
    sel = dialog.locator('mat-select[formcontrolname="employee"]').first
    sel.click()
    panel = page.locator(".mat-select-panel").first
    panel.wait_for(state="visible", timeout=10000)
    if employee:
        panel.locator('input[placeholder="Search employee"]').fill(employee)
        opt = panel.locator("mat-option").filter(has_text=re.compile(rf"^\s*{re.escape(employee)}\s*$")).first
    else:
        opt = panel.locator("mat-option:visible").first
    opt.wait_for(state="visible", timeout=10000)
    opt.click()
    panel.wait_for(state="detached", timeout=10000)


def _fill_date(dialog, control, value):
    inp = dialog.locator(f'input[formcontrolname="{control}"]').first
    inp.click(click_count=3)
    inp.fill(value)
    inp.press("Tab")


def set_transport(page, dialog, price_list_text, count=None, billable=True):
    """Transport price list (staticWork), its count (countToPay) and the Billable box."""
    sel = dialog.locator('mat-select[formcontrolname="staticWork"]').first
    sel.wait_for(state="visible", timeout=10000)
    sel.click()
    panel = page.locator(".mat-select-panel").first
    panel.wait_for(state="visible", timeout=10000)
    panel.locator("mat-option").filter(has_text=price_list_text).first.click()
    panel.wait_for(state="detached", timeout=10000)
    if count is not None:
        cnt = dialog.locator('input[formcontrolname="countToPay"]').first
        cnt.wait_for(state="visible", timeout=10000)
        cnt.fill(str(count))
        cnt.press("Tab")
    box = dialog.locator('mat-checkbox[formcontrolname="billable"]').first
    checked = "mat-checkbox-checked" in (box.get_attribute("class") or "")
    if checked != bool(billable):
        box.locator("label").first.click()


def add_peripheral(page, dialog, stock, quantity, row):
    dialog.locator('mat-icon:text-is("add_circle")').first.click()
    select_peripheral_from_stock(page, stock, row=row)
    qty = dialog.locator("mat-form-field.number-form-field input").nth(row)
    qty.fill(str(quantity))
    qty.press("Tab")


def create_delivery(page, project_id, *, on_date, moved_date=None, billing_date=None, employee=None,
                    peripherals=(), transport=None, before_save=None):
    """Create one delivery on the open project and return its log (from the API).

    peripherals: [(stock_row_from_delivery_helper.peripherals_with_stock, quantity), ...]
    transport: (price list text, count, billable) or None to leave the defaults.
    before_save: callback(page, dialog) for extra edits (services, removing a device...).
    """
    open_material_list(page, project_id)
    before = {l.get("_id") for l in logs(page, project_id)}
    page.locator('button:has(mat-icon:text-is("local_shipping"))').first.click()
    dialog = page.locator(DELIVERY_DIALOG).first
    dialog.wait_for(state="visible", timeout=20000)
    dialog.locator('input[formcontrolname="date"]').first.wait_for(state="visible", timeout=30000)
    _pick_employee(page, dialog, employee)
    _fill_date(dialog, "date", ddmmyyyy(on_date))
    _fill_date(dialog, "movedDate", ddmmyyyy(moved_date or on_date))
    _fill_date(dialog, "billingDate", ddmmyyyy(billing_date or on_date))
    if transport:
        set_transport(page, dialog, *transport)
    for i, (stock, qty) in enumerate(peripherals):
        add_peripheral(page, dialog, stock, qty, i)
    if before_save:
        before_save(page, dialog)
    save = dialog.locator('.mat-dialog-actions button[color="primary"]:has-text("Save"):not([disabled])').first
    save.wait_for(state="visible", timeout=15000)
    with page.expect_response(lambda r: "/api/materialListChange" in r.url and r.request.method == "POST",
                              timeout=60000) as resp:
        save.click()
    if resp.value.status != 200:
        raise RuntimeError(f"POST /api/materialListChange answered {resp.value.status}: {resp.value.text()[:300]}")
    dialog.wait_for(state="hidden", timeout=20000)
    for _ in range(20):
        new = [l for l in logs(page, project_id) if l.get("_id") not in before]
        if new:
            return new[0]
        page.wait_for_timeout(500)
    raise RuntimeError("the delivery was saved but GET /api/materialListLogs shows no new log")


def _row_button(page, label):
    return page.locator("app-project-material-list tr.mat-row button").filter(
        has_text=re.compile(rf"^\s*{label}\s*$", re.I))


def confirm_and_approve(page, project_id, log_id):
    """Row Confirm (+ "Select vehicle" Save) then row Approve, for the single pending row.
    Returns the log as stored afterwards (approval must be 'approved')."""
    open_material_list(page, project_id)
    confirm = _row_button(page, "Confirm")
    if confirm.count() != 1:
        raise RuntimeError(f"expected exactly one row to confirm, found {confirm.count()}")
    confirm.first.click()
    vehicle = page.locator(VEHICLE_DIALOG).first
    vehicle.wait_for(state="visible", timeout=15000)
    with page.expect_response(lambda r: "/api/materialListApprove" in r.url and r.request.method == "POST",
                              timeout=60000) as r1:
        vehicle.locator('.mat-dialog-actions button[color="primary"]').first.click()
    if r1.value.status != 200:
        raise RuntimeError(f"Confirm: /api/materialListApprove answered {r1.value.status}")
    open_material_list(page, project_id)
    approve = _row_button(page, "Approve")
    approve.first.wait_for(state="visible", timeout=20000)
    if approve.count() != 1:
        raise RuntimeError(f"expected exactly one row to approve, found {approve.count()}")
    with page.expect_response(lambda r: "/api/materialListApprove" in r.url and r.request.method == "POST",
                              timeout=60000) as r2:
        approve.first.click()
    if r2.value.status != 200:
        raise RuntimeError(f"Approve: /api/materialListApprove answered {r2.value.status}: {r2.value.text()[:300]}")
    stored = log_by_id(page, project_id, log_id)
    if not stored or stored.get("approval") != "approved":
        raise RuntimeError(f"log {log_id} approval after Approve: {stored and stored.get('approval')!r}")
    return stored


def deliver_and_approve(page, project_id, **kwargs):
    log = create_delivery(page, project_id, **kwargs)
    return confirm_and_approve(page, project_id, log["_id"])


def delete_log_api(page, log_id, storage=None):
    """DELETE /api/materialList/<id>/log[?storage=]; returns {status, json, text}."""
    path = f"/api/materialList/{log_id}/log" + (f"?storage={storage}" if storage else "")
    return api(page, path, method="DELETE")
