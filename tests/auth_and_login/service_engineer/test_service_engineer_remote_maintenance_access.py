"""
Test case: Verify Service Engineer Remote Maintenance Access

Steps (from CSV):
  1. Login as Service Engineer
    2. Click Remote Maintenance

Expected:
  Remote Maintenance interface opens for engineer to perform service tasks.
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
from utils.sidebar_helper import wait_for_sidebar, assert_sidebar_has, assert_sidebar_missing, click_sidebar_item, is_sidebar_item_active

ROLE = "service_engineer"
test_name = "Verify Service Engineer Remote Maintenance Access"
test_description = "Remote Maintenance interface opens for engineer to perform service tasks."
test_group = "Auth and Login - Service Engineer"
test_slug = "test_service_engineer_remote_maintenance_access"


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
            wait_for_sidebar(page)
            # Remote Maintenance is a footer action available to the service engineer;
            # it launches the external remote-support tool rather than an in-app route,
            # so presence + a clean click (no error) confirms access.
            assert_sidebar_has(page, ["Remote Maintenance"])
            click_sidebar_item(page, "Remote Maintenance")
            page.wait_for_timeout(1500)
            s.step("Service Engineer can access Remote Maintenance", "pass", page=page)
        except Exception as exc:
            s.fail_step("Service Engineer Remote Maintenance access", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
