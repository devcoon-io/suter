import sys, json
sys.path.insert(0,'.'); sys.dont_write_bytecode=True
import tests.project_testing.test_silo2246_pdf_number_format as M
from playwright.sync_api import sync_playwright
email,password = M.load_role_credentials("super_user")
PID="6a7ac06624db42ee1ec3df39"
seen=[]
resp=[]
with sync_playwright() as p:
    br=p.chromium.launch(headless=True)
    ctx=br.new_context(viewport={"width":1920,"height":1080}); page=ctx.new_page()
    def on_resp(r):
        if "/api/" in r.url and r.request.method=="GET":
            resp.append(r)
    page.on("response", on_resp)
    M.A.goto_login(page,M.LOGIN_URL); M.A.fill_credentials(page,email,password)
    M.A.click_login(page); M.A.assert_url_left_login(page)
    M.switch_tenant(page,"SET")
    resp.clear()
    page.goto(f"{M.BASE}/projects/kanbanBoard/{PID}?navItem=invoicing",
              wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(18000)
    print("=== GET /api calls on INVOICING tab ===")
    for r in resp:
        print("  ", r.status, r.url.replace(M.BASE,""))
    # dump anything that looks like invoice/billing
    for r in resp:
        u=r.url.replace(M.BASE,"")
        if any(k in u for k in ("invoice","billing","proposal","priceStructure")):
            try: body=r.json()
            except Exception: continue
            print(f"===== {u} =====")
            print(json.dumps(body, indent=2)[:3000])
    br.close()
