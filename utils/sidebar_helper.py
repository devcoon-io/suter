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
    """Return a locator for the first VISIBLE sidebar marker on the page.

    After SILO-2339 the rail renders several `._navigationBar` blocks and the
    first one in DOM order can be hidden (seen for super_user on
    /superAdmin/config), so `.first` alone waited on a hidden node forever.
    """
    visible = ", ".join(f"{part.strip()}:visible" for part in SIDEBAR_SELECTOR.split(","))
    return page.locator(visible).first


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


# Help & Support popover entries on staging (side-nav-bar.component.html, SILO-2339).
EXPECTED_HELP_ITEMS = [
    {"title": "Email support", "detail": "support@sutergruppe.ch", "href": "mailto:support@sutergruppe.ch"},
    {"title": "Call support", "detail": "+41 44 743 51 50", "href": "tel:+41447435150"},
    {"title": "Service platform", "detail": "sutergruppe.atlassian.net",
     "href": "https://sutergruppe.atlassian.net/servicedesk/customer/portal/1"},
    {"title": "Remote Maintenance", "detail": "Start a remote session",
     "href": "https://www.pcvisit.de/kundenbereich/downloads/"},
]


def assert_help_and_support(page: Page, timeout: int = 10000) -> list[dict]:
    """Assert the SILO-2339 help structure and return the card entries.

    - "Help & Support" is a sidebar item.
    - Remote Maintenance and the support e-mail are NOT shown in the sidebar
      itself any more (only inside the popover).
    - The popover lists exactly Email support, Call support, Service platform
      and Remote Maintenance, in that order, with their detail text and links,
      plus the helpdesk hours and an availability status matching Zurich time.
    The popover is closed again before returning. English UI expected.
    """
    wait_for_sidebar(page, timeout=timeout)
    close_help(page)
    page.locator(f"{HELP_LINK}:visible").first.wait_for(state="visible", timeout=timeout)
    for text in ("Remote Maintenance", "support@sutergruppe.ch"):
        loc = page.get_by_text(text, exact=True)
        if loc.count() and loc.first.is_visible():
            raise AssertionError(f"'{text}' is shown in the sidebar outside the Help & Support popover")
    before = support_available_now()
    items = help_items(page, timeout=timeout)
    status = " ".join((page.locator(".help-card .help-card-status").first.text_content() or "").split())
    after = support_available_now()
    close_help(page)
    if items != EXPECTED_HELP_ITEMS:
        raise AssertionError(f"Help & Support entries differ.\nExpected: {EXPECTED_HELP_ITEMS}\nActual:   {items}")
    if HELPDESK_HOURS not in status:
        raise AssertionError(f"Help card status '{status}' does not show the hours '{HELPDESK_HOURS}'")
    if before == after:  # skip the check if the clock crossed 08:00/17:00 meanwhile
        want = "Available now" if before else "Currently unavailable"
        if not status.startswith(want):
            raise AssertionError(f"Help card status '{status}' should start with '{want}' (Europe/Zurich time)")
    return items


HELPDESK_HOURS = "Mon-Fri 08:00 - 17:00"


def support_available_now() -> bool:
    """Mirror of SideNavBarComponent.isSupportAvailable: Mon-Fri 08:00-17:00 Zurich."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Europe/Zurich"))
    return now.weekday() < 5 and 8 <= now.hour < 17
