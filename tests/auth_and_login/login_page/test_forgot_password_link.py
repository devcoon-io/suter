"""
Test case: Verify Forgot Password Link

Steps (from CSV):
  1. Navigate to login page
  2. Click 'Forgot Password' link

Expected:
  User is redirected to a password reset / recovery flow.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL
from utils.auth_helper import assert_login_form, goto_login
from utils.helpers import TestSession, parse_test_args
from utils.validation_helper import find_forgot_password_link

test_name = "Verify Forgot Password Link"
test_description = "User is redirected to a password reset / recovery flow."
test_group = "Auth and Login - Login Page"
test_slug = "test_forgot_password_link"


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

        before_url = page.url

        try:
            link = find_forgot_password_link(page)
            link.wait_for(state="visible", timeout=5000)
            s.step("Forgot Password link visible", "pass")
        except Exception as exc:
            s.fail_step("Forgot Password link visible", exc, page=page)
            return

        try:
            link.click()
            page.wait_for_load_state("networkidle", timeout=8000)
            s.step("Clicked Forgot Password link", "pass")
        except Exception as exc:
            s.fail_step("Clicked Forgot Password link", exc, page=page)
            return

        try:
            # Either the URL changes (a separate route) or a recovery dialog
            # appears in-place. Accept either signal.
            url_changed = page.url != before_url
            dialog_open = page.locator(
                "mat-dialog-container, [role='dialog'], :text-matches('reset|recover|forgot', 'i')"
            ).first.is_visible()
            assert url_changed or dialog_open, (
                f"Expected URL to change or a recovery dialog to open. "
                f"Before={before_url} After={page.url}"
            )
            s.step("Redirected to password recovery flow", "pass")
        except Exception as exc:
            s.fail_step("Redirected to password recovery flow", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
