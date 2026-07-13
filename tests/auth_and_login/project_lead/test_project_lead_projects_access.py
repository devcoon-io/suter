"""
Test case: Verify Project Lead Projects Access

Steps (from CSV):
  1. Login as Project Lead
    2. Click Projects

Expected:
  Project Lead can view and manage projects assigned to them.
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
from utils.sidebar_helper import wait_for_sidebar, assert_sidebar_has, assert_sidebar_missing, click_sidebar_item, is_sidebar_item_active

ROLE = "project_lead"
test_name = "Verify Project Lead Projects Access"
test_description = "Project Lead can view and manage projects assigned to them."
test_group = "Auth and Login - Project Lead"
test_slug = "test_project_lead_projects_access"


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
            assert_sidebar_has(page, ["Projects"])
            before = page.url
            click_sidebar_item(page, "Projects")
            page.wait_for_timeout(2500)
            ok = is_sidebar_item_active(page, "Projects") or "project" in page.url.lower() or page.url != before
            assert ok, f"Projects did not open (url={page.url})"
            s.step("Project Lead can access Projects", "pass", page=page)
        except Exception as exc:
            s.fail_step("Project Lead Projects access", exc, page=page)
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
