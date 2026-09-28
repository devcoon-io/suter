"""SILO-2245 step 3: finish approval (the Confirm click pops a "Select vehicle"
dialog that must be saved), then delete with the new super-admin button and read
the devices back.

Log under test: 6a97afc37b4964b4507b6423 on project 6a859eb273c72c643ad4f754 (SET).
Created by step 2 with NO top-level storage key, because the dialog only renders
the Storage select for returns.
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
LOG_ID = "6a97afc37b4964b4507b6423"
URL = f"{Q.BASE}/projects/kanbanBoard/{PROJECT_ID}?navItem=materialList"
HEATER = "6a76599185462a8a490a4d0f"
SILO = "6a76574d85462a8a490a437a"
SEEDED_STORAGE = "6177f698206677654158f94f"


def shot(page, name):
    p = SHOTS / f"{name}.jpeg"
    page.screenshot(path=str(p), type="jpeg", quality=60)
    print("SHOT", p)


def sid(v):
    return v.get("_id") if isinstance(v, dict) else v


def devices(page, tag):
    h = Q.api(page, f"/api/heater?id={HEATER}")["json"] or {}
    s = Q.api(page, f"/api/silo?id={SILO}")["json"] or {}
    out = {"heater": {"storage": sid(h.get("storage")), "project": sid(h.get("project"))},
           "silo": {"storage": sid(s.get("storage")), "project": sid(s.get("project"))}}
    print(f"[{tag}] heater storage={out['heater']['storage']} project={out['heater']['project']}")
    print(f"[{tag}] silo   storage={out['silo']['storage']} project={out['silo']['project']}")
    return out


def the_log(page):
    r = Q.api(page, f"/api/materialListLogs?id={PROJECT_ID}")
    lst = r["json"] if isinstance(r["json"], list) else []
    for l in lst:
        if l["_id"] == LOG_ID:
            return l
    return None


def main():
    trail = {}
    with sync_playwright() as pw:
        browser, ctx, page = Q.new_page(pw, headless=True)
        try:
            Q.login(page, "super_user")
            Q.switch_tenant(page, "SET")

            l = the_log(page)
            print("log approval now:", l and l.get("approval"),
                  "heaters", len(l.get("heaters") or []), "silos", len(l.get("silos") or []),
                  "storage_key", "storage" in (l or {}))
            trail["log_contents"] = {
                "heaters": [sid(h.get("heater")) for h in (l.get("heaters") or [])],
                "silos": [sid(s.get("silo")) for s in (l.get("silos") or [])],
                "storage_key_present": "storage" in (l or {}),
            }
            print("log heater ids:", trail["log_contents"]["heaters"])
            print("log silo ids:", trail["log_contents"]["silos"])

            page.goto(URL, wait_until="domcontentloaded")
            page.wait_for_timeout(6000)

            from utils.overlay_helper import confirm_abacus_prompt

            if (l or {}).get("approval") not in ("done", "approved"):
                cb = page.locator('button:has-text("Confirm")')
                if cb.count():
                    cb.first.click(force=True)
                    page.wait_for_timeout(3000)
                    # "Select vehicle" dialog
                    sv = page.locator('button:has-text("Save")')
                    print("vehicle-dialog save buttons:", sv.count())
                    if sv.count():
                        sv.first.click(force=True)
                        page.wait_for_timeout(4000)
                    confirm_abacus_prompt(page)
                    page.wait_for_timeout(2500)
                shot(page, "20_after_confirm_saved")
                l = the_log(page)
                print("approval after confirm:", l and l.get("approval"))

            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            ab = page.locator('button:has-text("Approve")')
            print("approve buttons:", ab.count())
            if ab.count():
                ab.first.click(force=True)
                page.wait_for_timeout(4000)
                sv = page.locator('button:has-text("Save")')
                if sv.count():
                    print("post-approve save dialog present")
                    sv.first.click(force=True)
                    page.wait_for_timeout(3000)
                confirm_abacus_prompt(page)
                page.wait_for_timeout(4000)
            shot(page, "21_after_approve")

            l = the_log(page)
            print("approval after approve:", l and l.get("approval"))
            trail["approval"] = l and l.get("approval")
            trail["t2_after_approve"] = devices(page, "t2 after approve")

            Path("/tmp/silo2245_trail3.json").write_text(json.dumps(trail, default=str, indent=2))
        finally:
            ctx.close()
            browser.close()


main()
