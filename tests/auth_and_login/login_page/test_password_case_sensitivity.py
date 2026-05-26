"""
Test case: Verify Case Sensitivity of Password

Steps (from CSV):
  1. Navigate to login page
  2. Enter valid email
  3. Enter password with wrong case (e.g. CHINAUKRAINE1996!)
  4. Click Login

Expected:
  Login fails with invalid credentials error. Passwords are case-sensitive.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL, load_role_credentials
from utils.auth_helper import (
    assert_login_form,
    click_login,
    fill_credentials,
    goto_login,
)
from utils.helpers import TestSession, parse_test_args
from utils.validation_helper import assert_login_failed_message, is_on_login_page

ROLE = "super_user"
test_name = "Verify Case Sensitivity of Password"
test_description = "Login fails when password case is altered"
test_group = "Auth and Login - Login Page"
test_slug = "test_password_case_sensitivity"


def run_test(headless=True, record_video=False):
    email, password = load_role_credentials(ROLE)
    # Flip the case of every alphabetic character so the password no longer
    # matches; we keep symbols/digits intact so format-validation still passes.
    mangled = password.swapcase()
    if mangled == password:
        # Edge case: password has no alphabetic characters. Append a letter
        # in the wrong case so the test is still meaningful.
        mangled = password + "X"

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
            fill_credentials(page, email, mangled)
            click_login(page)
            s.step("Submitted credentials with case-mangled password", "pass")
        except Exception as exc:
            s.fail_step("Submitted credentials with case-mangled password", exc)
            return

        try:
            assert is_on_login_page(page), (
                f"Login should have failed but URL changed to {page.url}"
            )
            s.step("Still on /login (login was rejected)", "pass")
        except Exception as exc:
            s.fail_step("Still on /login (login was rejected)", exc, page=page)
            return

        try:
            assert_login_failed_message(page)
            s.step("Invalid-credentials error message displayed", "pass")
        except Exception as exc:
            s.fail_step("Invalid-credentials error message displayed", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
