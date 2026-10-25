"""Project page, Devices tab (app-project-gantt-chart-tree) hooks.

Markup on origin/staging since 2026-10-12 (commit 8440c8508 "implemented storage
selector in project-edit device section"):

    mat-form-field.pr-20              <- search input (no mat-select)
    div.pr-20
        mat-form-field  (Product Group)  mat-select  <- group filter
        mat-form-field  (Storage)        mat-select  <- storage filter
    ul.devices-list li.device_drag     <- draggable physical devices

The old `mat-form-field.pr-20 mat-select` (group filter directly in a
`mat-form-field.pr-20`) is gone. Labels are translated, so the selects are
addressed by position inside the `div.pr-20` row, scoped to the component.
"""

COMPONENT = "app-project-gantt-chart-tree"
FILTER_ROW = f"{COMPONENT} div.pr-20"
PRODUCT_GROUP_SELECT = f"{FILTER_ROW} mat-form-field:nth-of-type(1) mat-select"
STORAGE_SELECT = f"{FILTER_ROW} mat-form-field:nth-of-type(2) mat-select"
DEVICE_ITEMS = f"{COMPONENT} ul.devices-list li.device_drag"


def product_group_select(page):
    """Locator of the Devices-tab Product Group filter (old pr-20 dropdown)."""
    return page.locator(PRODUCT_GROUP_SELECT).first


def storage_select(page):
    """Locator of the Devices-tab Storage filter (added 2026-10-12)."""
    return page.locator(STORAGE_SELECT).first


def select_product_group(page, group_name, timeout=10000):
    """Open the Product Group filter and pick the option containing group_name.

    Waits until the select shows the picked group, which is when the component
    has re-filtered `ul.devices-list`.
    """
    sel = product_group_select(page)
    sel.wait_for(state="visible", timeout=timeout)
    sel.click()
    opt = page.locator("mat-option", has_text=group_name).first
    opt.wait_for(state="visible", timeout=timeout)
    opt.click()
    page.locator("mat-option").first.wait_for(state="hidden", timeout=timeout)
    sel.locator(".mat-select-value", has_text=group_name).wait_for(
        state="visible", timeout=timeout)
    return sel
