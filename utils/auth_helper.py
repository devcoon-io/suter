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
# Tenant switcher (SILO-2339 sidebar rework, on staging since 2026-10-20).
# The old toolbar `mat-form-field.navigation-company-select mat-select` is gone
# on desktop. Inside the sidebar a `mat-form-field.navigation-company-select
# .tenant-select` still exists, but it is the LANGUAGE picker for the customer
# role, so never use that class for tenants.
# The switcher is a button in the sidebar `.tenant-row`:
#   - expanded rail: button.tenant-switcher (name + alias + unfold caret)
#   - collapsed rail: button.tenant-switcher.tenant-switcher-mini (logo only)
#   - phone widths: button.bottom-nav-tenant in the bottom nav
# Clicking it opens a CDK overlay `.tenant-list` of `button.tenant-option`
# cards (logo, `.tenant-name`, `.tenant-alias`). With no tenant picked the
# button reads "Company" and `.tenant-alias` is empty.
TENANT_SWITCHER_MAIN = "button.tenant-switcher:not(.tenant-switcher-mini)"
TENANT_SWITCHER_MINI = "button.tenant-switcher-mini"
TENANT_SWITCHER_PHONE = "button.bottom-nav-tenant"
TENANT_SWITCHER_ANY = (
    f"{TENANT_SWITCHER_MAIN}:visible, {TENANT_SWITCHER_MINI}:visible, "
    f"{TENANT_SWITCHER_PHONE}:visible"
)
RAIL_EXPAND_TOGGLE = ".side-nav-mini-toggle button.rail-toggle"
TENANT_LIST = ".tenant-list"
TENANT_OPTION = ".tenant-option:visible"
# Kept for callers that import it: now the expanded sidebar switcher button.
TENANT_SELECT_TRIGGER = TENANT_SWITCHER_MAIN
# Never selected by helpers (hard rule: the DIV tenant is not testable).
FORBIDDEN_TENANTS = ("DIV",)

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
    # and a <label> overlay intercepts pointer events, so we click the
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


def _ensure_rail_expanded(page: Page, timeout: int = 10000) -> None:
    """Make the expanded tenant switcher reachable.

    The collapsed rail shows a logo-only switcher whose list has no alias
    text, so options cannot be told apart by label. Expand the rail first.
    The rail state is only a per-browser localStorage flag, so this changes
    no server data. On phone widths (bottom nav) this is a no-op.
    """
    main = page.locator(f"{TENANT_SWITCHER_MAIN}:visible").first
    if main.count():
        return
    toggle = page.locator(f"{RAIL_EXPAND_TOGGLE}:visible").first
    if page.locator(f"{TENANT_SWITCHER_MINI}:visible").count() and toggle.count():
        toggle.click()
        page.locator(TENANT_SWITCHER_MAIN).first.wait_for(state="visible", timeout=timeout)


def _visible_switcher(page: Page, timeout: int):
    sw = page.locator(TENANT_SWITCHER_ANY).first
    sw.wait_for(state="visible", timeout=timeout)
    return sw


def _option_for(page: Page, label: str):
    """Option card whose alias equals `label` (case-insensitive), falling
    back to a card whose full name contains it."""
    opts = page.locator(TENANT_OPTION)
    want = label.strip().upper()
    for i in range(opts.count()):
        alias = (opts.nth(i).locator(".tenant-alias").first.text_content() or "").strip()
        if alias.upper() == want:
            return opts.nth(i), alias
    for i in range(opts.count()):
        name = (opts.nth(i).locator(".tenant-name").first.text_content() or "").strip()
        if want in name.upper():
            alias = (opts.nth(i).locator(".tenant-alias").first.text_content() or "").strip()
            return opts.nth(i), alias
    return None, ""


def tenant_list_open(page: Page) -> bool:
    return page.locator(TENANT_OPTION).count() > 0


def selected_tenant(page: Page) -> dict:
    """{"name", "alias", "logo"} shown on the switcher button.

    alias is "" when no tenant is picked yet (button reads "Company").
    logo is the <img> src, or "" when the default building icon is shown.
    """
    _ensure_rail_expanded(page)
    btn = page.locator(f"{TENANT_SWITCHER_MAIN}:visible").first
    if not btn.count():
        return {"name": "", "alias": "", "logo": ""}
    name = (btn.locator(".tenant-name").first.text_content() or "").strip() if btn.locator(".tenant-name").count() else ""
    alias = (btn.locator(".tenant-alias").first.text_content() or "").strip() if btn.locator(".tenant-alias").count() else ""
    img = btn.locator(".tenant-logo img")
    logo = (img.first.get_attribute("src") or "") if img.count() else ""
    return {"name": name, "alias": alias, "logo": logo}


def open_tenant_dropdown(page: Page, timeout: int = 10000) -> None:
    """Open the sidebar tenant list (expanding a collapsed rail first)."""
    if tenant_list_open(page):
        return
    _ensure_rail_expanded(page, timeout=timeout)
    _visible_switcher(page, timeout).click()
    page.locator(TENANT_OPTION).first.wait_for(state="visible", timeout=timeout)
    # The transparent backdrop only takes clicks once CDK adds the
    # "-showing" class, a frame or more after the list renders (longer while
    # the dashboard is still loading after a switch). An outside click before
    # that lands on the page and leaves the list open.
    try:
        page.locator(".cdk-overlay-backdrop.cdk-overlay-backdrop-showing").first.wait_for(
            state="attached", timeout=timeout
        )
    except Exception:
        pass


def close_tenant_dropdown(page: Page, timeout: int = 5000) -> None:
    """Close the tenant list (Escape, then backdrop click as a fallback)."""
    if not tenant_list_open(page):
        return
    page.keyboard.press("Escape")
    try:
        page.locator(TENANT_LIST).first.wait_for(state="detached", timeout=timeout)
        return
    except Exception:
        pass
    backdrop = page.locator(".cdk-overlay-transparent-backdrop").first
    if backdrop.count():
        backdrop.click(force=True)
    page.locator(TENANT_LIST).first.wait_for(state="detached", timeout=timeout)


def list_tenant_option_details(page: Page, timeout: int = 10000) -> list[dict]:
    """Open the list, return [{"name", "alias"}] in display order, close it."""
    open_tenant_dropdown(page, timeout=timeout)
    out = []
    opts = page.locator(TENANT_OPTION)
    for i in range(opts.count()):
        o = opts.nth(i)
        out.append({
            "name": (o.locator(".tenant-name").first.text_content() or "").strip() if o.locator(".tenant-name").count() else "",
            "alias": (o.locator(".tenant-alias").first.text_content() or "").strip() if o.locator(".tenant-alias").count() else "",
        })
    close_tenant_dropdown(page)
    return out


def list_tenant_options(page: Page, timeout: int = 10000) -> list[str]:
    """Open the tenant list, collect the option aliases, close it again."""
    return [d["alias"] or d["name"] for d in list_tenant_option_details(page, timeout=timeout)]


def select_tenant(page: Page, label: str | None = None, timeout: int = 15000) -> bool:
    """Pick a tenant from the sidebar switcher and wait for the switch to land.

    `label` is the tenant alias (e.g. "SET"); a full-name fragment also works.
    Omit it to pick the first listed tenant. DIV is never selected.
    When the tenant is already the current one the app does nothing, so the
    list is just closed. Otherwise this waits for POST /api/reLogin and for
    the switcher to show the new alias. Returns True on success.
    """
    if label and label.strip().upper() in FORBIDDEN_TENANTS:
        raise ValueError(f"Refusing to select tenant {label}: it must not be tested")
    open_tenant_dropdown(page, timeout=timeout)
    if label:
        option, alias = _option_for(page, label)
        if option is None:
            close_tenant_dropdown(page)
            raise AssertionError(f"Tenant '{label}' not in switcher list: {list_tenant_options(page)}")
    else:
        option, alias = None, ""
        opts = page.locator(TENANT_OPTION)
        for i in range(opts.count()):
            a = (opts.nth(i).locator(".tenant-alias").first.text_content() or "").strip()
            if a.upper() not in FORBIDDEN_TENANTS:
                option, alias = opts.nth(i), a
                break
        if option is None:
            raise AssertionError("No selectable tenant in switcher list")

    if "selected" in (option.get_attribute("class") or "").split():
        option.click()
        page.locator(TENANT_LIST).first.wait_for(state="detached", timeout=timeout)
        return True

    with page.expect_response(
        lambda r: r.url.endswith("/api/reLogin") and r.request.method == "POST",
        timeout=timeout,
    ) as resp_info:
        option.click()
    resp = resp_info.value
    if resp.status != 200:
        raise AssertionError(f"POST /api/reLogin returned {resp.status} for tenant {alias}")
    page.locator(TENANT_LIST).first.wait_for(state="detached", timeout=timeout)
    if page.locator(f"{TENANT_SWITCHER_MAIN}:visible").count():
        page.wait_for_function(
            """([sel, alias]) => {
                const b = document.querySelector(sel);
                const a = b && b.querySelector('.tenant-alias');
                return !!a && a.textContent.trim() === alias;
            }""",
            arg=[TENANT_SWITCHER_MAIN, alias],
            timeout=timeout,
        )
    return True


def select_tenant_if_needed(page: Page, label: str | None = None, timeout: int = 5000) -> bool:
    """Select a tenant if the switcher is present; otherwise no-op.

    Returns True if a tenant was selected, False if no switcher is on screen
    (single-tenant role, or a page without the sidebar).
    """
    if not tenant_dropdown_visible(page, timeout=timeout):
        return False
    return select_tenant(page, label=label, timeout=max(timeout, 15000))


def tenant_dropdown_visible(page: Page, timeout: int = 3000) -> bool:
    """True if a tenant switcher button (expanded, collapsed or phone) is visible."""
    try:
        page.locator(TENANT_SWITCHER_ANY).first.wait_for(state="visible", timeout=timeout)
        return True
    except Exception:
        return False


def selected_tenant_label(page: Page) -> str:
    """Alias of the current tenant on the switcher ("" when none is picked)."""
    return selected_tenant(page)["alias"]
