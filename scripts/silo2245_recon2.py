"""SILO-2245 recon 2: what does a delivery record actually carry, and what
state are its devices in now?

Read-only. The question that decides the verdict: deleteLog restores silos /
heaters / dehumidifications / coolers to `materialList.storage`. Recon 1 showed
that field is null on every delivery record found. If that holds, the restore
writes null and the reported bug survives.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils import silo_qa as Q

PROJECTS = [
    "6a95781d4a7b4d1f705fa5e2",  # QA2245_3108_1547
    "6a9581ae268a7f20871ca06c",  # QA2245R_3108_1628
    "6a8ed7e097f328ceb9073660",  # Test 1 Simon Aerni
]


def main():
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            st = Q.api(page, "/api/storages")
            print("storages status", st["status"])
            slist = st["json"] if isinstance(st["json"], list) else []
            print("storage count", len(slist))
            for s in slist[:10]:
                print("  storage", s.get("_id"), s.get("name"), "stationary", s.get("isStationary"))

            for pid in PROJECTS:
                logs = Q.api(page, f"/api/materialListLogs?id={pid}")
                lg = logs["json"] if isinstance(logs["json"], list) else []
                print(f"\n=== project {pid}: {len(lg)} logs ===")
                for l in lg:
                    print("  log", l["_id"], "state", l.get("state"), "approval", l.get("approval"),
                          "topLevelStorage", l.get("storage"), "isInvoiced", l.get("isInvoiced"),
                          "deliveryNoteNumber", l.get("deliveryNoteNumber"))
                    for h in (l.get("heaters") or []):
                        hh = h.get("heater")
                        if isinstance(hh, dict):
                            print("    heater", hh.get("_id"), hh.get("serialNumber"),
                                  "storage_now", hh.get("storage"), "project_now", hh.get("project"))
                        else:
                            print("    heater ref", hh)
                    for s in (l.get("silos") or []):
                        ss = s.get("silo")
                        if isinstance(ss, dict):
                            print("    silo", ss.get("_id"), ss.get("serialNumber"),
                                  "storage_now", ss.get("storage"), "project_now", ss.get("project"))
                        else:
                            print("    silo ref", ss)
                    print("    keys:", sorted(k for k in l.keys() if not k.startswith("_")))
        finally:
            ctx.close()
            browser.close()


main()
