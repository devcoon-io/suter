"""
Test case: Verify Super User Has Access to All Tenants

Steps (from CSV):
  1. Login as Super User
    2. Click on tenant dropdown (top-right)

Expected:
  Tenant dropdown displays all 7 tenants. Super User can switch between any of them.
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

ROLE = "super_user"
test_name = "Verify Super User Has Access to All Tenants"
test_description = "Tenant dropdown displays all 7 tenants"
test_group = "Auth and Login - Super User"
test_slug = "test_super_user_all_tenants_access"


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

        # Expected: Tenant dropdown displays all 8 tenants (SET, SUR, SUD, HAG,
        # HKU, E4R, EBR, DIV). EBR was added during the tenant migration, taking
        # the total from 7 to 8. Super User can switch between any of them.
        try:
            assert tenant_dropdown_visible(page), "Tenant dropdown not visible after login"
            s.step("Tenant dropdown visible in toolbar", "pass")
        except Exception as exc:
            s.fail_step("Tenant dropdown visible in toolbar", exc, page=page)
            return

        try:
            options = list_tenant_options(page)
            assert len(options) == 8, (
                f"Expected 8 tenants for Super User (incl. EBR); got {len(options)}: {options}"
            )
            s.step(f"Super User has access to all 8 tenants: {options}", "pass")
        except Exception as exc:
            s.fail_step("Super User has access to all 8 tenants", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
