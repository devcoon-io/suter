import sys, json, re
sys.path.insert(0,'.'); sys.dont_write_bytecode=True
import tests.project_testing.test_silo2246_pdf_number_format as M
from playwright.sync_api import sync_playwright
email,password = M.load_role_credentials("super_user")
with sync_playwright() as p:
    br=p.chromium.launch(headless=True)
    ctx=br.new_context(viewport={"width":1920,"height":1080}); page=ctx.new_page()
    M.A.goto_login(page,M.LOGIN_URL); M.A.fill_credentials(page,email,password)
    M.A.click_login(page); M.A.assert_url_left_login(page)
    M.switch_tenant(page,"SET")
    projects=(M.api(page,"/api/projects").get("json") or [])
    print("SET projects:", len(projects))
    states={}
    for pr in projects: states[pr.get("state")]=states.get(pr.get("state"),0)+1
    print("states:", states)
    target=None
    for want in ("postProcessing","invoicing","active","ordered"):
        for pr in projects:
            if pr.get("state")==want: target=pr; break
        if target: break
    if not target and projects: target=projects[0]
    print("target:", target and target.get("_id"), target and target.get("state"))
    if target:
        print("LIST KEYS:", sorted(target.keys()))
        det=M.api(page,"/api/projects/"+target["_id"])
        j=det.get("json")
        print("detail status:", det.get("status"))
        if isinstance(j,dict):
            print("DETAIL KEYS:", sorted(j.keys()))
            for k,v in sorted(j.items()):
                if isinstance(v,list) and v and isinstance(v[0],dict):
                    print("  LIST", k, "n=",len(v), "sample keys:", sorted(v[0].keys())[:25])
    br.close()
