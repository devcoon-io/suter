"""
Test case: Verify Service Engineer Remote Maintenance Access

Steps (from CSV):
  1. Login as Service Engineer
    2. Open Help & Support in the sidebar, click Remote Maintenance

Expected:
  Remote Maintenance interface opens for engineer to perform service tasks.
  Since SILO-2339 the entry lives in the Help & Support popover and opens
  the pcvisit download page in a new tab.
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
from utils.sidebar_helper import HELP_CARD_ITEM, assert_sidebar_has, open_help, wait_for_sidebar

ROLE = "service_engineer"
test_name = "Verify Service Engineer Remote Maintenance Access"
test_description = "Remote Maintenance interface opens for engineer to perform service tasks."
test_group = "Auth and Login - Service Engineer"
test_slug = "test_service_engineer_remote_maintenance_access"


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

        try:
            wait_for_sidebar(page)
            assert_sidebar_has(page, ["Help & Support"])
            open_help(page)
            s.step("Help & Support popover opened", "pass", page=page)
        except Exception as exc:
            s.fail_step("Help & Support popover opened", exc, page=page)
            return

        try:
            # Remote Maintenance launches the external pcvisit tool in a new tab
            # rather than an in-app route.
            item = page.locator(HELP_CARD_ITEM).filter(has_text="Remote Maintenance").first
            item.wait_for(state="visible", timeout=5000)
            assert item.get_attribute("target") == "_blank", "Remote Maintenance does not open a new tab"
            with page.expect_popup(timeout=10000) as popup_info:
                item.click()
            popup = popup_info.value
            popup.wait_for_url("**pcvisit.de/**", timeout=15000, wait_until="commit")
            url = popup.url
            popup.close()
            assert "pcvisit.de/kundenbereich/downloads" in url, f"Unexpected Remote Maintenance URL: {url}"
            s.step(f"Remote Maintenance opens the pcvisit download page ({url})", "pass", page=page)
        except Exception as exc:
            s.fail_step("Service Engineer Remote Maintenance access", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
