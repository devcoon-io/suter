"""ZZ TEST OFFBYONE — the production shape: a NON-day (per-litre) condition + Second Condition.

No SET offer carries a non-day equipment condition, so the line is created through the real
"Equipment zuordnen" dialog and then its equipment.unit is switched from 'day' to 'l' with the
same POST /api/billingTemplate call the dialog itself uses. Everything else (rental, price,
discount, entered days) is untouched.

usage: zz_offbyone_litre.py <projectId> <tag> <asOfUi> <asOfIso> <N,N,...>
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
PID, TAG, ASOF_UI, ASOF_ISO = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
NS = [int(x) for x in sys.argv[5].split(",")]
COND = "Warmluftschlauch"

GET = """async ([path])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const r=await fetch('/api'+path,{credentials:'include',headers:h});
  const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,300)};}
}"""

POST = """async ([path,body])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const r=await fetch('/api'+path,{method:'POST',credentials:'include',headers:h,body:JSON.stringify(body)});
  const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,300)};}
}"""


def shot(pg, n):
    pg.screenshot(path=str(ART / f"{n}.jpeg"), type="jpeg", quality=65)


def open_screen(pg):
    pg.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded", timeout=40000)
    pg.wait_for_timeout(6000)
    pg.locator('a[mat-tab-link]:has-text("Fakturierung")').first.click()
    pg.wait_for_timeout(4500)
    pg.locator('button[mat-list-item]:has-text("Mietequipment")').first.click()
    pg.wait_for_timeout(4500)
    inp = pg.locator('mat-toolbar input[matinput]').first
    inp.click(click_count=3); pg.wait_for_timeout(300)
    inp.fill(ASOF_UI); pg.wait_for_timeout(400)
    pg.keyboard.press("Tab"); pg.wait_for_timeout(5000)


def pick(pg, fc, want=None, index=0, multiple=False):
    s = pg.locator(f'mat-select[formcontrolname="{fc}"]').first
    s.wait_for(state="visible", timeout=10000)
    s.click(); pg.wait_for_timeout(1500)
    opts = pg.locator('mat-option'); texts = opts.all_inner_texts()
    t = index
    if want:
        for i, x in enumerate(texts):
            if want.lower() in x.lower():
                t = i; break
    opts.nth(t).click(); pg.wait_for_timeout(1200)
    if multiple:
        pg.keyboard.press("Escape"); pg.wait_for_timeout(1000)


def create_line(pg, n):
    btn = pg.locator('mat-toolbar button:has(mat-icon:text-is("add"))').first
    btn.click(); pg.wait_for_timeout(3500)
    pick(pg, "devices", index=0, multiple=True)
    pick(pg, "equipment", want=COND)
    cb = pg.locator('mat-checkbox:has-text("Zweiter Zustand") input[type="checkbox"]').first
    if cb.get_attribute("aria-checked") != "true":
        cb.click(force=True); pg.wait_for_timeout(1500)
    pick(pg, "equipmentSecond", want=COND)
    d = pg.locator('input[formcontrolname="days"]').first
    d.click(click_count=3); pg.wait_for_timeout(200); d.fill(str(n)); pg.wait_for_timeout(800)
    shot(pg, f"{TAG}-40-litre-dialog-days-{n}")
    pg.locator('mat-dialog-container button:has-text("Sichern")').first.click()
    pg.wait_for_timeout(6000)


def set_unit(pg, unit):
    r = pg.evaluate(GET, [f"/billingTemplate?id={PID}"])
    tpl = r.get("json")
    if not tpl:
        print("no template", r); return None
    hit = 0
    for e in tpl.get("equipments") or []:
        if e.get("equipmentSecond"):
            if e.get("equipment"):
                e["equipment"]["unit"] = unit
            e["equipmentSecond"]["unit"] = unit
            hit += 1
    pr = pg.evaluate(POST, ["/billingTemplate", tpl])
    print(f"   set unit={unit} on {hit} line(s), POST status", pr.get("status"))
    return hit


def read(pg):
    r = pg.evaluate(GET, [f"/billingEquipment?id={PID}&date={ASOF_ISO}"])
    j = r.get("json") or {}
    out = []
    for e in j.get("equipmentForInvoice") or []:
        if not e.get("equipmentSecond"):
            continue
        eq = e.get("equipment") or {}
        es = e.get("equipmentSecond")
        out.append({"unit": eq.get("unit"), "price": eq.get("price"), "discount": eq.get("discount"),
                    "qty": e.get("qty"), "days": e.get("days"), "total": e.get("total"),
                    "secondDays": es.get("days"), "secondPrice": es.get("price"),
                    "secondDiscount": es.get("discount"),
                    "devices": [{"serial": d.get("serial"), "days": d.get("days")} for d in e.get("devices") or []]})
    return r.get("status"), out


RES = []
with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--window-size=1920,1080"])
    c = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = c.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    H.select_tenant(pg, "SET")
    open_screen(pg)

    for n in NS:
        print(f"-- litre run, entered days = {n}")
        create_line(pg, n)
        st, before = read(pg)
        print("   as unit=day :", json.dumps(before, default=str))
        set_unit(pg, "l")
        pg.reload(); pg.wait_for_timeout(6000)
        open_screen(pg)
        shot(pg, f"{TAG}-41-litre-table-days-{n}")
        st2, after = read(pg)
        print("   as unit=l   :", json.dumps(after, default=str))
        RES.append({"entered": n, "asDay": before, "asLitre": after})

        # remove the line again before the next N
        cell = pg.locator('td.cursor-pointer:has-text("Warmluftschlauch")').last
        cell.click(); pg.wait_for_timeout(3000)
        rm = pg.locator('mat-dialog-container button:has-text("Löschen")').first
        if rm.count():
            rm.click(); pg.wait_for_timeout(1500)
            for t in ("Ok", "ok", "Ja", "Yes"):
                bb = pg.locator(f'mat-dialog-container button:has-text("{t}")').first
                if bb.count() and bb.is_visible():
                    bb.click(); pg.wait_for_timeout(4000); break
        pg.wait_for_timeout(2000)
        open_screen(pg)

    (ART / f"{TAG}-litre-results.json").write_text(json.dumps(RES, indent=1, default=str))
    print("\n=== LITRE SUMMARY", TAG, "===")
    for r in RES:
        for l in r["asLitre"]:
            eff = (l["price"] or 0) * (100 - (l["discount"] or 0)) / 100
            print(f" entered={r['entered']:>4} unit={l['unit']} price={l['price']} disc={l['discount']} "
                  f"total={l['total']} impliedUnits={(l['total']/eff) if eff else None}")
    b.close()
