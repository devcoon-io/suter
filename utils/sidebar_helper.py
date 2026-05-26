"""Sidebar navigation helpers.

The Suter app exposes its primary nav inside one or more `._navigationBar`
blocks. After login (and tenant selection, when required) the sidebar
shows a list of role-dependent items: Profile, Market Place, Dashboard,
Projects, Customers, Equipment, Statistics, Admin, Remote Maintenance,
Log out, etc.

Because the Suter sidebar is split into multiple `_navigationBar` chunks
(profile at the top, helpdesk + remote maintenance + log out at the
bottom, real nav items in between), we *wait* for the sidebar to render
via the marker selector, then assert visibility of items page-wide. The
nav labels we check are unique enough that page-wide text matching is
reliable in practice and avoids fighting Angular's split layout.
"""

from playwright.sync_api import Page

# Any of these signals "the dashboard chrome is rendered".
SIDEBAR_SELECTOR = (
    "._navigationBar, .side-nav-mini-logo, "
    "mat-sidenav, mat-drawer, app-sidenav, app-side-nav, aside, nav.sidenav"
)


def sidebar(page: Page):
    """Return a locator for the first sidebar marker on the page."""
    return page.locator(SIDEBAR_SELECTOR).first


def wait_for_sidebar(page: Page, timeout: int = 10000) -> None:
    sidebar(page).wait_for(state="visible", timeout=timeout)


def assert_sidebar_has(page: Page, items, timeout: int = 5000) -> None:
    """Each label in `items` must be visible somewhere on the dashboard."""
    wait_for_sidebar(page, timeout=timeout)
    missing = []
    for label in items:
        loc = page.get_by_text(label, exact=True).first
        try:
            loc.wait_for(state="visible", timeout=timeout)
        except Exception:
            missing.append(label)
    if missing:
        raise AssertionError(f"Sidebar is missing expected items: {missing}")


def assert_sidebar_missing(page: Page, items, settle_ms: int = 500) -> None:
    """None of `items` should be visible on the dashboard."""
    wait_for_sidebar(page, timeout=5000)
    page.wait_for_timeout(settle_ms)
    present = []
    for label in items:
        loc = page.get_by_text(label, exact=True)
        if loc.count() > 0 and loc.first.is_visible():
            present.append(label)
    if present:
        raise AssertionError(f"Sidebar should not show: {present}")


def click_sidebar_item(page: Page, label: str, timeout: int = 5000) -> None:
    wait_for_sidebar(page, timeout=timeout)
    page.get_by_text(label, exact=True).first.click(timeout=timeout)


def is_sidebar_item_active(page: Page, label: str) -> bool:
    """Return True if the row containing `label` looks like the active route.

    The Suter UI marks the active item with class `active` on the inner
    <a>, e.g. <a class="active">…<span>Dashboard</span>…</a>. We also fall
    back to `mat-active` / `selected` / `is-active` and `aria-current` for
    forward-compatibility with other Material themes.
    """
    item = page.get_by_text(label, exact=True).first
    handle = item.element_handle()
    if handle is None:
        return False
    return bool(page.evaluate(
        """(el) => {
            for (let n = el; n && n !== document.body; n = n.parentElement) {
                const cls = (n.className && n.className.toString) ? n.className.toString() : '';
                if (/(^|\\s)(active|mat-active|selected|is-active)(\\s|$)/.test(cls)) return true;
                if (n.getAttribute && n.getAttribute('aria-current')) return true;
            }
            return false;
        }""",
        handle,
    ))
