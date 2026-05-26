"""Auth-and-login Playwright helpers shared across tests/auth_and_login/*.

Wraps the Suter Angular login form: navigate to /login, assert the form
elements are present, fill credentials, submit, and verify the post-login
state (URL change + logout icon).

Tests still own their own assertions and step bookkeeping (via TestSession
from utils.helpers).
"""

from playwright.sync_api import Page


EMAIL_INPUT = 'input[formcontrolname="username"]'
PASSWORD_INPUT = 'input[formcontrolname="password"]'
LOGIN_BUTTON = 'button[type="submit"]:has-text("login")'
LOGOUT_ICON = 'mat-icon[svgicon="logout"]'
TENANT_SELECT_TRIGGER = 'mat-form-field.navigation-company-select mat-select'

# Terms-and-conditions dialog shown post-login for users that haven't yet
# accepted (currently observed on customer role).
TERMS_DIALOG = 'mat-dialog-container:has-text("Terms and Conditions")'


def goto_login(page: Page, login_url: str) -> None:
    page.goto(login_url, wait_until="domcontentloaded", timeout=15000)


def assert_login_form(page: Page, timeout: int = 5000) -> None:
    """Email + password inputs and the submit button are all visible."""
    page.locator(EMAIL_INPUT).first.wait_for(state="visible", timeout=timeout)
    page.locator(PASSWORD_INPUT).first.wait_for(state="visible", timeout=timeout)
    page.locator(LOGIN_BUTTON).first.wait_for(state="visible", timeout=timeout)


def fill_email(page: Page, email: str) -> None:
    page.locator(EMAIL_INPUT).first.fill(email)


def fill_password(page: Page, password: str) -> None:
    page.locator(PASSWORD_INPUT).first.fill(password)


def fill_credentials(page: Page, email: str, password: str) -> None:
    fill_email(page, email)
    fill_password(page, password)


def click_login(page: Page, settle_ms: int = 1000) -> None:
    btn = page.locator(LOGIN_BUTTON).first
    btn.wait_for(state="visible", timeout=5000)
    btn.click()
    page.wait_for_timeout(settle_ms)


def assert_url_left_login(page: Page, timeout: int = 10000) -> None:
    page.wait_for_url(lambda url: "login" not in url.lower(), timeout=timeout)


def assert_logout_visible(page: Page, timeout: int = 10000) -> None:
    page.locator(LOGOUT_ICON).first.wait_for(state="visible", timeout=timeout)


def dismiss_terms_if_present(page: Page, timeout: int = 3000) -> bool:
    """If the post-login T&C dialog is open, accept it and wait for it to close.

    The customer role lands on the dashboard with a "Terms and Conditions"
    mat-dialog (plus a cdk-overlay-backdrop) covering the page. Until it's
    accepted, every click on toolbar/sidebar items is swallowed by the
    backdrop, so any test that interacts with chrome after a customer
    login must call this first.

    No-op when the dialog isn't on screen. Returns True if it was dismissed.
    """
    dialog = page.locator(TERMS_DIALOG).first
    try:
        dialog.wait_for(state="visible", timeout=timeout)
    except Exception:
        return False

    # Tick the "I have read and accept..." checkbox. Material renders a
    # mat-checkbox wrapper where the real <input> is cdk-visually-hidden
    # and a <label> overlay intercepts pointer events — so we click the
    # wrapper itself, which is Material's intended hit target.
    checkbox = dialog.locator('mat-checkbox').first
    checkbox.wait_for(state="visible", timeout=timeout)
    checkbox.click(timeout=timeout)

    accept_btn = dialog.get_by_role("button", name="Accept")
    accept_btn.wait_for(state="visible", timeout=timeout)
    accept_btn.click(timeout=timeout)

    # Wait for the dialog AND its backdrop to detach so subsequent clicks
    # aren't still intercepted.
    dialog.wait_for(state="detached", timeout=timeout)
    page.locator('.cdk-overlay-backdrop-showing').first.wait_for(
        state="detached", timeout=timeout
    )
    return True


def select_tenant(page: Page, label: str | None = None, timeout: int = 10000) -> None:
    """Open the toolbar tenant dropdown and pick a tenant.

    Several roles need a tenant chosen before the dashboard sidebar / nav
    becomes interactive (the dropdown otherwise stays open and intercepts
    clicks on icons in the toolbar). Pass `label` to pick a specific tenant
    (e.g. ``"SET"``); omit to pick the first option.
    """
    trigger = page.locator(TENANT_SELECT_TRIGGER).first
    trigger.wait_for(state="visible", timeout=timeout)
    trigger.click()
    if label:
        option = page.locator("mat-option").filter(has_text=label).first
    else:
        option = page.locator("mat-option").first
    option.wait_for(state="visible", timeout=timeout)
    option.click()
    # Let the overlay close + sidebar settle before interacting further.
    page.wait_for_timeout(300)


def select_tenant_if_needed(page: Page, label: str | None = None, timeout: int = 3000) -> bool:
    """Select a tenant if the dropdown is present; otherwise no-op.

    Returns True if a tenant was selected, False if the dropdown isn't on
    screen (single-tenant role, or a page that doesn't render the toolbar).
    """
    trigger = page.locator(TENANT_SELECT_TRIGGER).first
    try:
        trigger.wait_for(state="visible", timeout=timeout)
    except Exception:
        return False
    select_tenant(page, label=label, timeout=timeout)
    return True


def tenant_dropdown_visible(page: Page, timeout: int = 3000) -> bool:
    """True if the tenant-select trigger is rendered + visible."""
    trigger = page.locator(TENANT_SELECT_TRIGGER).first
    try:
        trigger.wait_for(state="visible", timeout=timeout)
        return True
    except Exception:
        return False


def open_tenant_dropdown(page: Page, timeout: int = 10000) -> None:
    trigger = page.locator(TENANT_SELECT_TRIGGER).first
    trigger.wait_for(state="visible", timeout=timeout)
    trigger.click()
    page.locator("mat-option").first.wait_for(state="visible", timeout=timeout)


def close_tenant_dropdown(page: Page) -> None:
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)


def list_tenant_options(page: Page, timeout: int = 10000) -> list[str]:
    """Open the tenant dropdown, collect option labels, close it again."""
    open_tenant_dropdown(page, timeout=timeout)
    options = page.locator("mat-option")
    texts = [o.inner_text().strip() for o in options.all()]
    close_tenant_dropdown(page)
    return texts


def selected_tenant_label(page: Page) -> str:
    """Return the currently-selected tenant label (or '' if none)."""
    val = page.locator("mat-form-field.navigation-company-select .mat-select-value").first
    if val.count() == 0:
        return ""
    return (val.inner_text() or "").strip()
