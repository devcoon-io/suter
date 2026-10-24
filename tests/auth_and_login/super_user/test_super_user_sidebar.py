"""
Test case: Verify Super User Sidebar Items (1.02.002)

Steps (from CSV):
  1. Login as Super User
  2. Pick the SET tenant from the sidebar tenant switcher
  3. Observe sidebar, open Help & Support

Expected (SILO-2339 sidebar):
  Sidebar displays the profile entry (user's name), the navigation items
  Inbox, Marketplace, Dashboard, Projects, Customers, Equipment,
  Statistics, Admin, Help & Support and Log out. The Help & Support
  popover lists Email support (support@sutergruppe.ch), Call support
  (+41 44 743 51 50), Service platform (sutergruppe.atlassian.net) and
  Remote Maintenance, with the helpdesk hours.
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
    select_tenant,
)
from utils.helpers import TestSession, parse_test_args
from utils.sidebar_helper import assert_help_and_support, assert_sidebar_has, profile_link, wait_for_sidebar

ROLE = "super_user"
TENANT = "SET"
test_name = "Verify Super User Sidebar Items"
test_description = (
    "Sidebar shows the profile entry, Inbox, Marketplace, Dashboard, Projects, "
    "Customers, Equipment, Statistics, Admin, Help & Support, Log out; "
    "the Help & Support popover lists the support contacts and Remote Maintenance."
)
test_group = "Auth and Login - Super User"
test_slug = "test_super_user_sidebar"

EXPECTED_NAV_ITEMS = [
    "Inbox", "Marketplace", "Dashboard", "Projects",
    "Customers", "Equipment", "Statistics", "Admin",
    "Help & Support", "Log out",
]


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
            select_tenant(page, TENANT)
            s.step(f"Selected '{TENANT}' from tenant dropdown", "pass")
        except Exception as exc:
            s.fail_step(f"Selected '{TENANT}' from tenant dropdown", exc, page=page)
            return

        try:
            wait_for_sidebar(page)
            s.step("Sidebar rendered", "pass")
        except Exception as exc:
            s.fail_step("Sidebar rendered", exc, page=page)
            return

        try:
            entry = profile_link(page)
            entry.wait_for(state="visible", timeout=5000)
            name = " ".join((entry.text_content() or "").split())
            assert name, "Profile entry shows no user name"
            assert entry.locator('mat-icon[svgicon="user-outline"]').count() == 1, "Profile entry has no person icon"
            s.step("Profile entry (person icon + user's name) visible in sidebar", "pass")
        except Exception as exc:
            s.fail_step("Profile entry (person icon + user's name) visible in sidebar", exc, page=page)
            return

        try:
            assert_sidebar_has(page, EXPECTED_NAV_ITEMS)
            s.step(
                "All sidebar nav items visible: " + ", ".join(EXPECTED_NAV_ITEMS),
                "pass",
            )
        except Exception as exc:
            s.fail_step("All sidebar nav items visible", exc, page=page)
            return

        try:
            assert_help_and_support(page)
            s.step(
                "Help & Support popover shows support email, phone, platform link, "
                "Remote Maintenance and the helpdesk hours",
                "pass",
            )
        except Exception as exc:
            s.fail_step("Help & Support popover shows support email, phone, platform link, "
                        "Remote Maintenance and the helpdesk hours", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
