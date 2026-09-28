"""Inspect a SET project: proposal conditions (unit/price) + billing template + equipment lines."""
import sys, json
sys.dont_write_bytecode = True
sys.path.insert(0, '/Users/romanklym/Code/Work/suter')
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

BASE = "https://st.sutertechnologies.com"
PID = sys.argv[1]
DATE = sys.argv[2] if len(sys.argv) > 2 else "2026-08-04T12:00:00.000Z"

API = """async ([path])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const r=await fetch('/api'+path,{credentials:'include',headers:h});
  const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,400)};}
}"""

def txt(d):
    if isinstance(d, dict):
        return (d.get("en") or d.get("de") or d.get("fr") or "").replace("\n", " ")[:60]
    return str(d or "")[:60]

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    ctx = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = ctx.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    H.select_tenant(pg, 'SET')
    pg.wait_for_timeout(1200)

    pr = pg.evaluate(API, [f"/project?id={PID}"])
    proj = pr.get("json") or {}
    print("PROJECT:", proj.get("name"), "| state", proj.get("state"),
          "| startDate", proj.get("startDate"), "| endDate", proj.get("endDate"))
    print("ENGINE:", "NEW" if (proj.get("startDate") or "") >= "2026-07-27" else "OLD")

    props = pg.evaluate(API, [f"/proposalsByProject?id={PID}"])
    pj = props.get("json")
    if isinstance(pj, dict):
        pj = pj.get("proposals") or []
    print("proposals:", len(pj) if isinstance(pj, list) else props)
    if isinstance(pj, list) and pj:
        pr0 = pj[0]
        for ob in pr0.get("objects") or []:
            for e in ob.get("equipments") or []:
                if e.get("typeGroup") != "equipment":
                    continue
                pl = e.get("priceList") if isinstance(e.get("priceList"), dict) else {}
                print(f"  COND unit={str(e.get('unit')):8s} price={str(e.get('price')):>10} "
                      f"disc={e.get('discount')} days={e.get('days')} "
                      f"| {txt(pl.get('invoiceText') or ((e.get('group') or {}) if isinstance(e.get('group'), dict) else {}).get('invoiceText'))}")

    be = pg.evaluate(API, [f"/billingEquipment?id={PID}&date={DATE}"])
    j = be.get("json") or {}
    print("\ninvoicingList:")
    for il in j.get("invoicingList") or []:
        print("  ", {k: il.get(k) for k in ("name", "qty", "days", "startDate", "endDate", "materialId")})
    print("equipmentForInvoice:")
    for e in j.get("equipmentForInvoice") or []:
        eq = e.get("equipment") or {}
        es = e.get("equipmentSecond")
        print("  LINE", {"unit": eq.get("unit"), "price": eq.get("price"), "disc": eq.get("discount"),
                         "qty": e.get("qty"), "days": e.get("days"), "total": e.get("total"),
                         "desc": txt((eq.get("priceList") or {}).get("invoiceText") or (eq.get("group") or {}).get("invoiceText"))})
        for d in e.get("devices") or []:
            print("      dev", {k: d.get(k) for k in ("serial", "qty", "days", "startDate", "endDate", "billedDays")})
        if es:
            print("      SECOND", {"days": es.get("days"), "price": es.get("price"), "disc": es.get("discount"),
                                   "desc": txt((es.get("priceList") or {}).get("invoiceText") or (es.get("group") or {}).get("invoiceText"))})
    print("totalPriceEquipment:", j.get("totalPriceEquipment"), "accumulatedEquipment:", j.get("accumulatedEquipment"))
    b.close()
