"""
Test case: Deleting an approved delivery puts devices and peripherals back into their storage (SILO-2318)

SILO-2318: deleting a delivery note failed with "no recorded storage". Since the fix, approving a
delivery records the storage each heater and silo left from, and deleting the delivery puts every
device back there (unless it is on another open project). An optional ?storage= fallback is accepted
only when it is a storage of the current tenant.

Steps (SET, super_user):
1. Read a storage id of another tenant (HAG /api/storages) for the negative check.
2. Build a fresh Warm Air S 150 project to Active (the builder assigns a heater and a silo).
3. Create a delivery with the project's devices and 1 piece of a QA-PERI peripheral; before approval
   read each device's storage (GET /api/heater, /api/silo) and the peripheral's free stock.
4. Confirm + Approve: every heater/silo row on the log carries `storage` = the storage read before;
   no device is in a storage; the peripheral free stock is one lower.
5. DELETE /api/materialList/<id>/log?storage=000000000000000000000000 and ?storage=<HAG storage>:
   both 400 "Unknown storage.", the log is still there and nothing moved.
6. DELETE /api/materialList/<id>/log: 200 (no storage asked), the log is gone, each device's storage
   is the storage it was delivered from, the peripheral free stock is back.

On the old bug step 4 finds no `storage` on the device rows and step 6 answers 400 "Some equipment
on this record has no recorded storage" (or, with the fix but no capture, 409 STORAGE_REQUIRED).

Data limit: on SET staging the builder always assigns S-150-005 and SILO-8-001, which are in no
storage (they sit on other open QA projects), so for devices the test proves "unchanged after
delete", not "back in a warehouse". The peripheral proves the return to storage.

Not covered: the storage chooser (409 STORAGE_REQUIRED) needs a delivery approved before storage
capture existed, which fresh data never produces. The invoiced case (409) is asserted in the
SILO-2332 test. Approved returns without a storage (old 400 text, no chooser) are an open point.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.helpers import TestSession, parse_test_args
from utils import delivery_flow as D
from tests.delivery_notes._delivery_notes_helpers import (
    NULL_OBJECT_ID, UNKNOWN_STORAGE, build_project, device_storage, free_stock, log_devices,
    qa_peripheral_stock, sign_in, storage_name, storages, switch,
)

TENANT = "SET"
OTHER_TENANT = "HAG"
test_name = "Deleting an approved delivery restores device and peripheral storage (SILO-2318)"
test_description = ("Delivers a fresh SET project's heater, silo and a QA peripheral, approves it, checks that a "
                    "foreign or invalid ?storage= is refused, deletes the delivery and reads every storage back.")
test_group = "Delivery Notes"
test_slug = "silo2318_delete_delivery_restores_storage"


def run_test(headless=True, record_video=False):
    with TestSession(test_slug, test_name, test_description, test_group, __file__,
                     headless=headless, record_video=record_video) as s:
        page = s.page
        left = {}

        def note_left():
            s.step(f"Left on staging: project {left.get('name')} id {left.get('id')} (Active; delivery "
                   f"{left.get('log')} {'deleted' if left.get('deleted') else 'still there'}). No invoice.", "pass")

        try:
            sign_in(s, OTHER_TENANT)
            foreign = storages(page)
            assert foreign, f"{OTHER_TENANT} has no storages"
            foreign_id = foreign[0]["_id"]
            switch(page, TENANT)
            own_ids = {st.get("_id") for st in storages(page)}
            assert foreign_id not in own_ids, "the HAG storage id is also listed in SET"
            s.step(f"Logged in; {OTHER_TENANT} storage {foreign[0].get('name')!r} ({foreign_id}) is not a "
                   f"{TENANT} storage; now on {TENANT}", "pass")
        except Exception as exc:
            s.fail_step("Log in, read a storage of another tenant, switch to SET", exc)
            return

        start = date.today() - timedelta(days=5)
        delivery_day = date.today() - timedelta(days=3)
        try:
            built = build_project(s, "QA_2318", start)
            left.update(built)
            pid = built["id"]
            s.step(f"Project {built['name']} ({pid}) Active, start {start:%d.%m.%Y}", "pass")
        except Exception as exc:
            s.fail_step("Build a fresh Active Warm Air project", exc)
            if left:
                note_left()
            return

        try:
            stock = qa_peripheral_stock(page)
            free_before = stock["available"]
            log = D.create_delivery(page, pid, on_date=delivery_day, peripherals=[(stock, 1)])
            left["log"] = log["_id"]
            devices = log_devices(log)
            kinds = {k for k, _, _ in devices}
            assert {"heater", "silo"} <= kinds, f"the delivery lists {devices}, expected a heater and a silo"
            # The builder always drags the first free device (on SET staging S-150-005 / SILO-8-001), which
            # is out on other open QA projects with no storage; record whatever it is.
            before = {(k, d): device_storage(page, k, d) for k, d, _ in devices}
            s.step("Delivery created: " + ", ".join(f"{k} {d} storage {storage_name(page, st) if st else None!r}"
                                                    for (k, d), st in before.items())
                   + f"; {stock['description']} free in {stock['storage_name']!r}: {free_before}", "pass")
        except Exception as exc:
            s.fail_step("Create a delivery with the project's devices and one QA peripheral", exc)
            note_left()
            return

        try:
            stored = D.confirm_and_approve(page, pid, log["_id"])
            # The fix: approval writes `storage` on every device row (null when the device had none).
            # A row without the key is what the old data has and what makes delete ask for a storage.
            missing = [f"{kind} {row.get(kind, {}).get('_id') if isinstance(row.get(kind), dict) else row.get(kind)}"
                       for field, kind in (("heaters", "heater"), ("silos", "silo"))
                       for row in stored.get(field) or [] if "storage" not in row]
            assert not missing, f"approval recorded no storage for {missing}"
            captured = {(k, d): st for k, d, st in log_devices(stored)}
            assert captured == before, f"storage recorded on the log {captured}, read from the devices {before}"
            after_approve = {key: device_storage(page, *key) for key in before}
            assert not any(after_approve.values()), f"devices still in a storage after approval: {after_approve}"
            free_out = free_stock(page, stock["peripheral_id"], stock["storage_id"])
            assert free_out == free_before - 1, f"free stock after approval {free_out}, expected {free_before - 1}"
            s.step(f"Approved: every device row on the log records the storage it left from ({captured}); "
                   f"no device is in a storage now; "
                   f"{stock['description']} free {free_out}", "pass")
        except Exception as exc:
            s.fail_step("Confirm and approve the delivery", exc)
            note_left()
            return

        for label, storage in (("null id", NULL_OBJECT_ID), (f"{OTHER_TENANT} storage", foreign_id)):
            try:
                r = D.delete_log_api(page, log["_id"], storage=storage)
                msg = (r.get("json") or {}).get("message")
                assert r["status"] == 400 and msg == UNKNOWN_STORAGE, f"answered {r['status']} {r.get('json') or r.get('text')}"
                assert D.log_by_id(page, pid, log["_id"]), "the delivery is gone after a refused delete"
                now = {key: device_storage(page, *key) for key in before}
                assert not any(now.values()), f"devices moved by a refused delete: {now}"
                s.step(f"DELETE ?storage=<{label}>: 400 {msg!r}; delivery still there, devices unchanged", "pass")
            except Exception as exc:
                s.fail_step(f"DELETE with ?storage=<{label}> is refused and deletes nothing", exc)

        try:
            r = D.delete_log_api(page, log["_id"])
            assert r["status"] == 200, f"DELETE answered {r['status']} {r.get('json') or r.get('text')}"
            left["deleted"] = True
            assert not D.log_by_id(page, pid, log["_id"]), "the delivery is still in /api/materialListLogs"
            restored = {key: device_storage(page, *key) for key in before}
            assert restored == before, f"device storage after delete {restored}, delivered from {before}"
            free_back = free_stock(page, stock["peripheral_id"], stock["storage_id"])
            assert free_back == free_before, f"free stock after delete {free_back}, before delivery {free_before}"
            s.step("DELETE: 200 without asking for a storage, delivery gone; " + ", ".join(
                   f"{k} storage {storage_name(page, st) if st else None!r} (as before delivery)"
                   for (k, _), st in restored.items()) + f"; {stock['description']} free {free_back}", "pass")
            if not any(before.values()):
                s.step("Data note: the builder's devices were in no storage before delivery (they are on other open "
                       "QA projects), so the device check proves 'unchanged', not 'returned to a warehouse'; the "
                       "peripheral check proves the return to storage.", "pass")
        except Exception as exc:
            s.fail_step("Delete the delivery: devices and peripheral back in their storage", exc)

        note_left()
        s.step("Not covered: the storage chooser (STORAGE_REQUIRED, only for deliveries approved before storage "
               "capture); the invoiced 409 is asserted in the SILO-2332 test.", "pass")


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
