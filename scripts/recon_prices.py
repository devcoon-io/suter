import sys, json
sys.path.insert(0,'.'); sys.dont_write_bytecode=True
import tests.project_testing.test_silo2246_pdf_number_format as M
from playwright.sync_api import sync_playwright
email,password = M.load_role_credentials("super_user")
PID="6a7ac06624db42ee1ec3df39"
with sync_playwright() as p:
    br=p.chromium.launch(headless=True)
    ctx=br.new_context(viewport={"width":1920,"height":1080}); page=ctx.new_page()
    M.A.goto_login(page,M.LOGIN_URL); M.A.fill_credentials(page,email,password)
    M.A.click_login(page); M.A.assert_url_left_login(page)
    M.switch_tenant(page,"SET")
    r=M.api(page,f"/api/billingByProject?id={PID}&date=2026-09-01")
    j=r.get("json")
    print("status", r.get("status"), "keys:", sorted(j.keys()) if isinstance(j,dict) else type(j))
    # hunt for any numeric price-bearing structures anywhere in the doc
    hits=[]
    def hunt(o, path=""):
        if isinstance(o,dict):
            ks=set(o.keys())
            if ks & {"price","unitPrice","amount","total","quantity","days"}:
                hits.append((path, {k:o.get(k) for k in ("name","price","unitPrice","amount","total","quantity","days","discount") if k in o}))
            for k,v in o.items(): hunt(v, path+"/"+k)
        elif isinstance(o,list):
            for i,v in enumerate(o[:6]): hunt(v, path+f"[{i}]")
    hunt(j)
    print(f"=== {len(hits)} price-bearing nodes ===")
    for path,d in hits[:40]: print(" ", path, "->", d)
    # also the proposal, which is where offer arithmetic lives
    pr=M.api(page,f"/api/proposalsByProject?id={PID}")
    pj=pr.get("json")
    print("proposals:", type(pj).__name__, len(pj) if hasattr(pj,"__len__") else "")
    if isinstance(pj,list) and pj:
        print("proposal[0] keys:", sorted(pj[0].keys()))
        open("/tmp/proposal_sample.json","w").write(json.dumps(pj[0], indent=2))
    br.close()
