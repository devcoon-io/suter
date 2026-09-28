import sys, json
sys.path.insert(0,'.'); sys.dont_write_bytecode=True
import tests.project_testing.test_silo2246_pdf_number_format as M
from utils import auth_helper as A
from playwright.sync_api import sync_playwright
email,password = M.load_role_credentials("super_user")
with sync_playwright() as p:
    br=p.chromium.launch(headless=True)
    ctx=br.new_context(viewport={"width":1920,"height":1080}); page=ctx.new_page()
    A.goto_login(page,M.LOGIN_URL); A.fill_credentials(page,email,password)
    A.click_login(page); A.assert_url_left_login(page)
    print("url after login:", page.url)
    print("TENANT_SELECT_TRIGGER =", repr(A.TENANT_SELECT_TRIGGER))
    trig=page.locator(A.TENANT_SELECT_TRIGGER)
    print("trigger count:", trig.count())
    trig.first.click(); page.wait_for_timeout(1500)
    opts=page.locator("mat-option")
    print("options visible:", opts.count(), [opts.nth(i).inner_text().strip()[:20] for i in range(min(opts.count(),10))])
    page.locator("mat-option:has-text('SET')").first.click(force=True)
    for wait in (3000,3000,3000,3000):
        page.wait_for_timeout(wait)
        r=M.api(page,"/api/projects"); j=r.get("json")
        print("  after +%dms: status=%s n=%s" % (wait, r.get("status"), len(j) if isinstance(j,list) else type(j).__name__))
    br.close()
