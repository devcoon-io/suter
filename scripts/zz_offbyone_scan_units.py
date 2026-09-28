"""Scan SET active projects for proposal conditions whose unit is NOT 'day' + delivery presence."""
import sys, json
sys.dont_write_bytecode = True
sys.path.insert(0, '/Users/romanklym/Code/Work/suter')
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

OUT = "/private/tmp/claude-501/-Users-romanklym-Code-Work-suter/1b95e965-cca2-4c52-88cf-9b251f105ee6/scratchpad"
API = """async ([path])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const r=await fetch('/api'+path,{credentials:'include',headers:h});
  const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,200)};}
}"""

def txt(d):
    if isinstance(d, dict):
        return (d.get("en") or d.get("de") or d.get("fr") or "").replace("\n", " ")[:50]
    return str(d or "")[:50]

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    c = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = c.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    H.select_tenant(pg, 'SET')
    pg.wait_for_timeout(1200)
    projs = json.load(open(OUT + "/active_projects.json"))
    for pr in projs:
        r = pg.evaluate(API, [f"/proposalsByProject?id={pr['id']}"])
        pj = r.get("json") or []
        if not isinstance(pj, list) or not pj:
            print("no proposal", pr["name"][-30:], r.get("status"))
            continue
        conds = []
        for ob in pj[0].get("objects") or []:
            for e in ob.get("equipments") or []:
                if e.get("typeGroup") != "equipment":
                    continue
                conds.append((str(e.get("unit")), e.get("price"),
                              txt((e.get("priceList") or {}).get("invoiceText") if isinstance(e.get("priceList"), dict) else None)))
        odd = [c for c in conds if c[0] != "day"]
        if odd:
            print(f"== {pr['name'][-38:]} start={pr['startDate'][:10]}")
            for c in conds:
                print("    ", c)
    b.close()
