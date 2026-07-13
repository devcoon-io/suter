"""
Test case: Verify Remote Maintenance Button Visible

Steps (from CSV):
  1. Login as supported role (e.g. Service Engineer)
    2. Observe sidebar

Expected:
  Remote Maintenance button is visible above Log out.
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
test_name = "Verify Remote Maintenance Button Visible"
test_description = "Remote Maintenance button is visible above Log out."
test_group = "Auth and Login - UI & Navigation"
test_slug = "test_remote_maintenance_button_visible"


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

        # Expected: Remote Maintenance is visible in the sidebar footer, above Log out.
        try:
            rm = page.get_by_text("Remote Maintenance", exact=True).first
            logout = page.get_by_text("Log out", exact=True).first
            rm.wait_for(state="visible", timeout=8000)
            logout.wait_for(state="visible", timeout=8000)
            rm_box = rm.bounding_box()
            logout_box = logout.bounding_box()
            assert rm_box and logout_box, "Could not resolve Remote Maintenance / Log out positions"
            assert rm_box["y"] < logout_box["y"], (
                f"Remote Maintenance (y={rm_box['y']}) is not above Log out (y={logout_box['y']})"
            )
            s.step("Remote Maintenance button visible above Log out", "pass")
        except Exception as exc:
            s.fail_step("Remote Maintenance button visible above Log out", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
