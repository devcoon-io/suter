"""ZZ TEST OFFBYONE — create ONE approved delivery note on an existing Active SET project.

usage: zz_offbyone_deliver.py <projectId> <dd.mm.yyyy> <tag>
German UI (the staging account's language is German).
"""
import sys, json
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

BASE = "https://st.sutertechnologies.com"
ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/rental_offbyone")
ART.mkdir(parents=True, exist_ok=True)

PID = sys.argv[1]
DATE = sys.argv[2]
TAG = sys.argv[3]

API = """async ([path])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const r=await fetch('/api'+path,{credentials:'include',headers:h});
  const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,300)};}
}"""


def shot(pg, name):
    pg.screenshot(path=str(ART / f"{name}.jpeg"), type="jpeg", quality=65)


with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--window-size=1920,1080"])
    c = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = c.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    print("tenant:", H.select_tenant(pg, "SET"))
    pg.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded", timeout=40000)
    pg.wait_for_timeout(6000)

    tab = pg.locator('a[mat-tab-link]:has-text("Equipmentliste"), '
                     'a[mat-tab-link]:has-text("Material List")').first
    tab.wait_for(state="visible", timeout=20000)
    tab.click()
    pg.wait_for_timeout(4000)
    print("on material list tab")

    pg.locator('mat-icon:has-text("local_shipping")').first.click()
    pg.wait_for_timeout(3500)

    emp = pg.locator('mat-select[formcontrolname="employee"]').first
    emp.wait_for(state="visible", timeout=15000)
    emp.click(); pg.wait_for_timeout(1200)
    pg.locator('mat-option').first.click(); pg.wait_for_timeout(1200)

    pg.locator('mat-icon:has-text("add_circle")').first.click()
    pg.wait_for_timeout(2500)

    di = pg.locator('input[formcontrolname="date"][matinput]').first
    di.wait_for(state="visible", timeout=10000)
    di.click(click_count=3); pg.wait_for_timeout(300)
    di.fill(DATE); pg.wait_for_timeout(1500)

    ai = pg.locator('input[matinput][role="combobox"][aria-autocomplete="list"]').first
    ai.click(); pg.wait_for_timeout(1500)
    opts = pg.locator('mat-option')
    print("device options:", opts.count(), opts.all_inner_texts()[:6])
    opts.first.click(); pg.wait_for_timeout(1200)

    q = pg.locator('input[matinput][type="number"]').first
    q.click(click_count=3); q.fill("1"); pg.wait_for_timeout(800)

    shot(pg, f"{TAG}-01-delivery-dialog")
    sv = pg.locator('button:has-text("Sichern"), button:has-text("save")').first
    sv.click(); pg.wait_for_timeout(5000)
    shot(pg, f"{TAG}-02-after-save")

    # any follow-up confirm / vehicle dialog
    for txt in ("Bestätigen", "confirm"):
        bb = pg.locator(f'button:has-text("{txt}")').first
        if bb.count() and bb.is_visible():
            bb.click(); pg.wait_for_timeout(2500)
            break
    v = pg.locator('mat-select[name="vehicle"]').first
    if v.count() and v.is_visible():
        v.click(); pg.wait_for_timeout(1000)
        pg.locator('mat-option').first.click(); pg.wait_for_timeout(800)
        pg.locator('button:has-text("Sichern"), button:has-text("save")').first.click()
        pg.wait_for_timeout(3000)
    pg.wait_for_timeout(2000)
    shot(pg, f"{TAG}-03-material-list")

    r = pg.evaluate(API, [f"/billingEquipment?id={PID}&date=2026-08-23T12:00:00.000Z"])
    j = r.get("json") or {}
    print("invoicingList:", json.dumps(j.get("invoicingList"), default=str)[:600])
    b.close()
