"""
Test case: Verify Tenant Dropdown Closes on Outside Click

Steps (from CSV):
  1. Login
    2. Click tenant dropdown
    3. Click outside dropdown

Expected:
  Dropdown closes without changing tenant.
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
    open_tenant_dropdown,
    selected_tenant_label,
    TENANT_LIST,
    TENANT_OPTION,
)
from utils.helpers import TestSession, parse_test_args

ROLE = "super_user"
test_name = "Verify Tenant Dropdown Closes on Outside Click"
test_description = "Dropdown closes without changing tenant."
test_group = "Auth and Login - UI & Navigation"
test_slug = "test_tenant_dropdown_closes_on_outside_click"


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
            s.step("Logout icon visible, user authenticated", "pass")
        except Exception as exc:
            s.fail_step("Logout icon visible, user authenticated", exc)
            return

        # Expected: opening the tenant dropdown and clicking outside closes it
        # without changing the selected tenant.
        try:
            before = selected_tenant_label(page)
            open_tenant_dropdown(page)
            assert page.locator(TENANT_OPTION).first.is_visible(), "Tenant dropdown did not open"
            # Click the overlay backdrop (outside the panel) to dismiss it.
            # Click the backdrop element itself, at a blank spot of the top
            # bar: Playwright then checks the backdrop is the hit target. A raw
            # page.mouse.click raced the backdrop becoming hit-testable and
            # landed on the super admin Menu Permissions grid underneath.
            page.locator(".cdk-overlay-backdrop.cdk-overlay-backdrop-showing").first.click(
                position={"x": 1700, "y": 40}, timeout=10000
            )
            try:
                page.locator(TENANT_LIST).first.wait_for(state="detached", timeout=3000)
            except Exception:
                pass
            assert page.locator(TENANT_OPTION).count() == 0, (
                "Tenant dropdown did not close on outside click"
            )
            after = selected_tenant_label(page)
            assert before == after, f"Selected tenant changed on outside click: '{before}' -> '{after}'"
            s.step("Tenant dropdown closes on outside click without changing tenant", "pass")
        except Exception as exc:
            s.fail_step(
                "Tenant dropdown closes on outside click without changing tenant", exc, page=page
            )
            return

if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
