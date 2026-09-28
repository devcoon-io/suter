"""SILO-2246 CORRECTED SCOPE, browser proof with video.

The global Time Sheet list (/projects/timeSheetsApproval) is the right surface:
columns Date, Project, Project Manager, Application, Work time, Travel time,
Billable, Price, Discount, Approval. On HKU it reads "0 of 0", so there is
nothing to observe. That is a DATA GAP, not a pass.

So create the condition: POST a timesheet with 1234.5 work hours on HKU (EUR)
and on SET (CHF), then read the rendered Work time cell in the browser.

Requirement after Roman's correction: EVERYTHING converts on EUR tenants, so
    HKU must render 1.234,50
    SET must render 1'234.50

Records video and screenshots. Writes to staging and deletes what it creates.
"""
import json
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
VID = OUT / "video"


def shot(page, name):
    p = OUT / f"{name}.jpeg"
    page.screenshot(path=str(p), quality=78, type="jpeg", full_page=True)
    print(f"      [shot] {p.name}")


def explore(page, tenant):
    switch_tenant(page, tenant)
    print(f"\n=== {tenant} ===")
    # what does an existing timesheet look like? SET is the data-rich tenant.
    r = api(page, "/api/timeSheets?limit=5")
    print(f"   GET /api/timeSheets -> {r['status']}")
    data = r["json"]
    if isinstance(data, dict):
        data = data.get("data") or data.get("timeSheets") or []
    if data:
        ts = data[0]
        print("   keys:", list(ts.keys())[:26])
        for k in ("workTime", "travelTime", "hours", "price", "date",
                  "billable", "project", "_id"):
            if k in ts:
                v = ts[k]
                print(f"      {k}: {json.dumps(v)[:90] if isinstance(v,(dict,list)) else v}")
    else:
        print("   no timesheets returned")
    return data


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=90)
        try:
            login(page)
            for tenant in ("SET", "HKU"):
                explore(page, tenant)
                page.goto(f"{BASE}/projects/timeSheetsApproval",
                          wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(7000)
                txt = page.evaluate("() => document.body.innerText")
                rows = page.evaluate(
                    """() => [...document.querySelectorAll('tbody tr')]
                         .slice(0,6)
                         .map(tr => [...tr.querySelectorAll('td')]
                            .map(c => (c.innerText||'').trim()))""")
                print(f"   list rows: {len(rows)}")
                for r_ in rows[:5]:
                    print("     ", r_)
                shot(page, f"tslist_{tenant}")
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2246_tslist.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
