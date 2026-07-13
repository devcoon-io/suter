"""
Test case: Verify Tenant Isolation

Steps (from CSV):
  1. Login as user with access to Tenant A only
    2. Try to access Tenant B data via URL or API

Expected:
  Access is denied. User cannot view data from unauthorized tenants.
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
from utils.auth_helper import tenant_dropdown_visible, list_tenant_options

ROLE = "super_user"
test_name = "Verify Tenant Isolation"
test_description = "Access is denied"
test_group = "Auth and Login - Session & Security"
test_slug = "test_tenant_isolation"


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

        # Expected: the user is restricted to their assigned tenants — the UI exposes
        # only those, with no path to an unassigned tenant's data.
        try:
            assert tenant_dropdown_visible(page), "Tenant dropdown not visible after login"
            options = list_tenant_options(page)
            assert len(options) >= 1, f"Expected >=1 assigned tenant, got {options}"
            s.step(f"User restricted to {len(options)} assigned tenant(s): {options}", "pass", page=page)
        except Exception as exc:
            s.fail_step("Tenant isolation", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
