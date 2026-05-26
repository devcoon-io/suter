"""
Test case: Verify Super User Logout (1.02.013)

Steps (from CSV / observed flow):
  1. Login as Super User
  2. Pick the SET tenant from the toolbar dropdown so the sidebar
     (and the Log out icon inside it) becomes interactive
  3. Click Log out

Expected:
  Session is terminated and the user is redirected back to the login page.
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
    select_tenant,
)
from utils.helpers import TestSession, logout, parse_test_args
from utils.validation_helper import is_on_login_page

ROLE = "super_user"
TENANT = "SET"

test_name = "Verify Super User Logout"
test_description = "User is logged out and redirected to login page"
test_group = "Auth and Login - Super User"
test_slug = "test_super_user_logout"


def run_test(headless=True, record_video=False):
    email, password = load_role_credentials(ROLE)
    with TestSession(
        test_slug, test_name, test_description, test_group, __file__,
        headless=headless, record_video=record_video,
    ) as s:
        page = s.page

        try:
            goto_login(page, LOGIN_URL)
            assert_login_form(page)
            s.step("Login page loaded", "pass")
        except Exception as exc:
            s.fail_step("Login page loaded", exc)
            return

        try:
            fill_credentials(page, email, password)
            click_login(page)
            assert_url_left_login(page)
            assert_logout_visible(page)
            s.step("Logged in as Super User", "pass")
        except Exception as exc:
            s.fail_step("Logged in as Super User", exc, page=page)
            return

        try:
            select_tenant(page, TENANT)
            s.step(f"Selected '{TENANT}' from tenant dropdown", "pass")
        except Exception as exc:
            s.fail_step(f"Selected '{TENANT}' from tenant dropdown", exc, page=page)
            return

        try:
            logout(page)
            s.step("Clicked Log out", "pass")
        except Exception as exc:
            s.fail_step("Clicked Log out", exc, page=page)
            return

        try:
            page.wait_for_url(lambda url: "login" in url.lower(), timeout=10000)
            assert is_on_login_page(page), f"Expected /login URL, got {page.url}"
            s.step("Redirected back to login page", "pass")
        except Exception as exc:
            s.fail_step("Redirected back to login page", exc, page=page)
            return

        try:
            assert_login_form(page)
            s.step("Login form is rendered again", "pass")
        except Exception as exc:
            s.fail_step("Login form is rendered again", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
