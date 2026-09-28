"""Poll billingEquipment for a project (retries) and dump the equipment lines."""
import sys, json
sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

PID = sys.argv[1]
ASOF = sys.argv[2] if len(sys.argv) > 2 else "2026-08-23T12:00:00.000Z"
N = int(sys.argv[3]) if len(sys.argv) > 3 else 3

API = """async ([path])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const t0=Date.now();
  const r=await fetch('/api'+path,{credentials:'include',headers:h});
  const t=await r.text();
  try{return {status:r.status,ms:Date.now()-t0,json:JSON.parse(t)};}
  catch(e){return {status:r.status,ms:Date.now()-t0,text:t.slice(0,200)};}
}"""

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    c = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = c.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    H.select_tenant(pg, "SET")
    pg.wait_for_timeout(1000)
    ml = pg.evaluate(API, [f"/materialListLogs?id={PID}"])
    print("materialListLogs status", ml.get("status"), str(ml.get("json"))[:400])
    for i in range(N):
        r = pg.evaluate(API, [f"/billingEquipment?id={PID}&date={ASOF}"])
        print(f"try{i} status={r.get('status')} ms={r.get('ms')}")
        if r.get("status") == 200:
            j = r.get("json") or {}
            print("invoicingList:", json.dumps(j.get("invoicingList"), default=str)[:700])
            for e in j.get("equipmentForInvoice") or []:
                eq = e.get("equipment") or {}
                print("  LINE", {"unit": eq.get("unit"), "price": eq.get("price"), "disc": eq.get("discount"),
                                 "qty": e.get("qty"), "days": e.get("days"), "total": e.get("total")},
                      [{"serial": d.get("serial"), "days": d.get("days"),
                        "start": str(d.get("startDate"))[:10], "end": str(d.get("endDate"))[:10]}
                       for d in e.get("devices") or []])
            break
        pg.wait_for_timeout(4000)
    b.close()
