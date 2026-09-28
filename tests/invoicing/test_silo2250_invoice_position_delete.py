"""SILO-2250 / SUP-520 regression: deleting an invoice position must delete THAT
position, not the last one.

Supposed to be
--------------
On Invoicing -> Billing -> Rental Equipment, opening a position's edit dialog and
pressing Remove deletes the chosen position. Simon reported (SUP-520, High) that
deleting "Schlauchbruecken" instead deleted the lowest line item.

Root cause (fix commit ba1e6ff4d, project-invoice-equipment.component.ts)
------------------------------------------------------------------------
    // before
    equipments.splice(equipments.indexOf(invoiceEquipment), 1)

`indexOf` matches by reference. The dialog resolves with a NEW object, so
indexOf returns -1 and `splice(-1, 1)` deletes the LAST element.

    // after
    const index = invoiceEquipment
      ? equipments.findIndex(e => e._id === invoiceEquipment._id) : -1;
    if (_invoiceEquipment.remove) { if (index === -1) return;
                                    equipments.splice(index, 1); }

What this test does
-------------------
Deletes a NON-LAST position through the real dialog and asserts, against the
persisted API state, that the chosen _id went and the last _id stayed. Deleting a
non-last row is essential: deleting the last row looks identical under both the
old and new code, so it cannot distinguish them.

The test self-seeds nothing; it requires a project whose billingTemplate has at
least 3 equipments, and skips cleanly if none exists rather than reporting a
false failure on a thin tenant.

Run:
    ./venv/bin/python tests/invoicing/test_silo2250_invoice_position_delete.py
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from playwright.sync_api import sync_playwright

from utils.silo_qa import (BASE, api, finish_video, login, new_page,
                           switch_tenant)

ART = Path(__file__).resolve().parents[2] / "docs" / "artifacts" / "silo2250"
ART.mkdir(parents=True, exist_ok=True)
TENANT = "SET"
MIN_POSITIONS = 3


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def shot(page, name):
    p = ART / f"test_{name}.jpeg"
    page.screenshot(path=str(p), quality=78, type="jpeg", full_page=True)
    return p


def billing_equipment_ids(page, pid):
    """The persisted equipment _ids, in order. The screen can lie; this cannot."""
    r = api(page, f"/api/billingByProject?id={pid}")
    if r["status"] != 200 or not r["json"]:
        return []
    for item in (r["json"] if isinstance(r["json"], list) else [r["json"]]):
        bt = (item or {}).get("billingTemplate") or {}
        if bt.get("equipments"):
            return [e.get("_id") for e in bt["equipments"]]
    return []


def find_fixture(page):
    """A project whose billing template holds >= MIN_POSITIONS equipments."""
    projects = api(page, "/api/projects?limit=200")["json"] or []
    if isinstance(projects, dict):
        projects = projects.get("data") or projects.get("projects") or []
    for pr in projects:
        ids = billing_equipment_ids(page, pr.get("_id"))
        if len(ids) >= MIN_POSITIONS:
            return pr.get("_id"), pr.get("name"), ids
    return None, None, []


def open_rental_equipment(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}",
              wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(7000)
    page.locator('a[mat-tab-link]:has-text("Invoicing")').first.click(force=True)
    page.wait_for_timeout(7000)
    # left sidebar under Billing; the tab strip also contains this text, and the
    # sidebar entry is the first match
    page.locator("text='Rental Equipment'").first.click(force=True)
    page.wait_for_timeout(7000)
    assert "sideBar=equipment" in page.url, f"not on the equipment list: {page.url}"


def delete_position(page, row_index):
    row = page.locator("table tbody tr").nth(row_index)
    row.locator("mat-icon:text-is('edit')").first.click(force=True)
    page.wait_for_timeout(5000)

    dialog = page.locator("mat-dialog-container")
    assert dialog.count(), "the position dialog did not open"
    remove = dialog.locator("button:has-text('Remove')").first
    assert remove.count(), "no Remove button in the position dialog"
    remove.click(force=True)
    page.wait_for_timeout(2500)

    # the remove raises its own confirm; leaving it unanswered silently aborts
    confirm = page.locator("mat-dialog-container button:has-text('Ok'), "
                           "mat-dialog-container button:has-text('Yes')")
    if confirm.count():
        confirm.first.click(force=True)
    page.wait_for_timeout(9000)


def main():
    failures = []
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=ART / "video", slow_mo=90)
        try:
            login(page)
            switch_tenant(page, TENANT)

            pid, name, before = find_fixture(page)
            if not pid:
                log(f"SKIP: no {TENANT} project has >= {MIN_POSITIONS} billing "
                    f"positions, so a non-last delete cannot be exercised")
                return 0
            log(f"fixture: {name} ({pid}) with {len(before)} positions")
            log(f"  ids before: {before}")

            open_rental_equipment(page, pid)
            shot(page, "before")

            # delete a NON-LAST position; the last one is the old bug's victim
            target_index = 0
            target_id, last_id = before[target_index], before[-1]
            log(f"deleting index {target_index} (_id {target_id}); "
                f"last position is {last_id}")

            delete_position(page, target_index)
            shot(page, "after")

            after = billing_equipment_ids(page, pid)
            log(f"  ids after : {after}")
            removed = [i for i in before if i not in after]

            if removed != [target_id]:
                failures.append(
                    f"expected only {target_id} to be removed, but {removed} went")
            if last_id not in after and last_id != target_id:
                failures.append(
                    f"the LAST position {last_id} was destroyed: the SUP-520 bug")
            if len(after) != len(before) - 1:
                failures.append(
                    f"position count went {len(before)} -> {len(after)}, expected "
                    f"exactly one removal")
        finally:
            vid = finish_video(page, ctx, browser, dest=ART / "video" /
                               "test_silo2250.webm")
            log(f"video: {vid}")

    print()
    if failures:
        for f in failures:
            print(f"FAIL: {f}")
        return 1
    print("PASS: the chosen position was deleted and the last position survived")
    return 0


if __name__ == "__main__":
    sys.exit(main())
