"""SILO-2246 DECISIVE TEST v2: set days directly to a 4-digit value.

`days` is a STORED field on each proposal equipment (days: 31), not derived from
startDate/endDate, so widening the date range did nothing. Set it directly.

Requirement after Roman's correction: German format EVERYWHERE on EUR tenants,
so a Days value over 1000 must render 1.234,00 on HKU and 1'234.00 on SET.

This is the honest test of "everywhere": Days is not money, and it is the only
non-money numeric column on a surface that actually has data.

Writes to staging and reverts. Records video and screenshots.
"""
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
VID = OUT / "video"

TARGETS = [("HKU", "6a7b04f285fd8f0dc2d6448f"),
           ("SET", "6a77941585462a8a490a5044")]
NEW_DAYS = 1234


def run(page, tenant, pid):
    switch_tenant(page, tenant)
    props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
    if not props:
        print(f"{tenant}: no proposal")
        return
    prop = props[0]
    changed = []
    for obj in prop.get("objects") or []:
        for e in obj.get("equipments") or []:
            if isinstance(e.get("days"), (int, float)) and e["days"] > 0:
                changed.append((e, e["days"]))
                e["days"] = NEW_DAYS
    if not changed:
        print(f"{tenant}: no equipment with days > 0")
        return

    print(f"\n=== {tenant}: set days -> {NEW_DAYS} on {len(changed)} equipment(s)")
    print("    PUT ->", api(page, "/api/proposal", "PUT", prop)["status"])

    try:
        page.goto("about:blank", wait_until="domcontentloaded")
        page.wait_for_timeout(900)
        page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                  wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(10000)
        page.evaluate("""() => { const t=document.querySelector('table');
                                 if(t) t.scrollIntoView({block:'center'}); }""")
        page.wait_for_timeout(2200)
        page.screenshot(path=str(OUT / f"days1234_{tenant}.jpeg"), quality=82,
                        type="jpeg", full_page=True)

        rows = page.evaluate(
            """() => [...document.querySelectorAll('table tbody tr')]
                 .slice(0,10)
                 .map(tr => [...tr.querySelectorAll('td')]
                    .map(c => (c.innerText||'').trim().slice(0,26)))""")
        for r in rows:
            print("     ", r)

        txt = page.evaluate("() => document.body.innerText")
        print(f"    '1.234' present (German) : {'1.234' in txt}")
        print(f"    \"1'234\" present (Swiss)  : {chr(39).join(['1','234']) in txt}")
        print(f"    '1234' bare present      : {'1234' in txt}")
    finally:
        for e, orig in changed:
            e["days"] = orig
        print("    restored ->", api(page, "/api/proposal", "PUT", prop)["status"])


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=90)
        try:
            login(page)
            for tenant, pid in TARGETS:
                run(page, tenant, pid)
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2246_days1234.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
