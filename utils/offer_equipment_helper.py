"""Make sure step 2 of the proposal wizard holds at least one equipment line.

Why: the wizard refuses to create a proposal without equipment ("The project doesn't contain
any equipment"). The line normally comes from the product template (Admin > Cost Units).
Some staging tenants have no template equipment for an application (E4R Sales and
Dehumidification, EBR, HKU), so the tests add one line by hand, the way
tests/create_project/dehumidification/test_create_offer_dehum_e4r.py does:
step 2 add_circle > Category > Group > Price class > Ok.

Source (origin/staging, read 2026-10-27):
- offer-request.component.html: <app-step-two> exists only while step 2 is the active step.
- step-two.component.html: one add_circle per object for Sales (cost unit 200), one per
  section table header for the other applications; lines are tr[mat-row].
- proposal-dialog.component.html: Category = mat-select[formcontrolname=class] (fixed list of
  types, the same for every tenant), Group = [formcontrolname=group] (the tenant's groups for
  that category), Price class = [formcontrolname=priceList] (the group's price lists, hidden
  for Category "None"), Ok is disabled until the form is valid.
- Angular Material 14 mat-select does not open its panel when it has no options, so "the
  panel did not open" means "nothing offered".

Rule: when the template already brought a line, change nothing. Otherwise take the first
Category that offers a Group, the first Group that offers a Price class, and the first Price
class. Raise TenantDataGap only when the dialog itself offers no Group in any Category.
"""

from __future__ import annotations

from utils.data_gaps import TenantDataGap

STEP_TWO = "app-step-two"
STEP_TWO_ROWS = "app-step-two tr.mat-row"
ADD_ITEM_ICON = 'app-step-two mat-icon:text-is("add_circle")'
ITEM_DIALOG = 'mat-dialog-container:has(mat-select[formcontrolname="class"])'
CONFIRM_DIALOG = 'mat-dialog-container:not(:has(mat-select[formcontrolname="class"]))'
SELECT_PANEL = "div.cdk-overlay-pane .mat-select-panel"

# Category labels that carry no group/price list ("none" type), in the UI languages.
_NONE_LABELS = {"none", "keine", "kein", "aucun", "aucune", "-"}


def _wait_for_step_two(page, timeout):
    """Wait until step 2 is shown. Clears the duplicate-address confirm on the way (every test
    project shares one address, so 'A project with this address already exists' can gate the
    first Next). Returns False when step 2 never appeared."""
    step_two = page.locator(STEP_TWO).first
    confirm_ok = page.locator(f'{CONFIRM_DIALOG} button:has-text("Ok")').first
    either = page.locator(f'{STEP_TWO}, {CONFIRM_DIALOG}').first
    for _ in range(3):
        try:
            either.wait_for(state="visible", timeout=timeout)
        except Exception:  # noqa: BLE001
            return False
        if step_two.is_visible():
            return True
        try:
            confirm_ok.click(timeout=3000)
            page.locator(CONFIRM_DIALOG).first.wait_for(state="hidden", timeout=5000)
        except Exception:  # noqa: BLE001
            pass
    return step_two.is_visible()


def step_two_line_count(page):
    return page.locator(STEP_TWO_ROWS).count()


def _wait_for_template_lines(page, timeout):
    """Template lines are pushed into the proposal before step 2 renders, but the table can
    paint a moment after the step header. Wait (bounded) for a row; True when one shows."""
    try:
        page.locator(STEP_TWO_ROWS).first.wait_for(state="visible", timeout=timeout)
        return True
    except Exception:  # noqa: BLE001
        return False


def _open_select(page, select, panel_timeout=2500):
    """Open a mat-select; return the visible option labels (empty when nothing is offered)."""
    panel = page.locator(SELECT_PANEL).first
    select.scroll_into_view_if_needed()
    select.click()
    try:
        panel.wait_for(state="visible", timeout=panel_timeout)
    except Exception:  # noqa: BLE001
        return []  # Material 14 keeps the panel closed when there are no options
    opts = panel.locator("mat-option")
    return [(opts.nth(i).inner_text() or "").strip() for i in range(opts.count())]


def _close_panel(page):
    panel = page.locator(SELECT_PANEL).first
    if panel.count() and panel.is_visible():
        page.keyboard.press("Escape")
        panel.wait_for(state="hidden", timeout=5000)


def _choose(page, index):
    panel = page.locator(SELECT_PANEL).first
    panel.locator("mat-option").nth(index).click()
    panel.wait_for(state="hidden", timeout=5000)


def _close_item_dialog(page):
    dialog = page.locator(ITEM_DIALOG).first
    if not dialog.count():
        return
    try:
        _close_panel(page)
        dialog.locator('button[aria-label="close dialog"]').first.click(timeout=3000)
        dialog.wait_for(state="hidden", timeout=5000)
    except Exception:  # noqa: BLE001
        page.keyboard.press("Escape")


def ensure_step_two_equipment(page, *, step_timeout=20000, template_timeout=4000, max_groups=6):
    """Call right after the first Next of the proposal wizard (on step 2).

    Returns a dict:
      {"source": "template", "lines": n}                       template brought equipment
      {"source": "manual", "category", "group", "price_class"} one line added by hand
      {"source": "no-step-two"}                                step 2 never appeared; the
                                                               caller's own checks decide
    Raises TenantDataGap when the add-item dialog offers no Group in any Category.
    """
    if not _wait_for_step_two(page, step_timeout):
        return {"source": "no-step-two"}
    if _wait_for_template_lines(page, template_timeout):
        return {"source": "template", "lines": step_two_line_count(page)}

    add_icon = page.locator(ADD_ITEM_ICON).first
    try:
        add_icon.wait_for(state="visible", timeout=10000)
    except Exception as exc:  # noqa: BLE001
        raise TenantDataGap("step 2 shows no equipment line and no add-item (add_circle) control, "
                            "so the proposal has no object to add equipment to") from exc
    add_icon.scroll_into_view_if_needed()
    add_icon.click()
    dialog = page.locator(ITEM_DIALOG).first
    dialog.wait_for(state="visible", timeout=10000)

    category = dialog.locator('mat-select[formcontrolname="class"]').first
    group = dialog.locator('mat-select[formcontrolname="group"]').first
    price = dialog.locator('mat-select[formcontrolname="priceList"]').first
    ok = dialog.locator('mat-dialog-actions button[color="primary"]:not([disabled])').first

    categories = _open_select(page, category)
    _close_panel(page)
    if not categories:
        _close_item_dialog(page)
        raise TenantDataGap("the step 2 add-item dialog offers no Category")

    seen = {}       # category label -> number of groups offered
    fallback = None  # (cat_idx, cat_label, grp_idx, grp_label): a group without a price class
    chosen = None
    for c_idx, c_label in enumerate(categories):
        if c_label.lower() in _NONE_LABELS:
            continue
        _open_select(page, category)
        _choose(page, c_idx)
        groups = _open_select(page, group)
        _close_panel(page)
        seen[c_label] = len(groups)
        for g_idx, g_label in enumerate(groups[:max_groups]):
            _open_select(page, group)
            _choose(page, g_idx)
            prices = _open_select(page, price) if price.count() else []
            if prices:
                _choose(page, 0)
                chosen = (c_label, g_label, prices[0])
                break
            _close_panel(page)
            if fallback is None:
                fallback = (c_idx, c_label, g_idx, g_label)
        if chosen:
            break

    if not chosen and fallback:
        c_idx, c_label, g_idx, g_label = fallback
        _open_select(page, category)
        _choose(page, c_idx)
        _open_select(page, group)
        _choose(page, g_idx)
        chosen = (c_label, g_label, None)

    if not chosen:
        _close_item_dialog(page)
        offered = ", ".join(f"{k}: {v} groups" for k, v in seen.items()) or "none"
        raise TenantDataGap("the template brought no equipment and the step 2 add-item dialog "
                            f"offers no Group in any Category ({offered}), so no equipment line "
                            "can be added")

    try:
        ok.wait_for(state="visible", timeout=8000)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"add-item dialog Ok stayed disabled after choosing {chosen}") from exc
    ok.click()
    dialog.wait_for(state="hidden", timeout=10000)
    page.locator(STEP_TWO_ROWS).first.wait_for(state="visible", timeout=10000)
    return {"source": "manual", "category": chosen[0], "group": chosen[1],
            "price_class": chosen[2], "lines": step_two_line_count(page)}


def describe(result):
    """One line for a step record."""
    src = result.get("source")
    if src == "template":
        return f"Step 2: template brought {result.get('lines')} equipment line(s)"
    if src == "manual":
        pc = result.get("price_class") or "no price class offered"
        return (f"Step 2: template brought no equipment, added one line by hand "
                f"(Category {result.get('category')} / Group {result.get('group')} / Price class {pc})")
    return "Step 2: step not detected, equipment left to the wizard's own check"
