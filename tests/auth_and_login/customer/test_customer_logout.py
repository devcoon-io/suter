"""
Test case: Verify Customer Logout

Steps (from CSV):
  1. Login as Customer
    2. Click Log out

Expected:
  User is logged out and redirected to login page.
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
    dismiss_terms_if_present,
    fill_credentials,
    goto_login,
    select_tenant_if_needed,
)
from utils.helpers import TestSession, parse_test_args
from utils.helpers import logout

ROLE = "customer"
test_name = "Verify Customer Logout"
test_description = "User is logged out and redirected to login page."
test_group = "Auth and Login - Customer"
test_slug = "test_customer_logout"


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

        try:
            dismissed = dismiss_terms_if_present(page)
            s.step(
                "T&C dialog accepted" if dismissed else "No T&C dialog shown",
                "pass",
            )
        except Exception as exc:
            s.fail_step("T&C dialog dismissed", exc, page=page)
            return

        try:
            select_tenant_if_needed(page)
            s.step("Tenant selected (if dropdown present)", "pass")
        except Exception as exc:
            s.fail_step("Tenant selected (if dropdown present)", exc, page=page)
            return

        try:
            logout(page)
            s.step("Clicked logout", "pass")
        except Exception as exc:
            s.fail_step("Clicked logout", exc)
            return

        try:
            page.wait_for_url(lambda url: "login" in url.lower(), timeout=10000)
            s.step("Redirected back to /login", "pass")
        except Exception as exc:
            s.fail_step("Redirected back to /login", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
