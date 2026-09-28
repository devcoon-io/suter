"""Smoke check for the SILO test channel.

Logs into staging as super_user, confirms the session is live, switches to a
tenant, and reports which build the client is running. Read-only: it creates
nothing and changes nothing. Used to prove the harness works before any
ticket verification runs.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, load_role_credentials
from utils import auth_helper as A

BASE = "https://st.sutertechnologies.com"
OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "qa_channel_smoke"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    email, password = load_role_credentials("super_user")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = ctx.new_page()

        A.goto_login(page, LOGIN_URL)
        A.assert_login_form(page)
        A.fill_credentials(page, email, password)
        A.click_login(page)
        A.assert_url_left_login(page)
        A.assert_logout_visible(page)
        print("LOGIN OK ->", page.url)

        bundle = page.evaluate(
            "() => [...document.querySelectorAll('script[src]')]"
            ".map(s => s.src).filter(s => s.includes('main.')).join(',')"
        )
        print("BUNDLE:", bundle)

        # Does the deployed build carry the SILO-2237 archiving guard?
        has_guard = page.evaluate(
            "async () => {"
            " const r = await fetch('/main.563dec2cf4f53888.js');"
            " const t = await r.text();"
            " return {confirmAndArchive: t.includes('confirmAndArchive'),"
            "         buildUsageMessage: t.includes('buildUsageMessage'),"
            "         sepEUR: t.includes('\"EUR\"===this.currencyService.value')};"
            "}"
        )
        print("BUILD MARKERS:", has_guard)

        # Tenants visible to this user
        page.locator(A.TENANT_SELECT_TRIGGER).first.click()
        page.wait_for_timeout(1200)
        tenants = page.locator("mat-option").all_inner_texts()
        print("TENANTS:", [t.strip() for t in tenants])
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)

        page.screenshot(path=str(OUT / "01-logged-in.jpeg"), quality=60, type="jpeg")
        print("screenshot ->", OUT / "01-logged-in.jpeg")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
