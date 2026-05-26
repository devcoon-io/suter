"""
Test case: Verify Login Page Loads Successfully

Steps (from CSV):
  1. Open browser
    2. Navigate to https://st.sutertechnologies.com
    3. Wait for page to load

Expected:
  Login page is displayed with Email field, Password field, and Login button. STAGE banners are visible in corners.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL
from utils.auth_helper import (
    assert_login_form,
    assert_logout_visible,
    assert_url_left_login,
    click_login,
    fill_credentials,
    goto_login,
)
from utils.helpers import TestSession, parse_test_args

test_name = "Verify Login Page Loads Successfully"
test_description = "Login page is displayed with Email field, Password field, and Login button"
test_group = "Auth and Login - Login Page"
test_slug = "test_login_page_loads"


def run_test(headless=True, record_video=False):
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
            s.step("Email + password fields and Login button visible", "pass")
        except Exception as exc:
            s.fail_step("Email + password fields and Login button visible", exc)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
