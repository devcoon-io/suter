"""SILO-2245 step 7: identify which log the previous delete removed, then delete
the remaining approved RETURN and read the heater back.

Step 6 result needing explanation: two approved logs existed (a delivery and a
return), the heater sat in storage 6459f152f48d5ef2c516b96c (Lager Briner
Hagenbuch) put there by the approved return, one delete was issued, one log
remained, and the heater's storage went to null.

If the log that got deleted was the DELIVERY, that is worse than the ticket's
complaint: deleting an old delivery does not merely fail to restore, it
overwrites a CORRECT storage value that a later return had set, with undefined.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils import silo_qa as Q

SHOTS = Path("/tmp/silo2245")
PROJECT_ID = "6a859eb273c72c643ad4f754"
URL = f"{Q.BASE}/projects/kanbanBoard/{PROJECT_ID}?navItem=materialList"
HEATER = "6a76599185462a8a490a4d0f"
RETURN_LOG = "6a97b1b021204cfe4f0e7320"
RETURN_STORAGE = "6459f152f48d5ef2c516b96c"


def shot(page, n):
    p = SHOTS / f"{n}.jpeg"
    page.screenshot(path=str(p), type="jpeg", quality=60)
    print("SHOT", p)


def sid(v):
    return v.get("_id") if isinstance(v, dict) else v


def main():
    out = {}
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            r = Q.api(page, f"/api/materialListLogs?id={PROJECT_ID}")
            lst = r["json"] if isinstance(r["json"], list) else []
            print("=== logs remaining after step 6's delete ===")
            for l in lst:
                print(" ", l["_id"], l.get("state"), l.get("approval"),
                      "storage", l.get("storage"), "note#", l.get("deliveryNoteNumber"))
            out["remaining"] = [{"id": l["_id"], "state": l.get("state"),
                                 "approval": l.get("approval"),
                                 "storage": l.get("storage")} for l in lst]
            deleted_was = "delivery" if all(l.get("state") != "deliveries" for l in lst) else "return"
            print("=> the log step 6 deleted was the:", deleted_was.upper())
            out["step6_deleted"] = deleted_was

            h = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
            print("heater now: storage", sid(h.get("storage")), "state", h.get("state"))
            out["heater_now"] = sid(h.get("storage"))

            # reseed the heater into the return's storage so deleting the return
            # has a real value to reverse
            h["storage"] = RETURN_STORAGE
            print("reseed PUT:", Q.api(page, "/api/heater", method="PUT", body=h)["status"])
            h2 = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
            print("heater reseeded to:", sid(h2.get("storage")))
            out["heater_reseeded"] = sid(h2.get("storage"))

            page.goto(URL, wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            btns = page.locator('button[aria-label="delete delivery or return"]')
            print("delete buttons:", btns.count())
            shot(page, "60_before_delete_return")
            if btns.count() != 1:
                print("expected exactly one row, aborting")
                return

            btns.first.click(force=True)
            page.wait_for_timeout(2500)
            page.locator('mat-dialog-container button:has-text("Ok")').first.click(force=True)
            page.wait_for_timeout(6000)
            shot(page, "61_after_delete_return")

            r2 = Q.api(page, f"/api/materialListLogs?id={PROJECT_ID}")
            l2 = r2["json"] if isinstance(r2["json"], list) else []
            print("logs now:", len(l2))
            out["return_deleted"] = not any(x["_id"] == RETURN_LOG for x in l2)
            print("return log gone:", out["return_deleted"])

            h3 = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
            print("\nDELETE-A-RETURN RESULT")
            print("  heater storage before delete:", RETURN_STORAGE)
            print("  heater storage after delete :", sid(h3.get("storage")),
                  "(null is CORRECT here: undoing a return puts the device back out on site)")
            out["heater_after_return_delete"] = sid(h3.get("storage"))

            Path("/tmp/silo2245_step7.json").write_text(json.dumps(out, default=str, indent=2))
            print(json.dumps(out, indent=2, default=str))
        finally:
            ctx.close()
            browser.close()


main()
