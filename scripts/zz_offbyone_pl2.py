import sys, json
sys.dont_write_bytecode = True
sys.path.insert(0, '/Users/romanklym/Code/Work/suter')
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

API = """async ([path])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const r=await fetch('/api'+path,{credentials:'include',headers:h});
  const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,300)};}
}"""

def walk(node, depth=0, out=None):
    """Collect dicts that look like price-list positions."""
    if out is None:
        out = []
    if isinstance(node, dict):
        if "unit" in node and ("description" in node or "invoiceText" in node):
            out.append(node)
        for v in node.values():
            walk(v, depth + 1, out)
    elif isinstance(node, list):
        for v in node:
            walk(v, depth + 1, out)
    return out

def txt(d):
    if isinstance(d, dict):
        return (d.get("de") or d.get("en") or d.get("fr") or "").replace("\n", " ")[:60]
    return str(d or "")[:60]

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    c = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = c.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    H.select_tenant(pg, 'SET')
    pg.wait_for_timeout(1200)
    r = pg.evaluate(API, ["/priceLists"])
    j = r.get("json")
    print("top type:", type(j), "len", len(j) if isinstance(j, (list, dict)) else "")
    if isinstance(j, list):
        print("elem types:", [type(x).__name__ for x in j][:12])
    items = walk(j)
    print("positions found:", len(items))
    import collections
    print("units:", dict(collections.Counter(str(i.get("unit")) for i in items)))
    for i in items:
        d = txt(i.get("description"))
        u = str(i.get("unit"))
        if u != "day" or "lyk" in d.lower() or "lyc" in d.lower():
            print(f"  unit={u:8s} class={str(i.get('class')):16s} price={str(i.get('price')):>8} | {d}")
    b.close()
