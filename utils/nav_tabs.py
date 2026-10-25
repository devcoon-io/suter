"""Section and toolbar tab strips (not Angular Material tabs any more).

Since 2026-09-21 the section tabs of a module (Projects: Projects, Proposal, Potential Project,
Silo/Tank Refilling, Time Sheet, Material List, Billing Dashboard, Regions; Marketplace; Admin
company/accounting; equipment silo/heater pages) render through `app-main-nav-bar`, and page
sub-tabs such as the orders list Open / Confirmed / Delivered through `app-toolbar-nav-bar`.
Both are `ul.nav.navbar-nav > li > a`, the active one is `li.active`.

Pages that still use `a[mat-tab-link]` on origin/staging (2026-10-24): the project page
(Overview, Time Sheet, Material List, Proposal/Conditions/Invoicing, Activities, Comments,
Calendar, OwnCloud, Energy consumption...), its Devices/Overview strip in the gantt tree, the
customer page (General, Contacts, Discounts, Price List, Comments, OwnCloud), admin price list
and product groups, equipment detail pages. Keep `a[mat-tab-link]` there.
"""

import re

NAV_BARS = "app-main-nav-bar, app-toolbar-nav-bar"
NAV_LINKS = "app-main-nav-bar ul.nav li a, app-toolbar-nav-bar ul.nav li a"


def nav_tab(page, label):
    """Locator of the section/toolbar tab whose text is exactly `label` (case-insensitive,
    the orders labels are rendered through a capitalize pipe)."""
    return page.locator(NAV_LINKS, has_text=re.compile(rf"^\s*{re.escape(label)}\s*$", re.I)).first


def active_nav_tab_text(page):
    """Text of the active tab in the toolbar strip if there is one, else the section strip."""
    for bar in ("app-toolbar-nav-bar", "app-main-nav-bar"):
        loc = page.locator(f"{bar} ul.nav li.active a")
        if loc.count():
            return loc.first.inner_text().strip()
    return None
