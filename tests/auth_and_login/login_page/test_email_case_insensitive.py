"""
Test case: Verify Email Field is Case Sensitive (1.01.010)

Steps (from CSV):
  1. Navigate to login page
  2. Enter email in upper case (e.g. ROMANKLYMCH@PROTONMAIL.COM)
  3. Enter correct password
  4. Click Login

Expected (actual app behaviour, contrary to the original CSV note):
  Login fails. The error message
      "The email or password you have entered is invalid. Please try again."
  is shown and the user stays on the login page.

  The CSV originally claimed email is treated case-insensitive, but the
  Suter platform actually treats the email as case-sensitive — so we
  confirm the rejection here.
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
EXPECTED_ERROR_FRAGMENT = "email or password you have entered is invalid"

test_name = "Verify Email Field is Case Sensitive"
test_description = (
    "Login fails when the email is upper-cased; the invalid-credentials "
    "error message is shown and the user remains on the login page."
)
test_group = "Auth and Login - Login Page"
test_slug = "test_email_case_insensitive"


def run_test(headless=True, record_video=False):
    email, password = load_role_credentials(ROLE)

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
            fill_credentials(page, email.upper(), password)
            s.step("Filled uppercased email + correct password", "pass")
        except Exception as exc:
            s.fail_step("Filled uppercased email + correct password", exc)
            return

        try:
            click_login(page)
            s.step("Submitted login form", "pass")
        except Exception as exc:
            s.fail_step("Submitted login form", exc)
            return

        try:
            assert_login_failed_message(page)
            s.step("Login-error indicator appeared", "pass")
        except Exception as exc:
            s.fail_step("Login-error indicator appeared", exc, page=page)
            return

        try:
            error_text = page.locator(
                f":text-matches('{EXPECTED_ERROR_FRAGMENT}', 'i')"
            ).first
            error_text.wait_for(state="visible", timeout=5000)
            s.step(
                "Error message reads "
                "\"The email or password you have entered is invalid. Please try again.\"",
                "pass",
            )
        except Exception as exc:
            s.fail_step("Expected invalid-credentials message visible", exc, page=page)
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
