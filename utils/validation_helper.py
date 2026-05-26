"""Login-form validation helpers.

The Suter login form is built with Angular Material reactive forms; field
errors render as <mat-error> elements inside the parent <mat-form-field>
once the control becomes touched/dirty. A failed login attempt typically
surfaces as a snackbar or a generic error message.
"""

import re

from playwright.sync_api import Page


def field_form_field(page: Page, control_name: str):
    """Locator for the <mat-form-field> wrapping the input with the given
    formcontrolname (e.g. 'username' or 'password')."""
    return page.locator(f'mat-form-field:has(input[formcontrolname="{control_name}"])').first


def assert_field_has_error(page: Page, control_name: str, timeout: int = 5000) -> None:
    """Assert a <mat-error> is visible for the given form control."""
    err = field_form_field(page, control_name).locator("mat-error").first
    err.wait_for(state="visible", timeout=timeout)


def assert_field_invalid(page: Page, control_name: str, timeout: int = 5000) -> None:
    """Assert the form-field is in an invalid state (mat-form-field-invalid
    class or aria-invalid='true' on the input). More tolerant than relying
    on mat-error text being present."""
    field = field_form_field(page, control_name)
    field.wait_for(state="visible", timeout=timeout)
    has_invalid_class = field.evaluate(
        "el => el.classList.contains('mat-form-field-invalid') || el.classList.contains('ng-invalid')"
    )
    if has_invalid_class:
        return
    aria = page.locator(f'input[formcontrolname="{control_name}"]').first.get_attribute("aria-invalid")
    if aria == "true":
        return
    # Last resort: look for a mat-error inside.
    if field.locator("mat-error").count() > 0 and field.locator("mat-error").first.is_visible():
        return
    raise AssertionError(f"Field '{control_name}' is not in an invalid state")


LOGIN_ERROR_SELECTORS = (
    "mat-error",
    "snack-bar-container",
    "simple-snack-bar",
    ".mat-snack-bar-container",
    ".mat-mdc-snack-bar-container",
    ".login-error",
    ".error-message",
)


def assert_login_failed_message(page: Page, timeout: int = 8000) -> None:
    """Assert that *some* visible error indicator appeared after a failed
    login attempt. Tries snackbar / inline error / mat-error in turn.

    Raises AssertionError if nothing recognisable appears in `timeout` ms.
    """
    deadline = timeout
    last_err = None
    for sel in LOGIN_ERROR_SELECTORS:
        loc = page.locator(sel)
        try:
            if loc.count() > 0:
                loc.first.wait_for(state="visible", timeout=min(deadline, 2500))
                return
        except Exception as exc:
            last_err = exc
            continue
    # Fallback: any element containing 'invalid' or 'incorrect' (case-insensitive)
    body = page.locator(":text-matches('invalid|incorrect|wrong|nicht gültig|falsch', 'i')")
    if body.count() > 0 and body.first.is_visible():
        return
    raise AssertionError("No login-error message appeared after failed login") from last_err


def is_on_login_page(page: Page) -> bool:
    return "login" in page.url.lower()


def email_input_type(page: Page) -> str:
    return page.locator('input[formcontrolname="username"]').first.get_attribute("type") or ""


def password_input_type(page: Page) -> str:
    return page.locator('input[formcontrolname="password"]').first.get_attribute("type") or ""


def find_forgot_password_link(page: Page):
    """Return a locator for the 'Forgot password' link/button (best-effort).

    Tries an English link role match first, then any element whose text
    matches /forgot.*password|password.*forgot|passwort vergessen/i.
    """
    try:
        link = page.get_by_role("link", name=re.compile(r"forgot", re.I)).first
        if link.count() > 0:
            return link
    except Exception:
        pass
    return page.locator(":text-matches('forgot.*password|password.*forgot|passwort vergessen', 'i')").first
