"""Customers (CRM) Sales region filter: expected options and filter verification.

How the app does it (origin/staging, unchanged since 2024; confirmed by manual-qa Q-20261024-1):
- Options = "All" + the tenant's own region records from `GET /api/salesRegion`
  (companyId of the session), sorted client side with `a.name.localeCompare(b.name)`.
- Filtering sends the picked names as `salesRegions=` to `GET /api/customersByQuery`, which
  matches them EXACTLY against the free-text `customer.salesRegion`.

So the options are data, never hardcoded names. On SET (2026-10-24) the tenant owns one record
("QA2353 CH Kontrolle", a manual-qa leftover) while its customers still carry the old names
11..20, so no option matches any customer: that is a staging data gap, reported as SKIP.
"""

import re
from urllib.parse import unquote

from utils.silo_qa import api

ALL_LABEL = {"en": "All", "de": "Alle", "fr": "Tous"}
REGION_LABEL = {"en": "Sales region", "de": "Vertriebsregion", "fr": "Région de vente"}


def tenant_sales_region_names(page):
    """Region names the dropdown must offer, in the order the app renders them."""
    res = api(page, "/api/salesRegion")
    data = res.get("json")
    assert res.get("status") == 200 and isinstance(data, list), \
        f"GET /api/salesRegion -> {res.get('status')} {str(data)[:200]}"
    names = [r.get("name") or "" for r in data]
    return page.evaluate("ns => [...ns].sort((a, b) => a.localeCompare(b))", names)


def rendered_options(page, select):
    """Open a mat-select, return its option texts in order, close it again."""
    select.wait_for(state="visible", timeout=5000)
    select.click()
    opts = page.locator(".cdk-overlay-pane mat-option")
    opts.first.wait_for(state="visible", timeout=5000)
    texts = [t.strip() for t in opts.all_inner_texts()]
    page.keyboard.press("Escape")
    opts.first.wait_for(state="hidden", timeout=5000)
    return texts


def expected_options(page, lang="en"):
    return [ALL_LABEL[lang]] + tenant_sales_region_names(page)


def card_regions(page, lang="en"):
    """Sales region value of every customer card on the current page."""
    return page.evaluate(
        """(label) => [...document.querySelectorAll('.secondary-title')]
              .filter(e => e.innerText.trim() === label)
              .map(e => {
                const d = e.parentElement.querySelector('.secondary-title-description');
                return d ? d.innerText.trim() : null;
              })""",
        REGION_LABEL[lang],
    )


def apply_region_filter(page, select, region, all_label, apply_button):
    """Pick exactly `region` in the Sales region filter, press its Apply button and return the
    `GET /api/customersByQuery` response the app made for it ({customers, count})."""
    select.click()
    opts = page.locator(".cdk-overlay-pane mat-option")
    opts.first.wait_for(state="visible", timeout=5000)
    target = opts.filter(has_text=re.compile(rf"^\s*{re.escape(region)}\s*$")).first
    if target.get_attribute("aria-selected") != "true":
        target.click()
    with page.expect_response(lambda r: "/api/customersByQuery" in r.url
                              and f"salesRegions={region}" in unquote(r.url), timeout=15000) as resp:
        apply_button().click()
    body = resp.value.json() or {}
    _wait_for_rendered_total(page, body.get("count"))
    return body


def reset_region_filter(page, select, all_label, apply_button):
    """Back to "All" (the app's default: nothing selected)."""
    select.click()
    opts = page.locator(".cdk-overlay-pane mat-option")
    opts.first.wait_for(state="visible", timeout=5000)
    opts.filter(has_text=re.compile(rf"^\s*{re.escape(all_label)}\s*$")).first.click()
    with page.expect_response(lambda r: "/api/customersByQuery" in r.url, timeout=15000) as resp:
        apply_button().click()
    body = resp.value.json() or {}
    _wait_for_rendered_total(page, body.get("count"))
    return body


def _wait_for_rendered_total(page, count, timeout=10000):
    """The response lands before Angular re-renders the pager: wait until the total shown in
    `div.current-pages` is the response's count, so reads after this see the new list."""
    if count is None:
        return
    page.wait_for_function(
        """(n) => { const e = document.querySelector('div.current-pages');
                    const m = e && e.innerText.match(/\\d+/g);
                    return m ? Number(m[m.length - 1]) === n : n === 0; }""",
        arg=count, timeout=timeout)
