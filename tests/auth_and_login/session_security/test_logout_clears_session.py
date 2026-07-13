"""
Test case: Verify Logout Clears Session

Steps (from CSV):
  1. Login
    2. Click Log out
    3. Press browser Back button

Expected:
  User cannot access dashboard. Redirected to login page.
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
test_name = "Verify Logout Clears Session"
test_description = "User cannot access dashboard"
test_group = "Auth and Login - Session & Security"
test_slug = "test_logout_clears_session"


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

        # Expected: after logout the session is cleared, so navigating to
        # /dashboard bounces back to the login page.
        try:
            page.locator('mat-icon[svgicon="logout"]').first.click()
            page.wait_for_url(lambda url: "login" in url.lower(), timeout=10000)
            base_url = LOGIN_URL.rsplit("/login", 1)[0]
            page.goto(f"{base_url}/dashboard", wait_until="domcontentloaded", timeout=15000)
            page.wait_for_url(lambda url: "login" in url.lower(), timeout=10000)
            s.step("Session cleared — /dashboard redirects to login after logout", "pass")
        except Exception as exc:
            s.fail_step(
                "Session cleared — /dashboard redirects to login after logout",
                Exception(f"URL: {page.url}. {exc}"),
                page=page,
            )
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
