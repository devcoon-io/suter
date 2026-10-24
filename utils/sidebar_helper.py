"""Sidebar navigation helpers.

The Suter app exposes its primary nav inside one or more `._navigationBar`
blocks. After login (and tenant selection, when required) the sidebar
shows a list of role-dependent items: Inbox, Marketplace, Dashboard,
Projects, Customers, Equipment, Statistics, Admin, Help & Support, the
profile entry (the user's name), Log out, etc.

SILO-2339 sidebar rework (on staging since 2026-10-20):
  - "Market Place" is now "Marketplace" (old label is mapped below).
  - The profile entry is `a.user-account-link` showing the user's name with
    a person icon; the old account_circle icon is gone.
  - Remote maintenance, email/phone support and the service platform moved
    into the "Help & Support" popover (`a.help-link` opens `.help-card`).
  - The tenant switcher is in the sidebar; see utils/auth_helper.py.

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


# Labels renamed by SILO-2339, so callers passing the old text keep working.
LABEL_ALIASES = {"Market Place": "Marketplace"}

PROFILE_LINK = "a.user-account-link"
LOGOUT_LINK = "a.logout-link"
HELP_LINK = "a.help-link"
HELP_CARD = ".help-card"
HELP_CARD_ITEM = ".help-card a.help-card-item"


def _label(label: str) -> str:
    return LABEL_ALIASES.get(label, label)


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
        loc = page.get_by_text(_label(label), exact=True).first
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
        loc = page.get_by_text(_label(label), exact=True)
        if loc.count() > 0 and loc.first.is_visible():
            present.append(label)
    if present:
        raise AssertionError(f"Sidebar should not show: {present}")


def click_sidebar_item(page: Page, label: str, timeout: int = 5000) -> None:
    wait_for_sidebar(page, timeout=timeout)
    page.get_by_text(_label(label), exact=True).first.click(timeout=timeout)


def is_sidebar_item_active(page: Page, label: str) -> bool:
    """Return True if the row containing `label` looks like the active route.

    The Suter UI marks the active item with class `active` on the inner
    <a>, e.g. <a class="active">...<span>Dashboard</span>...</a>. We also fall
    back to `mat-active` / `selected` / `is-active` and `aria-current` for
    forward-compatibility with other Material themes.
    """
    item = page.get_by_text(_label(label), exact=True).first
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


def profile_link(page: Page):
    """The sidebar profile entry (user's name + person icon), visible variant."""
    return page.locator(f"{PROFILE_LINK}:visible").first


def open_my_account(page: Page, timeout: int = 10000) -> None:
    """Click the sidebar profile entry and wait for the My Account route."""
    wait_for_sidebar(page, timeout=timeout)
    profile_link(page).click(timeout=timeout)
    page.wait_for_url(lambda u: "myaccount" in u.lower(), timeout=timeout)


def open_help(page: Page, timeout: int = 10000):
    """Open the "Help & Support" popover and return its card locator."""
    wait_for_sidebar(page, timeout=timeout)
    card = page.locator(HELP_CARD).first
    if not card.is_visible():
        page.locator(f"{HELP_LINK}:visible").first.click(timeout=timeout)
    card.wait_for(state="visible", timeout=timeout)
    return card


def close_help(page: Page, timeout: int = 5000) -> None:
    card = page.locator(HELP_CARD).first
    if not card.count():
        return
    close = page.locator(".help-card-close").first
    if close.is_visible():
        close.click(timeout=timeout)
    else:
        page.keyboard.press("Escape")
    card.wait_for(state="detached", timeout=timeout)


def help_items(page: Page, timeout: int = 10000) -> list[dict]:
    """[{"title", "detail", "href"}] for each entry of the Help & Support card
    (Email support, Call support, Service platform, Remote Maintenance)."""
    open_help(page, timeout=timeout)
    out = []
    items = page.locator(HELP_CARD_ITEM)
    for i in range(items.count()):
        it = items.nth(i)
        out.append({
            "title": (it.locator("b").first.text_content() or "").strip(),
            "detail": (it.locator("small").first.text_content() or "").strip(),
            "href": it.get_attribute("href") or "",
        })
    return out
