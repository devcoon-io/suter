import sys, json
sys.path.insert(0,'.'); sys.dont_write_bytecode=True
import tests.project_testing.test_silo2246_pdf_number_format as M
from playwright.sync_api import sync_playwright
email,password = M.load_role_credentials("super_user")
with sync_playwright() as p:
    br=p.chromium.launch(headless=True)
    ctx=br.new_context(viewport={"width":1920,"height":1080}); page=ctx.new_page()
    M.A.goto_login(page,M.LOGIN_URL); M.A.fill_credentials(page,email,password)
    M.A.click_login(page); M.A.assert_url_left_login(page)
    print("--- BEFORE tenant switch ---")
    r=M.api(page,"/api/projects"); j=r.get("json")
    print("status",r.get("status"),"type",type(j).__name__,"len",len(j) if hasattr(j,"__len__") else "")
    if isinstance(j,list) and j: print("elem type:", type(j[0]).__name__, repr(j[0])[:200])
    M.switch_tenant(page,"SET")
    print("--- AFTER tenant switch ---")
    r=M.api(page,"/api/projects"); j=r.get("json")
    print("status",r.get("status"),"type",type(j).__name__,"len",len(j) if hasattr(j,"__len__") else "")
    if isinstance(j,list) and j:
        print("elem type:", type(j[0]).__name__)
        print("elem sample:", repr(j[0])[:300])
    br.close()
