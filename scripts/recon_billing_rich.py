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
    M.switch_tenant(page,"SET")
    projects=(M.api(page,"/api/projects").get("json") or [])
    cands=[pr for pr in projects if pr.get("state") in ("postProcessing","active","invoicing")]
    print("candidates:", len(cands))
    rich=[]
    for pr in cands[:35]:
        r=M.api(page,f"/api/billingByProject?id={pr['_id']}&date=2026-09-01")
        j=r.get("json")
        if not isinstance(j,dict): continue
        ml=j.get("materialList") or {}
        counts={k:len(v) for k,v in ml.items() if isinstance(v,list) and v}
        tot=sum(counts.values())
        if tot:
            rich.append((tot,pr["_id"],pr.get("name"),pr.get("state"),counts))
    rich.sort(reverse=True)
    print("=== projects with material lines ===")
    for tot,pid,name,st,counts in rich[:10]:
        print(f"  {tot:3d} lines  {pid}  {st:15s} {str(name)[:40]}  {counts}")
    if rich:
        pid=rich[0][1]
        j=M.api(page,f"/api/billingByProject?id={pid}&date=2026-09-01").get("json")
        ml=j.get("materialList")
        for cat,items in ml.items():
            if isinstance(items,list) and items:
                print(f"--- {cat} sample keys ---")
                print(json.dumps(items[0], indent=2)[:2500])
                break
    br.close()
