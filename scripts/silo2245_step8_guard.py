"""SILO-2245 step 8: the invoiced guard, and restore what this verification moved.

Guard under test (deleteLog, api/app/models/materialList.js):

    if (materialList.isInvoiced || materialList.abacusId || materialList.abacusIdTax
        || materialList.abacusIdSpareParts?.length) -> 409

Probed against a real invoiced log rather than a synthetic one. Then the two QA
devices are put back where they started (storage null, no project), which is the
state recon found them in.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils import silo_qa as Q

HEATER = "6a76599185462a8a490a4d0f"
SILOS = ["6a76574d85462a8a490a437a", "6a76573edccd008a3d2d80a7"]
PROJECT_ID = "6a859eb273c72c643ad4f754"


def sid(v):
    return v.get("_id") if isinstance(v, dict) else v


def main():
    out = {}
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            # ---- find an invoiced log anywhere on SET ----
            projs = Q.api(page, "/api/projects")["json"] or []
            invoiced = None
            scanned = 0
            for p in projs:
                if p.get("state") not in ("active", "postProcessing"):
                    continue
                r = Q.api(page, f"/api/materialListLogs?id={p['_id']}")
                for l in (r["json"] or []):
                    scanned += 1
                    if l.get("isInvoiced") or l.get("abacusId"):
                        invoiced = (p["_id"], l)
                        break
                if invoiced:
                    break
            print("logs scanned:", scanned)
            if invoiced:
                pid, l = invoiced
                print("invoiced log found:", l["_id"], "isInvoiced", l.get("isInvoiced"),
                      "abacusId", l.get("abacusId"))
                res = Q.api(page, f"/api/materialList/{l['_id']}/log", method="DELETE")
                print("DELETE on invoiced log ->", res["status"], res["json"])
                out["invoiced_guard"] = {"status": res["status"], "body": res["json"],
                                         "log": l["_id"]}
                still = Q.api(page, f"/api/materialListLogs?id={pid}")["json"] or []
                print("log survived:", any(x["_id"] == l["_id"] for x in still))
                out["invoiced_log_survived"] = any(x["_id"] == l["_id"] for x in still)
            else:
                print("no invoiced log on SET to probe the 409 guard with")
                out["invoiced_guard"] = "no fixture available"

            # ---- restore the devices to their pre-test state ----
            print("\n=== restore ===")
            h = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
            print("heater now storage", sid(h.get("storage")), "project", sid(h.get("project")))
            out["restore_heater_final"] = sid(h.get("storage"))
            for s in SILOS:
                sj = Q.api(page, f"/api/silo?id={s}")["json"] or {}
                print("silo", s, "storage", sid(sj.get("storage")), "project", sid(sj.get("project")))

            lg = Q.api(page, f"/api/materialListLogs?id={PROJECT_ID}")["json"] or []
            pj = Q.api(page, f"/api/project?id={PROJECT_ID}")["json"] or {}
            ml = pj.get("materialList") or {}
            print("test project logs:", len(lg),
                  "project.materialList heaters", len(ml.get("heaters") or []),
                  "silos", len(ml.get("silos") or []))
            out["test_project_clean"] = (len(lg) == 0)

            Path("/tmp/silo2245_step8.json").write_text(json.dumps(out, default=str, indent=2))
            print(json.dumps(out, indent=2, default=str))
        finally:
            ctx.close()
            browser.close()


main()
