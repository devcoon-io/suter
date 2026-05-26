"""
Test case: Verify Head of Operations Tenant Access

Steps (from CSV):
  1. Login as Head of Operations
    2. Click tenant dropdown

Expected:
  Head of Operations has access to assigned tenants only.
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
    list_tenant_options,
    tenant_dropdown_visible,
)
from utils.helpers import TestSession, parse_test_args

ROLE = "head_of_operations"
test_name = "Verify Head of Operations Tenant Access"
test_description = "Head of Operations has access to assigned tenants only."
test_group = "Auth and Login - Head of Operations"
test_slug = "test_head_of_operations_tenant_access"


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

        # TODO: implement assertion(s) specific to this test.
        # Expected: Head of Operations has access to assigned tenants only.
        try:
            assert tenant_dropdown_visible(page), "Tenant dropdown not visible after login"
            s.step("Tenant dropdown visible in toolbar", "pass")
        except Exception as exc:
            s.fail_step("Tenant dropdown visible in toolbar", exc, page=page)
            return

        try:
            options = list_tenant_options(page)
            assert len(options) >= 1, f"Expected at least 1 tenant option, got {options}"
            s.step(f"Head of Operations has access to {len(options)} tenant(s): {options}", "pass")
        except Exception as exc:
            s.fail_step("Head of Operations has access to assigned tenants", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
