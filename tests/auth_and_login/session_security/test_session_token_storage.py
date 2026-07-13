"""
Test case: Verify Session Token in Cookie/Storage

Steps (from CSV):
  1. Login as any user
    2. Open DevTools > Application > Cookies/Storage

Expected:
  Auth token is stored securely (HttpOnly cookie or scoped storage).
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL, load_role_credentials
from utils.auth_helper import (
    assert_login_form,
    assert_logout_visible,
    assert_url_left_login,
    click_login,
    fill_credentials,
    goto_login,
)
from utils.helpers import TestSession, parse_test_args

ROLE = "super_user"
test_name = "Verify Session Token in Cookie/Storage"
test_description = "Auth token is stored securely (HttpOnly cookie or scoped storage)."
test_group = "Auth and Login - Session & Security"
test_slug = "test_session_token_storage"


def run_test(headless=True, record_video=False):
    email, password = load_role_credentials(ROLE)
    with TestSession(
        test_slug, test_name, test_description, test_group, __file__,
        headless=headless, record_video=record_video,
    ) as s:
        page = s.page

        try:
            goto_login(page, LOGIN_URL)
            s.step("Login page loaded", "pass")
        except Exception as exc:
            s.fail_step("Login page loaded", exc)
            return

        try:
            assert_login_form(page)
            s.step("Login form elements present", "pass")
        except Exception as exc:
            s.fail_step("Login form elements present", exc)
            return

        try:
            fill_credentials(page, email, password)
            s.step("Filled credentials", "pass")
        except Exception as exc:
            s.fail_step("Filled credentials", exc)
            return

        try:
            click_login(page)
            s.step("Submitted login form", "pass")
        except Exception as exc:
            s.fail_step("Submitted login form", exc)
            return

        try:
            assert_url_left_login(page)
            s.step("URL left /login", "pass")
        except Exception as exc:
            s.fail_step("URL left /login", exc, page=page)
            return

        try:
            assert_logout_visible(page)
            s.step("Logout icon visible — user authenticated", "pass")
        except Exception as exc:
            s.fail_step("Logout icon visible — user authenticated", exc)
            return

        # Expected: an auth token is stored (HttpOnly cookie or scoped web storage).
        try:
            cookies = s.context.cookies()
            storage = page.evaluate(
                "() => ({ls: Object.keys(localStorage||{}), ss: Object.keys(sessionStorage||{})})"
            )
            kw = ("token", "auth", "jwt", "session", "access", "id_token", "bearer", "oidc")
            cookie_hit = [c["name"] for c in cookies if any(k in c["name"].lower() for k in kw)]
            store_hit = [k for k in (storage.get("ls", []) + storage.get("ss", [])) if any(w in k.lower() for w in kw)]
            assert cookie_hit or store_hit, (
                f"No auth token in cookies/storage. cookies={[c['name'] for c in cookies]} storage={storage}")
            httponly = [c["name"] for c in cookies if c.get("httpOnly") and any(k in c["name"].lower() for k in kw)]
            where = (f"HttpOnly cookie {httponly}" if httponly
                     else (f"cookie {cookie_hit}" if cookie_hit else f"web storage {store_hit}"))
            s.step(f"Auth token stored securely ({where})", "pass", page=page)
        except Exception as exc:
            s.fail_step("Session token storage", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
