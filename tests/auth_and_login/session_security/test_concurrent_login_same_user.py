"""
Test case: Verify Concurrent Login Same User

Steps (from CSV):
  1. Login as User in browser A
    2. Login as same User in browser B

Expected:
  Behavior depends on policy: either both sessions allowed OR earlier session is invalidated.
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
test_name = "Verify Concurrent Login Same User"
test_description = "Behavior depends on policy: either both sessions allowed OR earlier session is invalidated."
test_group = "Auth and Login - Session & Security"
test_slug = "test_concurrent_login_same_user"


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

        # Expected: policy allows both sessions OR invalidates the earlier one; either
        # way a second concurrent login of the same user must authenticate.
        try:
            ctx_b = s.browser.new_context()
            page_b = ctx_b.new_page()
            goto_login(page_b, LOGIN_URL)
            fill_credentials(page_b, email, password)
            click_login(page_b)
            assert_url_left_login(page_b)
            page_b.wait_for_timeout(1500)
            assert "login" not in page_b.url.lower(), "Second concurrent login did not authenticate"
            s.step(f"Concurrent login of same user succeeded (session B: {page_b.url})", "pass", page=page_b)
            ctx_b.close()
        except Exception as exc:
            s.fail_step("Concurrent login same user", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
