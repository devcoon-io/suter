"""
Test case: Verify Logout from All Tabs

Steps (from CSV):
  1. Login in tab 1
    2. Open dashboard in tab 2
    3. Logout in tab 1
    4. Refresh tab 2

Expected:
  Tab 2 also logs out and redirects to login page.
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
test_name = "Verify Logout from All Tabs"
test_description = "Tab 2 also logs out and redirects to login page."
test_group = "Auth and Login - Session & Security"
test_slug = "test_logout_from_all_tabs"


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
        # Expected: Tab 2 also logs out and redirects to login page.
        s.fail_step(
            "TODO: implement assertion",
            Exception("Not yet implemented — see CSV expected result in module docstring."),
        )

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
