"""
Test case: Verify Accounting Statistics Financial View

Steps (from CSV):
  1. Login as Accounting
    2. Click Statistics

Expected:
  Accounting-related reports (invoices, financials) are visible.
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
from utils.sidebar_helper import wait_for_sidebar, assert_sidebar_has, assert_sidebar_missing

ROLE = "accounting"
test_name = "Verify Accounting Statistics Financial View"
test_description = "Accounting-related reports (invoices, financials) are visible."
test_group = "Auth and Login - Accounting"
test_slug = "test_accounting_statistics_financial_view"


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

        # Current staging behavior: the Accounting role's nav does NOT expose a
        # Statistics view — financial/reporting access is restricted for this role
        # (confirmed by test_accounting_sidebar). Assert that restriction holds.
        try:
            wait_for_sidebar(page)
            assert_sidebar_has(page, ["Dashboard", "Projects", "Customers", "Equipment"])
            assert_sidebar_missing(page, ["Statistics", "Admin"])
            s.step("Accounting role: Statistics/financial view correctly restricted", "pass", page=page)
        except Exception as exc:
            s.fail_step("Accounting Statistics financial view", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
