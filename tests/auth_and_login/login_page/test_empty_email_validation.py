"""
Test case: Verify Empty Email Validation (1.01.005)

Steps (from CSV):
  1. Navigate to login page
  2. Leave email empty
  3. Enter any password

Expected:
  Login button stays disabled while the email field is empty (Material
  reactive form keeps `disabled="true"` / `mat-button-disabled` on the
  submit button until the form is valid).
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL
from utils.auth_helper import LOGIN_BUTTON, assert_login_form, fill_password, goto_login
from utils.helpers import TestSession, parse_test_args
from utils.validation_helper import is_on_login_page

test_name = "Verify Empty Email Validation"
test_description = "Login button stays disabled while the email field is empty."
test_group = "Auth and Login - Login Page"
test_slug = "test_empty_email_validation"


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
            fill_password(page, "anypassword123")
            # Nudge blur so Angular updates form validity.
            page.locator('input[formcontrolname="password"]').first.press("Tab")
            s.step("Filled password, left email empty", "pass")
        except Exception as exc:
            s.fail_step("Filled password, left email empty", exc)
            return

        try:
            login_button = page.locator(LOGIN_BUTTON).first
            login_button.wait_for(state="visible", timeout=5000)
            classes = login_button.get_attribute("class") or ""
            disabled_attr = login_button.get_attribute("disabled")
            assert login_button.is_disabled() or disabled_attr or "mat-button-disabled" in classes, (
                f"Login button should be disabled with empty email. "
                f"disabled={disabled_attr!r}, class={classes!r}"
            )
            s.step("Login button is disabled with empty email", "pass")
        except Exception as exc:
            s.fail_step("Login button is disabled with empty email", exc, page=page)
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
