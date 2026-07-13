"""Admin-module Playwright helpers shared across tests/admin/*.

Wraps the Suter Admin section: log in, (optionally) pick a tenant, open
Admin from the sidebar, and move between the top tabs (Users, System,
Accounting, Product Groups, Price List, Storages, Alarm DLs) and their
sub-tabs.

Tests still own their own assertions and step bookkeeping (via TestSession
from utils.helpers). These helpers only encapsulate navigation + the
selectors that the Admin screens share, so individual test files stay short.

DOM notes / assumptions (Angular Material app, mirrors auth_helper style):
  * The sidebar "Admin" entry is a text item handled by sidebar_helper.
  * Admin routes live under /admin/* (users, config/system, costUnits,
    equipments, priceList, storages, alarmDLs). Exact segments are taken
    from the coverage CSV (Suter Coverage - Admin.csv).
  * Top tabs render as Material tabs/links; we match them tolerantly by
    role="tab" first, then fall back to exact text, because the live markup
    varies between mat-tab-group and custom nav bars across screens.
Selectors are intentionally defensive (multiple fallbacks) since they are
validated against the live staging DOM at run time, not here.
"""

from playwright.sync_api import Page

from config.credentials import LOGIN_URL
from utils.auth_helper import (
    assert_login_form,
    assert_logout_visible,
    assert_url_left_login,
    click_login,
    dismiss_terms_if_present,
    fill_credentials,
    goto_login,
    select_tenant_if_needed,
)
from utils.sidebar_helper import click_sidebar_item, wait_for_sidebar

# Base origin, derived from the configured login URL
# (e.g. "https://st.sutertechnologies.com").
BASE_URL = LOGIN_URL.rsplit("/login", 1)[0]

# Top-level Admin tabs, in display order (Suter Coverage - Admin.csv 6.001.003).
ADMIN_TOP_TABS = [
    "Users",
    "System",
    "Accounting",
    "Product Groups",
    "Price List",
    "Storages",
    "Alarm DLs",
]

# Admin sub-routes for direct-URL loading (6.001.009). Relative to BASE_URL.
ADMIN_ROUTES = {
    "users": "/admin/users",
    "system": "/admin/config",
    "accounting": "/admin/costUnits",
    "product_groups": "/admin/equipments",
    "price_list": "/admin/priceList",
    "storages": "/admin/storages",
    "alarm_dls": "/admin/alarmDLs",
}

# Product-Groups / Price-List share the same 9 category sub-tabs (6.005.001).
CATEGORY_SUBTABS = [
    "Silos/Tanks",
    "Warm air",
    "Hot water",
    "Peripherals",
    "Tools",
    "Spare parts",
    "Dehumidification",
    "Work",
    "Sales",
]

# System sub-tabs (6.003.001).
SYSTEM_SUBTABS = [
    "Info",
    "Proposal",
    "Attachments",
    "Locations",
    "Currency",
    "Heater curves",
    "Competitors",
    "Equipment",
]

# Accounting sub-tabs (6.004.001).
ACCOUNTING_SUBTABS = [
    "Profit Centers",
    "Cost Elements",
    "Application",
    "Abacus LeArt",
]


# ─────────────────────────────────────────────────────────────────────────────
# Login + open Admin
# ─────────────────────────────────────────────────────────────────────────────


def login(page: Page, email: str, password: str) -> None:
    """Submit the Suter login form and confirm the authenticated state."""
    goto_login(page, LOGIN_URL)
    assert_login_form(page)
    fill_credentials(page, email, password)
    click_login(page)
    assert_url_left_login(page)
    assert_logout_visible(page)


def login_and_open_admin(
    page: Page, email: str, password: str, tenant: str | None = "SET"
) -> None:
    """Full path to a usable Admin screen: login → terms → tenant → Admin.

    `tenant` may be None to skip tenant selection (single-tenant roles).
    """
    login(page, email, password)
    dismiss_terms_if_present(page)
    select_tenant_if_needed(page, tenant)
    open_admin(page)


def open_admin(page: Page, timeout: int = 10000) -> None:
    """Click the sidebar "Admin" item and wait for an /admin/* route."""
    wait_for_sidebar(page, timeout=timeout)
    click_sidebar_item(page, "Admin", timeout=timeout)
    page.wait_for_url(lambda u: "/admin" in u.lower(), timeout=timeout)


def goto_admin_route(page: Page, key: str, timeout: int = 15000) -> None:
    """Navigate directly to an Admin sub-route by key (see ADMIN_ROUTES)."""
    route = ADMIN_ROUTES[key]
    page.goto(f"{BASE_URL}{route}", wait_until="domcontentloaded", timeout=timeout)


# ─────────────────────────────────────────────────────────────────────────────
# Tab navigation + assertions
# ─────────────────────────────────────────────────────────────────────────────


def _tab_locator(page: Page, label: str):
    """Tolerant locator for a tab/sub-tab labelled `label`.

    Tries ARIA role="tab" first (mat-tab / mat-tab-link expose this), then
    falls back to an exact-text match anywhere on the page.
    """
    by_role = page.get_by_role("tab", name=label, exact=True)
    if by_role.count() > 0:
        return by_role.first
    return page.get_by_text(label, exact=True).first


def click_tab(page: Page, label: str, timeout: int = 8000) -> None:
    """Open a top tab or sub-tab by its visible label."""
    tab = _tab_locator(page, label)
    tab.wait_for(state="visible", timeout=timeout)
    tab.click(timeout=timeout)
    page.wait_for_timeout(500)  # let the tab body / data settle


def assert_tabs_present(page: Page, tabs, timeout: int = 8000) -> None:
    """Each label in `tabs` must be visible on the current Admin screen."""
    missing = []
    for label in tabs:
        try:
            _tab_locator(page, label).wait_for(state="visible", timeout=timeout)
        except Exception:
            missing.append(label)
    if missing:
        raise AssertionError(f"Admin tabs missing: {missing}")


def assert_url_contains(page: Page, fragment: str, timeout: int = 8000) -> None:
    """Wait until the current URL contains `fragment` (case-insensitive)."""
    frag = fragment.lower()
    page.wait_for_url(lambda u: frag in u.lower(), timeout=timeout)


def assert_url_has_params(page: Page, params, timeout: int = 8000) -> None:
    """Assert each query-parameter name in `params` is present in the URL."""
    page.wait_for_timeout(300)
    url = page.url
    missing = [p for p in params if p not in url]
    if missing:
        raise AssertionError(f"URL missing query params {missing}: {url}")


def is_tab_active(page: Page, label: str) -> bool:
    """True if the tab labelled `label` is the active/selected one.

    Checks aria-selected, then common active-class markers used by the app
    (active / mat-active / selected) on the element or its ancestors.
    """
    tab = _tab_locator(page, label)
    handle = tab.element_handle()
    if handle is None:
        return False
    return bool(page.evaluate(
        """(el) => {
            for (let n = el; n && n !== document.body; n = n.parentElement) {
                if (n.getAttribute && n.getAttribute('aria-selected') === 'true') return true;
                const cls = (n.className && n.className.toString) ? n.className.toString() : '';
                if (/(^|\\s)(active|mat-active|mat-tab-label-active|selected)(\\s|$)/.test(cls)) return true;
            }
            return false;
        }""",
        handle,
    ))


# ─────────────────────────────────────────────────────────────────────────────
# Shared screen primitives (search, buttons, dialogs, tables)
# ─────────────────────────────────────────────────────────────────────────────


def search_input(page: Page):
    """Locator for the screen's search box (label "Search:" or a search input)."""
    candidates = (
        'input[placeholder*="Search" i]',
        'input[aria-label*="Search" i]',
        'mat-form-field:has-text("Search") input',
    )
    for sel in candidates:
        loc = page.locator(sel).first
        if loc.count() > 0:
            return loc
    return page.locator('input[type="search"]').first


def type_search(page: Page, text: str, timeout: int = 6000) -> None:
    box = search_input(page)
    box.wait_for(state="visible", timeout=timeout)
    box.fill(text)
    page.wait_for_timeout(600)  # debounce / live filter


def clear_search(page: Page, timeout: int = 6000) -> None:
    box = search_input(page)
    box.wait_for(state="visible", timeout=timeout)
    box.fill("")
    page.wait_for_timeout(600)


def click_button(page: Page, name: str, timeout: int = 8000) -> None:
    """Click a button by accessible name (tolerant: role then text)."""
    btn = page.get_by_role("button", name=name)
    if btn.count() == 0:
        btn = page.locator(f'button:has-text("{name}")')
    btn.first.wait_for(state="visible", timeout=timeout)
    btn.first.click(timeout=timeout)


def assert_button_visible(page: Page, name: str, timeout: int = 8000) -> None:
    btn = page.get_by_role("button", name=name)
    if btn.count() == 0:
        btn = page.locator(f'button:has-text("{name}")')
    btn.first.wait_for(state="visible", timeout=timeout)


def dialog(page: Page):
    """Locator for an open Material dialog."""
    return page.locator("mat-dialog-container, .cdk-dialog-container").first


def assert_dialog_open(page: Page, title_contains: str | None = None, timeout: int = 8000) -> None:
    dlg = dialog(page)
    dlg.wait_for(state="visible", timeout=timeout)
    if title_contains:
        dlg.locator(f':text("{title_contains}")').first.wait_for(
            state="visible", timeout=timeout
        )


def close_dialog(page: Page) -> None:
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)


def row_count(page: Page) -> int:
    """Best-effort count of data rows in the current table."""
    for sel in ("table tbody tr", "mat-row", ".mat-row", "[role='row']"):
        loc = page.locator(sel)
        if loc.count() > 0:
            return loc.count()
    return 0
