"""Material List delivery: pick a peripheral that really has free stock, and read the delivery back.

The delivery dialog only offers a peripheral when, in the selected storage,
quantity - quantityFaulty - (quantities on delivery logs not yet approved) > 0
(getAvailablePeripherals in material-list-project-delivery.component.ts). The default storage is
the user's profit-center storage, which on staging has no free peripheral stock any more, so the
autocomplete opened empty (2026-10-26). This helper computes the same number from the same APIs
and selects a storage that has stock.
"""

from utils.silo_qa import api


def _json(page, path):
    return api(page, path).get("json")


def _name(value):
    if isinstance(value, dict):
        return value.get("de") or value.get("en") or value.get("fr") or ""
    return value or ""


def peripherals_with_stock(page):
    """[{description, storage_id, storage_name, available}] with available > 0, most stock first."""
    peripherals = _json(page, "/api/peripherals") or []
    storages = _json(page, "/api/storages") or []
    logs = _json(page, "/api/materialListLogsApproval") or []
    names = {s.get("_id"): s.get("name") for s in storages if isinstance(s, dict)}
    reserved = {}
    for log in logs if isinstance(logs, list) else []:
        if log.get("state") != "deliveries":
            continue
        for p in log.get("peripherals") or []:
            per = p.get("peripheral")
            pid = per.get("_id") if isinstance(per, dict) else per
            key = (pid, p.get("storage"))
            reserved[key] = reserved.get(key, 0) + (p.get("quantity") or 0)
    out = []
    for p in peripherals if isinstance(peripherals, list) else []:
        for st in p.get("storages") or []:
            sid = st.get("storage")
            free = (st.get("quantity") or 0) - (st.get("quantityFaulty") or 0) - reserved.get((p.get("_id"), sid), 0)
            if free > 0 and names.get(sid):
                out.append({"description": _name(p.get("description")), "peripheral_id": p.get("_id"),
                            "storage_id": sid, "storage_name": names[sid], "available": free})
    return sorted(out, key=lambda x: -x["available"])


def select_peripheral_from_stock(page, stock, row=0):
    """In the open delivery dialog, set the peripheral row's storage, then pick the peripheral."""
    import re
    storage_select = page.locator("mat-form-field.storage-form-field mat-select").nth(row)
    storage_select.wait_for(state="visible", timeout=10000)
    storage_select.click()
    page.locator(".mat-select-panel mat-option").filter(
        has_text=re.compile(rf"^\s*{re.escape(stock['storage_name'])}\s*$")).first.click()
    # The dialog itself is a cdk-overlay-pane; wait for the select's own panel to close.
    page.locator(".mat-select-panel").first.wait_for(state="detached", timeout=5000)
    query = page.locator("mat-form-field.query-form-field input[matinput]").nth(row)
    query.click()
    query.fill(stock["description"])
    option = page.locator(".mat-autocomplete-panel mat-option").filter(
        has_text=re.compile(rf"^\s*{re.escape(stock['description'])}\s*$")).first
    option.wait_for(state="visible", timeout=10000)
    option.click()


def delivered_peripherals(page, project_id):
    """{(description, storage_id): quantity} over the project's delivery logs."""
    logs = _json(page, f"/api/materialListLogs?id={project_id}&date=") or []
    out = {}
    for log in logs if isinstance(logs, list) else []:
        if log.get("state") != "deliveries":
            continue
        for p in log.get("peripherals") or []:
            per = p.get("peripheral")
            desc = _name(per.get("description")) if isinstance(per, dict) else str(per)
            st = p.get("storage")
            sid = st.get("_id") if isinstance(st, dict) else st
            out[(desc, sid)] = out.get((desc, sid), 0) + (p.get("quantity") or 0)
    return out
