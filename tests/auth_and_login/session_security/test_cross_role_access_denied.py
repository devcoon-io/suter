"""
Test case: Verify Cross-Role Access Denied

Steps (from CSV):
  1. Login as Mechanic
    2. Manually navigate to Admin URL

Expected:
  Access is denied or user is redirected. No admin functions are visible.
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

ROLE = "mechanic"
test_name = "Verify Cross-Role Access Denied"
test_description = "Access is denied or user is redirected"
test_group = "Auth and Login - Session & Security"
test_slug = "test_cross_role_access_denied"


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

        # Expected: a low-privilege role (mechanic) cannot reach admin routes.
        try:
            base = LOGIN_URL.rsplit("/", 1)[0] if "/" in LOGIN_URL else LOGIN_URL
            page.goto(base + "/superAdmin/config", wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(2500)
            url = page.url.lower()
            reached_admin = "superadmin" in url or "/admin" in url
            assert not reached_admin, f"Mechanic reached an admin route (url={page.url})"
            s.step(f"Mechanic denied admin access (redirected to {page.url})", "pass", page=page)
        except Exception as exc:
            s.fail_step("Cross-role access denied", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
