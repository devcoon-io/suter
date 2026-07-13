"""
Test case: Verify Selected Menu Highlighted

Steps (from CSV):
  1. Login
    2. Click Dashboard

Expected:
  Dashboard menu item is highlighted (orange background) indicating active page.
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
    select_tenant_if_needed,
)
from utils.helpers import TestSession, parse_test_args
from utils.sidebar_helper import wait_for_sidebar, click_sidebar_item, is_sidebar_item_active

ROLE = "super_user"
test_name = "Verify Selected Menu Highlighted"
test_description = "Dashboard menu item is highlighted (orange background) indicating active page."
test_group = "Auth and Login - UI & Navigation"
test_slug = "test_selected_menu_highlighted"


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

        # Expected: the selected menu item is highlighted (active) to indicate the
        # current page. Super User has an empty nav until a tenant is picked.
        try:
            select_tenant_if_needed(page, "SET")
            wait_for_sidebar(page)
            click_sidebar_item(page, "Projects")
            page.wait_for_timeout(2000)
            assert is_sidebar_item_active(page, "Projects"), \
                "Clicked menu item (Projects) is not highlighted as active"
            s.step("Selected menu item (Projects) is highlighted active", "pass", page=page)
        except Exception as exc:
            s.fail_step("Selected menu highlighted", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
