import sys, json
sys.path.insert(0,'.'); sys.dont_write_bytecode=True
import tests.project_testing.test_silo2246_pdf_number_format as M
from playwright.sync_api import sync_playwright
email,password = M.load_role_credentials("super_user")
PID="6a779cfa1d83bfb565d5c0b9"
def walk(o, pre="", depth=0):
    if depth>3: return
    if isinstance(o,dict):
        for k,v in list(o.items())[:40]:
            if isinstance(v,(dict,list)):
                n=len(v)
                print(f"{pre}{k}: {type(v).__name__}[{n}]")
                if isinstance(v,list) and v and isinstance(v[0],dict):
                    walk(v[0], pre+"    ", depth+1)
                elif isinstance(v,dict):
                    walk(v, pre+"    ", depth+1)
            else:
                print(f"{pre}{k} = {v!r}"[:150])
with sync_playwright() as p:
    br=p.chromium.launch(headless=True)
    ctx=br.new_context(viewport={"width":1920,"height":1080}); page=ctx.new_page()
    M.A.goto_login(page,M.LOGIN_URL); M.A.fill_credentials(page,email,password)
    M.A.click_login(page); M.A.assert_url_left_login(page)
    M.switch_tenant(page,"SET")
    r=M.api(page,f"/api/billingByProject?id={PID}&date=2026-09-01")
    print("status:", r.get("status"))
    j=r.get("json")
    print("TYPE:", type(j).__name__)
    walk(j if isinstance(j,dict) else {"root":j})
    open("/tmp/billing_sample.json","w").write(json.dumps(j, indent=2)[:200000])
    br.close()
