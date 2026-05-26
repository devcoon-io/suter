"""
Test case: Verify Invalid Credentials Error

Steps (from CSV):
  1. Navigate to login page
  2. Enter wrong@email.com
  3. Enter wrongpassword
  4. Click Login

Expected:
  Error message is displayed indicating invalid credentials. User remains on the login page.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL
from utils.auth_helper import (
    assert_login_form,
    click_login,
    fill_credentials,
    goto_login,
)
from utils.helpers import TestSession, parse_test_args
from utils.validation_helper import assert_login_failed_message, is_on_login_page

test_name = "Verify Invalid Credentials Error"
test_description = "Error message is displayed indicating invalid credentials"
test_group = "Auth and Login - Login Page"
test_slug = "test_invalid_credentials_error"


def run_test(headless=True, record_video=False):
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
            fill_credentials(page, "wrong@email.com", "wrongpassword")
            click_login(page)
            s.step("Submitted invalid credentials", "pass")
        except Exception as exc:
            s.fail_step("Submitted invalid credentials", exc)
            return

        try:
            assert_login_failed_message(page)
            s.step("Invalid-credentials error message displayed", "pass")
        except Exception as exc:
            s.fail_step("Invalid-credentials error message displayed", exc, page=page)
            return

        try:
            assert is_on_login_page(page), f"Expected to remain on /login, got {page.url}"
            s.step("User remains on login page", "pass")
        except Exception as exc:
            s.fail_step("User remains on login page", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
