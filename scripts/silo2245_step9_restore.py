"""SILO-2245 step 9: put silo 6a76574d85462a8a490a437a back to storage null.

Recon found both QA devices at storage null. This verification seeded that silo
into 6177f698206677654158f94f and it was never consumed by a delivery (the
dialog picked a different silo, 6a76573edccd008a3d2d80a7), so it is still sitting
in the seeded storage. Put it back.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils import silo_qa as Q

SILO = "6a76574d85462a8a490a437a"


def sid(v):
    return v.get("_id") if isinstance(v, dict) else v


def main():
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")
            s = Q.api(page, f"/api/silo?id={SILO}")["json"] or {}
            print("before:", sid(s.get("storage")))
            s["storage"] = None
            print("PUT:", Q.api(page, "/api/silo", method="PUT", body=s)["status"])
            s2 = Q.api(page, f"/api/silo?id={SILO}")["json"] or {}
            print("after :", sid(s2.get("storage")), "(expected None)")
        finally:
            ctx.close()
            browser.close()


main()
