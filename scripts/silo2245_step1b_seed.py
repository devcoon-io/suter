"""SILO-2245 step 1b: put the two QA devices back into a real storage so the
delete-restore can actually be observed.

Both QA-WL-1 (heater 6a76599185462a8a490a4d0f) and QA-SILO-1 (silo
6a76574d85462a8a490a437a) currently sit with storage = null, which is the
stranded state left behind by earlier delivery tests. A device with no storage
cannot demonstrate a restore either way, so seed them first.

Target storage: 6177f698206677654158f94f, the one the existing SET return logs
use. Read the value back after the write.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils import silo_qa as Q

STORAGE = "6177f698206677654158f94f"
HEATER = "6a76599185462a8a490a4d0f"
SILO = "6a76574d85462a8a490a437a"


def main():
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            sts = Q.api(page, "/api/storages")
            names = {s["_id"]: s.get("name") for s in (sts["json"] or [])}
            print("target storage:", STORAGE, names.get(STORAGE))

            h = Q.api(page, f"/api/heater?id={HEATER}")
            print("heater GET", h["status"])
            hj = h["json"] or {}
            print("  heater before:", hj.get("serialNr") or hj.get("serial"), "storage", hj.get("storage"),
                  "state", hj.get("state"))

            s = Q.api(page, f"/api/silo?id={SILO}")
            print("silo GET", s["status"])
            sj = s["json"] or {}
            print("  silo before:", sj.get("serialNr") or sj.get("serial"), "storage", sj.get("storage"),
                  "state", sj.get("state"))

            hj["storage"] = STORAGE
            r = Q.api(page, "/api/heater", method="PUT", body=hj)
            print("heater PUT", r["status"])

            sj["storage"] = STORAGE
            r = Q.api(page, "/api/silo", method="PUT", body=sj)
            print("silo PUT", r["status"])

            h2 = (Q.api(page, f"/api/heater?id={HEATER}")["json"] or {})
            s2 = (Q.api(page, f"/api/silo?id={SILO}")["json"] or {})
            print("READ BACK heater storage:", h2.get("storage"), names.get(str(h2.get("storage"))))
            print("READ BACK silo   storage:", s2.get("storage"), names.get(str(s2.get("storage"))))
        finally:
            ctx.close()
            browser.close()


main()
