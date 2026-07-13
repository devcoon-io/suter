"""
Test case: Verify Direct Dashboard URL Without Login

Steps (from CSV):
  1. Without logging in, navigate to /dashboard

Expected:
  User is redirected to the login page.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL
from utils.auth_helper import (
    assert_login_form,
    assert_logout_visible,
    assert_url_left_login,
    click_login,
    fill_credentials,
    goto_login,
)
from utils.helpers import TestSession, parse_test_args

test_name = "Verify Direct Dashboard URL Without Login"
test_description = "User is redirected to the login page."
test_group = "Auth and Login - Session & Security"
test_slug = "test_direct_dashboard_url_without_login"


def run_test(headless=True, record_video=False):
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

        # Expected: navigating directly to /dashboard without a session
        # redirects the user back to the login page.
        try:
            base_url = LOGIN_URL.rsplit("/login", 1)[0]
            page.goto(f"{base_url}/dashboard", wait_until="domcontentloaded", timeout=15000)
            # Give the Angular guard a moment to bounce the route.
            page.wait_for_url(lambda url: "login" in url.lower(), timeout=10000)
            s.step("Redirected to login when accessing /dashboard unauthenticated", "pass")
        except Exception as exc:
            s.fail_step(
                "Redirected to login when accessing /dashboard unauthenticated",
                Exception(f"URL after direct /dashboard navigation: {page.url}. {exc}"),
                page=page,
            )
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
