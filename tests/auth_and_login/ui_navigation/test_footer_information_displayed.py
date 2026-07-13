"""
Test case: Verify Footer Information Displayed

Steps (from CSV):
  1. Login as any user
    2. Scroll sidebar to bottom

Expected:
  Footer shows: Email support@sutergruppe.ch, Phone +41 44 743 51 50, Platform sutergruppe.atlassian.net, Available Mon-Fri 08:00 - 17:00.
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
test_name = "Verify Footer Information Displayed"
test_description = "Footer shows: Email support@sutergruppe.ch, Phone +41 44 743 51 50, Platform sutergruppe.atlassian.net, Available Mon-Fri 08:00 - 17:00."
test_group = "Auth and Login - UI & Navigation"
test_slug = "test_footer_information_displayed"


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

        # Expected: the sidebar footer shows the support contact block.
        try:
            for needle in (
                "support@sutergruppe.ch",
                "+41 44 743 51 50",
                "sutergruppe.atlassian.net",
                "Mon-Fri 08:00 - 17:00",
            ):
                page.get_by_text(needle, exact=False).first.wait_for(
                    state="visible", timeout=8000
                )
            s.step("Footer shows support contact information", "pass")
        except Exception as exc:
            s.fail_step("Footer shows support contact information", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
