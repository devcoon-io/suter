"""Approve the delivery note on a project's Equipmentliste tab, then report invoicingList."""
import sys, json
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

BASE = "https://st.sutertechnologies.com"
ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/rental_offbyone")
PID = sys.argv[1]
TAG = sys.argv[2]
ASOF = sys.argv[3] if len(sys.argv) > 3 else "2026-08-23T12:00:00.000Z"

API = """async ([path])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const r=await fetch('/api'+path,{credentials:'include',headers:h});
  const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,300)};}
}"""

with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--window-size=1920,1080"])
    c = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = c.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    H.select_tenant(pg, "SET")
    pg.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded", timeout=40000)
    pg.wait_for_timeout(6000)
    pg.locator('a[mat-tab-link]:has-text("Equipmentliste")').first.click()
    pg.wait_for_timeout(4000)

    ap = pg.locator('button:has-text("Approve"), button:has-text("Genehmigen"), '
                    'button:has-text("Freigeben")').first
    print("approve buttons:", ap.count())
    if ap.count():
        ap.click(); pg.wait_for_timeout(3000)
        for t in ("Ok", "ok", "Ja", "Yes", "Bestätigen"):
            btn = pg.locator(f'button:has-text("{t}")').first
            if btn.count() and btn.is_visible():
                btn.click(); pg.wait_for_timeout(2500)
                break
    pg.wait_for_timeout(3000)
    pg.screenshot(path=str(ART / f"{TAG}-04-approved.jpeg"), type="jpeg", quality=65)

    r = pg.evaluate(API, [f"/billingEquipment?id={PID}&date={ASOF}"])
    j = r.get("json") or {}
    print("status", r.get("status"))
    print("invoicingList:", json.dumps(j.get("invoicingList"), default=str)[:800])
    tmpl = (j.get("billingTemplate") or {}).get("equipments") or []
    print("template lines:", len(tmpl))
    for e in j.get("equipmentForInvoice") or []:
        print("  LINE", {"unit": (e.get("equipment") or {}).get("unit"),
                         "price": (e.get("equipment") or {}).get("price"),
                         "qty": e.get("qty"), "days": e.get("days"), "total": e.get("total")},
              [{"serial": d.get("serial"), "days": d.get("days")} for d in e.get("devices") or []])
    b.close()
