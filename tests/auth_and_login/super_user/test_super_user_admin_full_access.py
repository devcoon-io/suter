"""
Test case: Verify Super User Admin Menu Full Access (1.02.006)

Steps (from CSV / observed flow):
  1. Login as Super User

Expected:
  Right after login, the admin panel is visible with two tabs:
    - "Config"      — active by default, shows the "General settings" heading
    - "Admin Users" — clicking it loads a users table whose first column
                      header is "Email"
  No tenant selection or sidebar navigation is required: super_user lands
  directly on the admin panel.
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

test_name = "Verify Super User Admin Menu Full Access"
test_description = (
    "After login, admin panel exposes Config (active, with General "
    "settings) and Admin Users (table with Email column) tabs."
)
test_group = "Auth and Login - Super User"
test_slug = "test_super_user_admin_full_access"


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
            fill_credentials(page, email, password)
            click_login(page)
            assert_url_left_login(page)
            assert_logout_visible(page)
            s.step("Logged in as Super User", "pass")
        except Exception as exc:
            s.fail_step("Logged in as Super User", exc, page=page)
            return

        try:
            config_tab = page.get_by_text("Config", exact=True).first
            config_tab.wait_for(state="visible", timeout=10000)
            s.step("Config tab visible", "pass")
        except Exception as exc:
            s.fail_step("Config tab visible", exc, page=page)
            return

        try:
            admin_users_tab = page.get_by_text("Admin Users", exact=True).first
            admin_users_tab.wait_for(state="visible", timeout=5000)
            s.step("Admin Users tab visible", "pass")
        except Exception as exc:
            s.fail_step("Admin Users tab visible", exc, page=page)
            return

        try:
            general_settings_heading = page.get_by_role(
                "heading", name="General settings"
            ).first
            general_settings_heading.wait_for(state="visible", timeout=5000)
            s.step("Config tab loaded with 'General settings' heading", "pass")
        except Exception as exc:
            s.fail_step("Config tab loaded with 'General settings' heading", exc, page=page)
            return

        try:
            admin_users_tab.click()
            s.step("Clicked 'Admin Users' tab", "pass")
        except Exception as exc:
            s.fail_step("Clicked 'Admin Users' tab", exc, page=page)
            return

        try:
            email_header = page.locator(
                "th.mat-header-cell:has-text('Email'), "
                "th[mat-sort-header] :text-is('Email')"
            ).first
            email_header.wait_for(state="visible", timeout=8000)
            s.step("Admin Users table shows 'Email' column header", "pass")
        except Exception as exc:
            s.fail_step("Admin Users table shows 'Email' column header", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
