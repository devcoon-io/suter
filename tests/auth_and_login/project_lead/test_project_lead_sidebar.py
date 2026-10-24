"""
Test case: Verify Project Lead Sidebar

Steps (from CSV):
  1. Login as Project Lead
    2. Observe sidebar

Expected:
  Sidebar displays role-appropriate options for Project Lead (see CSV for full list).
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
    select_tenant_if_needed,
)
from utils.helpers import TestSession, parse_test_args
from utils.sidebar_helper import assert_help_and_support, assert_sidebar_has, assert_sidebar_missing, wait_for_sidebar

ROLE = "project_lead"
test_name = "Verify Project Lead Sidebar"
test_description = "Sidebar displays role-appropriate options for Project Lead (see CSV for full list)."
test_group = "Auth and Login - Project Lead"
test_slug = "test_project_lead_sidebar"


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
        # Expected: Sidebar displays role-appropriate options for Project Lead (see CSV for full list).
        try:
            select_tenant_if_needed(page)
            s.step("Tenant selected (if dropdown present)", "pass")
        except Exception as exc:
            s.fail_step("Tenant selected (if dropdown present)", exc, page=page)
            return

        try:
            wait_for_sidebar(page)
            s.step("Sidebar rendered", "pass")
        except Exception as exc:
            s.fail_step("Sidebar rendered", exc, page=page)
            return

        try:
            assert_sidebar_has(page, ["Dashboard", "Projects", "Customers", "Equipment", "Admin", "Help & Support", "Log out"])
            s.step("Project Lead sidebar shows expected items", "pass")
        except Exception as exc:
            s.fail_step("Project Lead sidebar shows expected items", exc, page=page)
            return

        try:
            assert_sidebar_missing(page, ["Marketplace"])
            s.step("Restricted items hidden for Project Lead", "pass")
        except Exception as exc:
            s.fail_step("Restricted items hidden for Project Lead", exc, page=page)
            return

        try:
            assert_help_and_support(page)
            s.step("Help & Support popover lists Email support, Call support, Service platform, Remote Maintenance", "pass")
        except Exception as exc:
            s.fail_step("Help & Support popover lists Email support, Call support, Service platform, Remote Maintenance", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
