"""
Test case: Verify STAGE Banner Displayed

Steps (from CSV):
  1. Navigate to login page on staging environment

Expected:
  Orange STAGE banners are visible in the corners of the page.
"""

import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL
from utils.auth_helper import goto_login
from utils.helpers import TestSession, parse_test_args

test_name = "Verify STAGE Banner Displayed"
test_description = "Orange STAGE banners are visible in the corners of the page."
test_group = "Auth and Login - Login Page"
test_slug = "test_stage_banner_displayed"


def run_test(headless=True, record_video=False):
    env = os.getenv("ENVIRONMENT", "staging").lower()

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

        if env != "staging":
            s.step(f"Skipped: ENVIRONMENT={env} (banner only present on staging)", "pass")
            return

        try:
            banner = page.locator(":text-matches('^\\s*STAGE\\s*$', 'i')").first
            banner.wait_for(state="visible", timeout=5000)
            s.step("STAGE banner visible on login page", "pass")
        except Exception as exc:
            s.fail_step("STAGE banner visible on login page", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
