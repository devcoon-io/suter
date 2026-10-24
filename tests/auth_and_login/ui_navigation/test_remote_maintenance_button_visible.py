"""
Test case: Verify Remote Maintenance Button Visible

Steps (from CSV):
  1. Login as supported role (e.g. Service Engineer)
    2. Observe sidebar

Expected:
  Remote Maintenance button is visible above Log out.
  Since SILO-2339 it sits inside the Help & Support popover: the Help &
  Support item is above Log out and the popover lists Remote Maintenance.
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
from utils.sidebar_helper import HELP_CARD_ITEM, LOGOUT_LINK, HELP_LINK, close_help, open_help, wait_for_sidebar

ROLE = "super_user"
test_name = "Verify Remote Maintenance Button Visible"
test_description = "Help & Support sits above Log out and its popover lists Remote Maintenance."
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

        # Expected: Help & Support is in the sidebar footer, above Log out.
        try:
            wait_for_sidebar(page)
            help_link = page.locator(f"{HELP_LINK}:visible").first
            logout = page.locator(f"{LOGOUT_LINK}:visible").first
            help_link.wait_for(state="visible", timeout=8000)
            logout.wait_for(state="visible", timeout=8000)
            label = " ".join((help_link.locator("span").first.text_content() or "").split())
            assert label == "Help & Support", f"Help link label reads '{label}'"
            help_box = help_link.bounding_box()
            logout_box = logout.bounding_box()
            assert help_box and logout_box, "Could not resolve Help & Support / Log out positions"
            assert help_box["y"] < logout_box["y"], (
                f"Help & Support (y={help_box['y']}) is not above Log out (y={logout_box['y']})"
            )
            s.step("Help & Support visible above Log out", "pass")
        except Exception as exc:
            s.fail_step("Help & Support visible above Log out", exc, page=page)
            return

        # Expected: the popover shows the Remote Maintenance button.
        try:
            open_help(page)
            rm = page.locator(HELP_CARD_ITEM).filter(has_text="Remote Maintenance").first
            rm.wait_for(state="visible", timeout=5000)
            detail = (rm.locator("small").first.text_content() or "").strip()
            assert detail == "Start a remote session", f"Remote Maintenance detail reads '{detail}'"
            href = rm.get_attribute("href") or ""
            assert href.startswith("https://www.pcvisit.de/"), f"Remote Maintenance link is '{href}'"
            s.step("Remote Maintenance button visible in Help & Support", "pass")
            close_help(page)
        except Exception as exc:
            s.fail_step("Remote Maintenance button visible in Help & Support", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
