"""ZZ TEST OFFBYONE — is the Second Condition counted once per LINE or once per DEVICE?

Creates one Rental Equipment line with TWO delivered devices, both conditions =
"Warmluftschlauch" (2.00/day, 10%), Second Condition days = 10, and reports the total.
  once per line   -> (20-10)*1.80*2 + 10*1.80          = 36.00 + 18.00 = 54.00
  once per device -> (20-10)*1.80*2 + 2*(10*1.80)      = 36.00 + 36.00 = 72.00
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
PID, TAG, ASOF_UI, ASOF_ISO, N = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
COND = "Warmluftschlauch"

GET = """async ([path])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const r=await fetch('/api'+path,{credentials:'include',headers:h});
  const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,200)};}
}"""

with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--window-size=1920,1080"])
    c = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = c.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    H.select_tenant(pg, "SET")
    pg.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded", timeout=40000)
    pg.wait_for_timeout(6000)
    pg.locator('a[mat-tab-link]:has-text("Fakturierung")').first.click(); pg.wait_for_timeout(4500)
    pg.locator('button[mat-list-item]:has-text("Mietequipment")').first.click(); pg.wait_for_timeout(4500)
    inp = pg.locator('mat-toolbar input[matinput]').first
    inp.click(click_count=3); inp.fill(ASOF_UI); pg.keyboard.press("Tab"); pg.wait_for_timeout(5000)

    pg.locator('mat-toolbar button:has(mat-icon:text-is("add"))').first.click(); pg.wait_for_timeout(3500)
    sel = pg.locator('mat-select[formcontrolname="devices"]').first
    sel.click(); pg.wait_for_timeout(1500)
    opts = pg.locator('mat-option')
    print("devices:", [t.strip() for t in opts.all_inner_texts()])
    opts.nth(0).click(); pg.wait_for_timeout(600)
    opts.nth(1).click(); pg.wait_for_timeout(600)
    pg.keyboard.press("Escape"); pg.wait_for_timeout(1200)

    for fc in ("equipment",):
        s = pg.locator(f'mat-select[formcontrolname="{fc}"]').first
        s.click(); pg.wait_for_timeout(1200)
        o = pg.locator('mat-option')
        for i, t in enumerate(o.all_inner_texts()):
            if COND.lower() in t.lower():
                o.nth(i).click(); break
        pg.wait_for_timeout(1200)
    cb = pg.locator('mat-checkbox:has-text("Zweiter Zustand") input[type="checkbox"]').first
    if cb.get_attribute("aria-checked") != "true":
        cb.click(force=True); pg.wait_for_timeout(1500)
    s = pg.locator('mat-select[formcontrolname="equipmentSecond"]').first
    s.click(); pg.wait_for_timeout(1200)
    o = pg.locator('mat-option')
    for i, t in enumerate(o.all_inner_texts()):
        if COND.lower() in t.lower():
            o.nth(i).click(); break
    pg.wait_for_timeout(1200)
    d = pg.locator('input[formcontrolname="days"]').first
    d.click(click_count=3); d.fill(N); pg.wait_for_timeout(800)
    pg.screenshot(path=str(ART / f"{TAG}-50-twodev-dialog.jpeg"), type="jpeg", quality=65)
    pg.locator('mat-dialog-container button:has-text("Sichern")').first.click(); pg.wait_for_timeout(7000)
    pg.screenshot(path=str(ART / f"{TAG}-51-twodev-table.jpeg"), type="jpeg", quality=65)

    r = pg.evaluate(GET, [f"/billingEquipment?id={PID}&date={ASOF_ISO}"])
    for e in (r.get("json") or {}).get("equipmentForInvoice") or []:
        if not e.get("equipmentSecond"):
            continue
        eq = e.get("equipment") or {}
        print("LINE", {"unit": eq.get("unit"), "price": eq.get("price"), "disc": eq.get("discount"),
                       "qty": e.get("qty"), "days": e.get("days"), "total": e.get("total"),
                       "secondDays": e["equipmentSecond"].get("days")},
              [{"serial": x.get("serial"), "days": x.get("days")} for x in e.get("devices") or []])

    cell = pg.locator('td.cursor-pointer:has-text("Warmluftschlauch")').last
    cell.click(); pg.wait_for_timeout(3000)
    rm = pg.locator('mat-dialog-container button:has-text("Löschen")').first
    if rm.count():
        rm.click(); pg.wait_for_timeout(1500)
        for t in ("Ok", "ok", "Ja", "Yes"):
            bb = pg.locator(f'mat-dialog-container button:has-text("{t}")').first
            if bb.count() and bb.is_visible():
                bb.click(); pg.wait_for_timeout(4000); break
    print("cleaned up")
    b.close()
