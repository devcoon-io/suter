import sys, json, re
sys.path.insert(0,'.'); sys.dont_write_bytecode=True
import tests.project_testing.test_silo2246_pdf_number_format as M
from playwright.sync_api import sync_playwright
email,password = M.load_role_credentials("super_user")
PID="6a779cfa1d83bfb565d5c0b9"
seen=[]
with sync_playwright() as p:
    br=p.chromium.launch(headless=True)
    ctx=br.new_context(viewport={"width":1920,"height":1080}); page=ctx.new_page()
    page.on("request", lambda r: seen.append((r.method, r.url)) if "/api/" in r.url else None)
    M.A.goto_login(page,M.LOGIN_URL); M.A.fill_credentials(page,email,password)
    M.A.click_login(page); M.A.assert_url_left_login(page)
    M.switch_tenant(page,"SET")
    seen.clear()
    # open the billing sidebar exactly as the ticket links do
    page.goto(f"{M.BASE}/projects/kanbanBoard/{PID}?navItem=proposal&sideBar=billing",
              wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(15000)
    print("=== API CALLS ON BILLING VIEW ===")
    for meth,url in dict.fromkeys(seen):
        print(f"  {meth} {url.replace(M.BASE,'')}")
    br.close()
