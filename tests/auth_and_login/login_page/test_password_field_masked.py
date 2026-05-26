"""
Test case: Verify Password Field is Masked

Steps (from CSV):
  1. Navigate to login page
  2. Type any value in password field

Expected:
  Password characters are masked (shown as dots/asterisks).
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL
from utils.auth_helper import assert_login_form, fill_password, goto_login
from utils.helpers import TestSession, parse_test_args
from utils.validation_helper import password_input_type

test_name = "Verify Password Field is Masked"
test_description = "Password characters are masked (shown as dots/asterisks)."
test_group = "Auth and Login - Login Page"
test_slug = "test_password_field_masked"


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
            fill_password(page, "SomeSecret123")
            s.step("Typed value into password field", "pass")
        except Exception as exc:
            s.fail_step("Typed value into password field", exc)
            return

        try:
            t = password_input_type(page)
            assert t == "password", f"Password input has type='{t}', expected 'password' for masking"
            s.step("Password input is masked (type='password')", "pass")
        except Exception as exc:
            s.fail_step("Password input is masked (type='password')", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
