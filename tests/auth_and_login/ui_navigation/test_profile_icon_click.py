"""
Test case: Verify Profile Icon Click

Steps (from CSV):
  1. Login as any user
    2. Click profile icon at top of sidebar

Expected:
  Profile / user details panel is displayed.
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
from utils.sidebar_helper import open_my_account

ROLE = "super_user"
test_name = "Verify Profile Icon Click"
test_description = "Profile / user details panel is displayed."
test_group = "Auth and Login - UI & Navigation"
test_slug = "test_profile_icon_click"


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

        # Expected: clicking the profile icon opens the account / profile panel.
        try:
            # SILO-2339: the profile entry is a.user-account-link (user's name).
            open_my_account(page)
            # The account panel exposes the preferred-language selector.
            page.locator('mat-select[formcontrolname="preferredLanguage"]').first.wait_for(
                state="visible", timeout=8000
            )
            s.step("Profile / account panel displayed", "pass")
        except Exception as exc:
            s.fail_step("Profile / account panel displayed", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
