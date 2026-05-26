"""
Test case: Verify Super User Sidebar Items (1.02.002)

Steps (from CSV):
  1. Login as Super User
  2. Pick the SET tenant from the toolbar dropdown so the sidebar renders
  3. Observe sidebar

Expected:
  Sidebar displays the profile icon (account_circle), the navigation
  items Market Place, Dashboard, Projects, Customers, Equipment,
  Statistics, Admin, Remote Maintenance, Log out, and the footer with
  support email, phone, platform link, and availability hours.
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
from utils.sidebar_helper import assert_sidebar_has, wait_for_sidebar

ROLE = "super_user"
TENANT = "SET"
test_name = "Verify Super User Sidebar Items"
test_description = (
    "Sidebar shows profile icon, Market Place, Dashboard, Projects, "
    "Customers, Equipment, Statistics, Admin, Remote Maintenance, "
    "Log out, plus the support footer."
)
test_group = "Auth and Login - Super User"
test_slug = "test_super_user_sidebar"

EXPECTED_NAV_ITEMS = [
    "Market Place", "Dashboard", "Projects",
    "Customers", "Equipment", "Statistics", "Admin",
    "Remote Maintenance", "Log out",
]

FOOTER_FRAGMENTS = [
    "support@sutergruppe.ch",
    "+41 44 743 51 50",
    "sutergruppe.atlassian.net",
    "Mon-Fri 08:00 - 17:00",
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
            profile_icon = page.locator(
                ".nav-link-icon mat-icon:has-text('account_circle')"
            ).first
            profile_icon.wait_for(state="visible", timeout=5000)
            s.step("Profile icon (account_circle) visible at top of sidebar", "pass")
        except Exception as exc:
            s.fail_step("Profile icon visible at top of sidebar", exc, page=page)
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
            missing = []
            for fragment in FOOTER_FRAGMENTS:
                loc = page.get_by_text(fragment, exact=False).first
                try:
                    loc.wait_for(state="visible", timeout=5000)
                except Exception:
                    missing.append(fragment)
            assert not missing, f"Footer is missing: {missing}"
            s.step(
                "Footer shows support email, phone, platform link, and availability hours",
                "pass",
            )
        except Exception as exc:
            s.fail_step("Footer shows support email, phone, platform link, and availability hours",
                        exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
