"""
Test case: Verify Email Field Format Validation (1.01.003)

Steps (from CSV):
  1. Navigate to login page
  2. Enter 'invalidemail' in Email field
  3. Enter the correct password
  4. Observe the Login button

Expected:
  Login button stays disabled while the email format is invalid (Angular's
  `Validators.email` keeps the form invalid → `disabled="true"` /
  `mat-button-disabled` on the submit button).
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL, load_role_credentials
from utils.auth_helper import (
    LOGIN_BUTTON,
    assert_login_form,
    fill_credentials,
    goto_login,
)
from utils.helpers import TestSession, parse_test_args
from utils.validation_helper import is_on_login_page

ROLE = "super_user"
test_name = "Verify Email Field Format Validation"
test_description = "Login button stays disabled while the email format is invalid."
test_group = "Auth and Login - Login Page"
test_slug = "test_email_format_validation"


def run_test(headless=True, record_video=False):
    _, password = load_role_credentials(ROLE)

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
            fill_credentials(page, "invalidemail", password)
            # Blur the email field so Angular updates its validity state.
            page.locator('input[formcontrolname="username"]').first.press("Tab")
            s.step("Filled invalid email and correct password", "pass")
        except Exception as exc:
            s.fail_step("Filled invalid email and correct password", exc)
            return

        try:
            login_button = page.locator(LOGIN_BUTTON).first
            login_button.wait_for(state="visible", timeout=5000)
            classes = login_button.get_attribute("class") or ""
            disabled_attr = login_button.get_attribute("disabled")
            assert login_button.is_disabled() or disabled_attr or "mat-button-disabled" in classes, (
                f"Login button should be disabled while email format is invalid. "
                f"disabled={disabled_attr!r}, class={classes!r}"
            )
            s.step("Login button is disabled (invalid email format)", "pass")
        except Exception as exc:
            s.fail_step("Login button is disabled (invalid email format)", exc, page=page)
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
