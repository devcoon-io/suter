"""Reusable A-to-B project flow for the Invoicing Preparation test.

`build_active_project_with_timesheet(page, step)` creates a fresh Warm-Air S 150
project, drives it Ordered -> Ready -> Active (assigning a physical S 150 device via
drag-and-drop), then adds a billable Time Sheet entry and signs + confirms it — leaving
the project at its 1st-invoice state with accumulated Service. Returns the project name.

The selectors here are copied from the proven `test_invoice_timesheet_set.py` flow. The
caller passes a `step(name, status, page=None, details=None)` callback used to record
milestone progress (and screenshots).
"""

import time
from datetime import datetime, UTC

from utils.customer_helper import pick_first_non_red_customer_option
from utils.timesheet_sign_helper import describe as describe_signed
from utils.timesheet_sign_helper import handle_signed_documents_dialog
from utils.data_gaps import TenantDataGap, raise_if_abacus_order_gap
from utils.project_nav import open_project_in_state, open_time_sheet_tab, project_id_from_url
from utils.silo_qa import api
from utils.project_devices_helper import product_group_select


def retry_step(func, max_attempts=3, wait_seconds=6):
    last_error = None
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < max_attempts:
                time.sleep(wait_seconds)
            continue
    raise last_error


def commit_preparation_if_present(page):
    """On the Invoicing → Billing view, release the 1st-invoice Preparation gate.

    Since the billing backend was fixed, the `invoice` button is DISABLED on a project's
    first invoice until "Preparation" is committed. This helper clicks Preparation (if it
    is present and enabled) and confirms the "Are you sure?" warning, unlocking `invoice`.

    It is a safe no-op when Preparation is absent (e.g. not a 1st invoice / not an
    Akonto-or-final status), so existing invoicing tests can call it unconditionally
    before their invoice click. Returns True only if a preparation was actually committed.
    """
    prep = page.locator(
        'button:has-text("Preparation"), button:has-text("Vorbereitung"), button:has-text("Préparation")'
    ).first
    try:
        if prep.count() and prep.is_visible() and prep.is_enabled():
            prep.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            prep.click()
            page.wait_for_timeout(1500)
            ok = page.locator('button:has-text("Ok"), button:has-text("ok"), button:has-text("Yes")').first
            ok.wait_for(state="visible", timeout=5000)
            ok.click()
            page.wait_for_timeout(3000)
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


EMPLOYED_TIMESHEET_EMPLOYEE = "Reto Kaeser"


def no_equipment_templates(page):
    """True when the proposal form shows no equipment row at all for the chosen product."""
    return page.locator('mat-select[formcontrolname="subTemplate"]').count() == 0


def build_active_project_with_timesheet(page, step, project_prefix="Test_Prep", work_hours=None,
                                        application="Warm Air", assign_device=True,
                                        device_name="S 150", tenant=None, start_date=None,
                                        stop_after=None, customer=None, on_step_two=None,
                                        return_ids=False):
    """Create + drive a project to Active with a signed, confirmed billable timesheet.

    ``work_hours`` (optional): a ``(from, till)`` tuple like ``("08:00", "12:00")``. When set,
    the timesheet entry logs real working hours (fromTime/toTime) so the entry carries a non-zero
    Work time — used by the Services-invoicing "working hours" test. Default None keeps the
    original price-only entry (existing callers unaffected).

    ``application``: the create-form Application (costUnitAbacus) — "Warm Air" (WL), "Dehumidification"
    (EN), "Hot Water" (HW), "Cooling", etc. Default "Warm Air".
    ``assign_device``: when True (default, Warm-Air S 150 flow) assign a physical device at create +
    via drag-drop on the Devices tab. Set False for products whose create form has no S 150
    sub-template (e.g. Dehumidification) — the device steps are skipped and billing comes from the
    timesheet. NOTE: whether a given product reaches Active without a device is product-specific and
    must be validated on a live daytime run (the nightly Offered->Ordered cron blocks it otherwise).

    ``device_name``: the equipment sub-template to assign, e.g. "S 150" (default) or "S 50". Only
    used when ``assign_device`` is True; it drives the create-form name/sub-template, the Devices-tab
    filter and the gantt row the physical device is dropped onto.

    ``start_date``: project start (the create form's startMomentDate) as a date/datetime or a
    "DD.MM.YYYY" string; default today. Deliveries cannot be dated before it.
    ``stop_after``: "offered", "ordered" (after the device is assigned) or "active" to stop there
    instead of adding and signing a time sheet. Default None = the full flow.
    ``customer``: exact customer name to pick (an option "<name>, <zip> <town>"); default the first
    customer that is not credit-check RED.
    ``on_step_two``: callback(page) run on wizard step 2 before its Next (payment term, extra lines).
    ``return_ids``: return {"name": ..., "id": ...} instead of the name.

    Returns the generated project name. Raises on hard failure (the caller records it).
    """
    def _done():
        return {"name": project_name["v"], "id": project_id["v"]} if return_ids else project_name["v"]

    if start_date is None:
        start_text = datetime.now().strftime("%d.%m.%Y")
    elif isinstance(start_date, str):
        start_text = start_date
    else:
        start_text = start_date.strftime("%d.%m.%Y")
    project_id = {"v": None}

    # ── Navigate to Projects > Proposal ────────────────────────────
    def click_projects_menu():
        page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
        page.wait_for_timeout(1000)
    retry_step(click_projects_menu)

    def click_proposal_tab():
        page.locator('ul.nav.navbar-nav li a:has-text("Proposal")').first.click()
        page.wait_for_timeout(2000)
    retry_step(click_proposal_tab)

    # ── Dismiss the "resume saved draft?" dialog ───────────────────
    # When a proposal draft is already pending (e.g. this helper is called a
    # SECOND time in one test), the app asks "An unfinished proposal version was
    # found. Would you like to continue working on the saved version?". Its
    # *dark* CDK backdrop swallows every later click, so the next step fails with
    # a bare `Locator.click: Timeout` on costUnitAbacus that says nothing about
    # the real cause. This helper always wants a FRESH project, so answer "No".
    # (Deliberately not neutralised via CSS like the transparent backdrop — a
    # dark backdrop marks a genuine modal, and clicking through one would let
    # tests interact with a form that is not actually reachable.)
    def dismiss_unfinished_proposal_dialog():
        dlg = page.locator(
            'h2.mat-dialog-title:has-text("An unfinished proposal version was found.")'
        )
        for _ in range(6):
            if dlg.count() > 0:
                break
            page.wait_for_timeout(250)
        if dlg.count() == 0:
            return  # no pending draft — the normal case
        no_btn = page.locator(
            'mat-dialog-container button:has-text("No"), '
            'mat-dialog-container button:has-text("Nein")'
        ).first
        no_btn.click()
        page.wait_for_timeout(1200)
    dismiss_unfinished_proposal_dialog()

    # ── Create project with S 150 ─────────────────────────────────
    def select_application():
        page.locator('mat-select[formcontrolname="costUnitAbacus"]').first.click()
        page.wait_for_timeout(1500)
        opt = page.locator(f'mat-option:has-text("{application}")').first
        opt.wait_for(state="visible", timeout=5000)
        opt.click()
        page.wait_for_timeout(1000)
    retry_step(select_application)

    def select_lead_source():
        # Dismiss a lingering CDK overlay / expand the collapsed proposal sidenav
        # (heating products collapse it) before interacting with leadSource.
        try:
            if page.locator('.cdk-overlay-backdrop').count() > 0:
                page.keyboard.press("Escape"); page.wait_for_timeout(600)
        except Exception:
            pass
        try:
            toggle = page.locator('button:has(mat-icon:text-is("keyboard_arrow_right"))').first
            if toggle.is_visible(timeout=1500):
                toggle.click(); page.wait_for_timeout(1000)
        except Exception:
            pass
        ls = page.locator('mat-select[formcontrolname="leadSource"]').first
        ls.wait_for(state="visible", timeout=10000)
        ls.click(); page.wait_for_timeout(1500)
        opt = page.locator('mat-option').first
        opt.wait_for(state="visible", timeout=5000)
        opt.click(); page.wait_for_timeout(1000)
    retry_step(select_lead_source)

    def assign_equipment_s150():
        page.evaluate("window.scrollTo(0, 0)"); page.wait_for_timeout(1000)
        name_input = page.locator('input[formcontrolname="name"][type="text"]').first
        name_input.wait_for(state="visible", timeout=5000)
        name_input.fill(device_name); page.wait_for_timeout(500)
        sub = page.locator('mat-select[formcontrolname="subTemplate"]').first
        try:
            sub.wait_for(state="visible", timeout=5000)
        except Exception:
            if no_equipment_templates(page):
                raise TenantDataGap(f"the {application} product of this tenant has no equipment "
                                    f"template to assign (no sub-template select on the proposal)")
            raise
        sub.click(); page.wait_for_timeout(1000)
        opt = page.locator(f'mat-option:has-text("{device_name}")').first
        try:
            opt.wait_for(state="visible", timeout=5000)
        except Exception:
            offered = [t.strip() for t in page.locator("mat-option").all_inner_texts()][:12]
            page.keyboard.press("Escape")
            raise RuntimeError(f"no '{device_name}' equipment template on this tenant's {application} "
                               f"product (offered: {offered}); this flow needs a tenant-specific device")
        opt.click(); page.wait_for_timeout(1000)
        today_formatted = start_text
        sd = page.locator('input[formcontrolname="startMomentDate"]').first
        sd.wait_for(state="visible", timeout=5000)
        sd.click(click_count=3); page.wait_for_timeout(300)
        sd.fill(today_formatted); page.wait_for_timeout(500)
    if assign_device:
        try:
            assign_equipment_s150()
        except TenantDataGap:
            raise
        except Exception:
            retry_step(assign_equipment_s150)

    project_name = {"v": None}

    def fill_project_form():
        page.locator('input[formcontrolname="postcode"]').first.fill("5242"); page.wait_for_timeout(500)
        page.locator('input[formcontrolname="town"]').first.fill("Lupfig"); page.wait_for_timeout(500)
        timestamp = datetime.now(UTC).strftime("%d_%m_%Y_%H_%M_%S")
        project_name["v"] = f"{project_prefix}_{timestamp}"
        if len(project_name["v"]) > 35:
            # The name field keeps max. 35 characters and silently cuts the rest, so a longer
            # name (e.g. "TenantInvoice_HAG_<timestamp>", 37) never matches a lookup by name.
            project_name["v"] = f"{project_prefix}_{datetime.now(UTC).strftime('%d%m%y_%H%M%S')}"
        assert len(project_name["v"]) <= 35, project_name["v"]
        page.locator('input[formcontrolname="subName"]').first.fill(project_name["v"]); page.wait_for_timeout(500)
        page.locator('input[formcontrolname="street"]').first.fill("Industriestrasse"); page.wait_for_timeout(500)
        page.locator('input[formcontrolname="nr"]').first.fill("33"); page.wait_for_timeout(1000)
        try:
            ok = page.locator('button:has-text("ok")').first
            if ok.is_visible(timeout=2000):
                ok.click(); page.wait_for_timeout(1000)
        except Exception:
            pass
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(1000)
    retry_step(fill_project_form)

    def click_next_button():
        nb = page.locator('button[mat-flat-button]:has-text("next")').first
        nb.wait_for(state="visible", timeout=10000)
        nb.click(); page.wait_for_timeout(2000)
        try:
            ok = page.locator('button:has-text("Ok")').first
            if ok.is_visible(timeout=3000):
                ok.click(); page.wait_for_timeout(1000)
        except Exception:
            pass
    retry_step(click_next_button)

    def scroll_and_click_next_step2():
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(1500)
        nb = page.locator('button[mat-flat-button][color="primary"]:has-text("next")').last
        nb.wait_for(state="visible", timeout=10000)
        nb.click(); page.wait_for_timeout(2000)
    if on_step_two is not None:
        on_step_two(page)  # not retried: it may add lines
    retry_step(scroll_and_click_next_step2)

    def select_customer():
        page.evaluate("window.scrollTo(0, 0)"); page.wait_for_timeout(1000)
        ci = page.locator('input[aria-label="Project customer"]:visible').first
        ci.scroll_into_view_if_needed(); page.wait_for_timeout(1000)
        ci.click(); page.wait_for_timeout(2000)
        if customer:
            ci.fill(customer); page.wait_for_timeout(1500)
            import re as _re
            opt = page.locator(".mat-autocomplete-panel mat-option").filter(
                has_text=_re.compile(rf"^\s*{_re.escape(customer)}\s*,")).first
            opt.wait_for(state="visible", timeout=10000)
            opt.click()
        else:
            pick_first_non_red_customer_option(page)  # RED credit check -> prepayment project
        page.wait_for_timeout(1000)
    retry_step(select_customer)

    def click_create_button():
        cb = page.locator('button[mat-flat-button]:has-text("create")').first
        cb.wait_for(state="visible", timeout=10000)
        cb.click(); page.wait_for_timeout(2000)
    retry_step(click_create_button)

    def wait_for_offer_number():
        page.locator('h3:has-text("Offer Nr.:")').first.wait_for(state="visible", timeout=30000)
        page.wait_for_timeout(2000)
    retry_step(wait_for_offer_number)
    step(f"Created project {project_name['v']}", "pass", page)
    if stop_after == "offered":
        project_id["v"] = project_id_from_url(page.url) or project_id["v"]
        return _done()

    # ── Move to Ordered ────────────────────────────────────────────
    def click_overview_tab():
        ot = page.locator('a[mat-tab-link]:has-text("Overview")').first
        ot.wait_for(state="visible", timeout=10000)
        ot.click(); page.wait_for_timeout(2000)
    retry_step(click_overview_tab)
    project_id["v"] = project_id_from_url(page.url)

    # An invoice issuer is required before a new project can leave Offered.
    # Existing-project flows often hide this prerequisite because their setup
    # has already been completed; the self-contained invoice flow must supply it.
    def set_invoice_issuer():
        edit = page.locator('button:has(mat-icon:has-text("edit"))').first
        edit.wait_for(state="visible", timeout=10000)
        edit.click(); page.wait_for_timeout(2000)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        issuer = page.locator('input[aria-label="Project invoice issuer"]').first
        issuer.wait_for(state="visible", timeout=10000)
        issuer.click(); page.wait_for_timeout(1000)
        option = page.locator('mat-option').first
        option.wait_for(state="visible", timeout=5000)
        option.click(); page.wait_for_timeout(500)
        save = page.locator('button[mat-flat-button]:has-text("save")').first
        save.wait_for(state="visible", timeout=10000)
        save.click(); page.wait_for_timeout(2000)
    retry_step(set_invoice_issuer)

    def click_ordered_button():
        ob = page.locator('button[mat-raised-button]:has-text("Ordered")').first
        ob.wait_for(state="visible", timeout=10000)
        ob.click(); page.wait_for_timeout(2000)
    retry_step(click_ordered_button)

    def confirm_ordered():
        page.wait_for_timeout(1000)
        cbs = page.locator('mat-pseudo-checkbox')
        for i in range(cbs.count()):
            try:
                cb = cbs.nth(i)
                if cb.is_visible() and 'mat-pseudo-checkbox-checked' not in (cb.get_attribute('class') or ''):
                    cb.click(); page.wait_for_timeout(300)
            except Exception:
                pass
        page.wait_for_timeout(1000)
        btn = page.locator('button[mat-flat-button]:has-text("Ordered")').first
        btn.wait_for(state="visible", timeout=5000)
        btn.click(); page.wait_for_timeout(3000)
        from utils.overlay_helper import confirm_abacus_prompt
        confirm_abacus_prompt(page)
    retry_step(confirm_ordered)
    if tenant:
        raise_if_abacus_order_gap(page, tenant)

    # ── Find Ordered project + assign device ───────────────────────
    def find_and_click_ordered_project():
        if project_id["v"]:
            # Open the project page by id: the board is paginated and filtered, and on HAG
            # the searched card was never rendered (2026-10-26).
            open_project_in_state(page, project_id["v"], "Ordered")
            return
        page.wait_for_timeout(1500)
        # confirm_ordered can leave us on the project detail (not the board), so
        # explicitly open the Projects board before looking for the card — matches
        # the Ready/Active steps and fixes an intermittent "card not found" timeout.
        page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
        # The SET/E4R/HAG boards carry hundreds of accumulated test projects, so the
        # first card can take well over 20s to paint.
        page.locator('div.kanbanBoard-block-wrap-content').first.wait_for(state="visible", timeout=45000)
        page.wait_for_timeout(1200)
        # Reveal every column's cards ("All" filter) — the project just moved to Ordered.
        for ab in page.locator('button:has-text("All"), button:has-text("all")').all():
            try:
                ab.click(); page.wait_for_timeout(150)
            except Exception:
                pass
        page.wait_for_timeout(800)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(1000)
        # Prefer the kanban card title element; fall back to any link with the name.
        link = page.locator(f'b.titleTextFont:has-text("{project_name["v"]}"), a:has-text("{project_name["v"]}")').first
        if link.count() == 0:
            # Each kanban column is paginated (limit=10), so once a tenant has more than
            # ten Ordered projects a freshly created card is simply not on the visible
            # page — the board search box is the only reliable way to reach it.
            try:
                box = page.locator('mat-form-field input[type="text"]').first
                if box.count():
                    box.click(); box.fill(project_name["v"]); page.wait_for_timeout(600)
                    box.press("Enter"); page.wait_for_timeout(4000)
                    link = page.locator(
                        f'b.titleTextFont:has-text("{project_name["v"]}"), '
                        f'a:has-text("{project_name["v"]}")').first
            except Exception:
                pass
        link.wait_for(state="visible", timeout=15000)
        link.scroll_into_view_if_needed(); page.wait_for_timeout(300)
        link.click(); page.wait_for_timeout(3000)
        if "(Ordered)" not in page.locator("body").inner_text():
            raise RuntimeError(
                f"Project {project_name['v']} did not move to Ordered after its Ordered checklist was completed."
            )
    retry_step(find_and_click_ordered_project)

    def click_edit_button():
        eb = page.locator('button:has(mat-icon:has-text("edit"))').first
        eb.wait_for(state="visible", timeout=10000)
        eb.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        eb.click(); page.wait_for_timeout(3000)
        page.locator('a[mat-tab-link]:has-text("Devices")').first.wait_for(state="visible", timeout=10000)
    if assign_device:
        retry_step(click_edit_button)

    def click_devices_tab():
        dt = page.locator('a[mat-tab-link]:has-text("Devices")').first
        dt.wait_for(state="visible", timeout=5000)
        dt.click(); page.wait_for_timeout(2000)
    if assign_device:
        retry_step(click_devices_tab)

    def drag_device_to_project():
        page.wait_for_timeout(2000)
        first_device = page.locator('ul.devices-list li.device_drag').first
        first_device.wait_for(state="visible", timeout=10000)
        target = page.locator(f'span.event-name:has-text("{project_name["v"]}")').first
        target.wait_for(state="visible", timeout=10000)
        first_device.drag_to(target); page.wait_for_timeout(2000)
    if assign_device:
        retry_step(drag_device_to_project)

    def select_s150_and_drag():
        dd = product_group_select(page)
        dd.wait_for(state="visible", timeout=5000)
        dd.click(); page.wait_for_timeout(1000)
        opt = page.locator(f'mat-option span.mat-option-text:has-text("{device_name}")').first
        opt.wait_for(state="visible", timeout=5000)
        opt.click(); page.wait_for_timeout(1500)
        first_device = page.locator('ul.devices-list li.device_drag').first
        first_device.wait_for(state="visible", timeout=10000)
        nodes = page.locator('mat-tree.gantt-chart-row mat-tree-node')
        count = nodes.count(); slot = None
        for i in range(count):
            node = nodes.nth(i)
            if node.get_attribute('aria-level') == '2':
                name_span = node.locator('span.event-name')
                if name_span.is_visible() and device_name in name_span.inner_text():
                    if i + 1 < count and nodes.nth(i + 1).get_attribute('aria-level') == '3':
                        slot = nodes.nth(i + 1).locator('.event-period').first
                        break
        if slot:
            first_device.drag_to(slot)
        page.wait_for_timeout(2000)
        try:
            ok = page.locator('button:has-text("Ok")').first
            if ok.is_visible(timeout=3000):
                ok.click(); page.wait_for_timeout(1500)
        except Exception:
            pass
    if assign_device:
        retry_step(select_s150_and_drag)

    def click_save_after_devices():
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(1000)
        sb = page.locator('button[mat-flat-button]:has-text("save")').first
        sb.wait_for(state="visible", timeout=10000)
        sb.click(); page.wait_for_timeout(2000)
        try:
            ok = page.locator('button[mat-flat-button]:has-text("ok")').first
            if ok.is_visible(timeout=3000):
                ok.click(); page.wait_for_timeout(1500)
        except Exception:
            pass
    if assign_device:
        retry_step(click_save_after_devices)
        step(f"Assigned physical {device_name} device (Ordered)", "pass", page)
    else:
        step("Skipped device assignment (product without an equipment sub-template)", "pass", page)

    if stop_after == "ordered":
        return _done()

    # ── Move to Ready ──────────────────────────────────────────────
    def click_ready_button():
        rb = page.locator('button[mat-raised-button]:has-text("Ready")').first
        rb.wait_for(state="visible", timeout=10000)
        rb.click(); page.wait_for_timeout(2000)
    retry_step(click_ready_button)

    def complete_ready_checklist():
        cbs = page.locator('mat-list-option:not(.mat-list-item-disabled)')
        for i in range(cbs.count()):
            cb = cbs.nth(i)
            if cb.get_attribute("aria-selected") == "false":
                cb.click(); page.wait_for_timeout(300)
        page.wait_for_timeout(1000)
        btn = page.locator('button[mat-flat-button][color="primary"]:has-text("Ready")').first
        btn.wait_for(state="visible", timeout=5000)
        btn.click(); page.wait_for_timeout(2000)
        # Ordered -> Ready pops "…do not want to create a project in Abacus?" when
        # the checklist leaves Abacus unticked; unanswered it blocks every later
        # click. No-op when the prompt does not appear.
        from utils.overlay_helper import confirm_abacus_prompt
        confirm_abacus_prompt(page)
    retry_step(complete_ready_checklist)

    def click_ready_project():
        if project_id["v"]:
            open_project_in_state(page, project_id["v"], "Ready")
            return
        page.wait_for_timeout(3000); page.reload(); page.wait_for_timeout(3000)
        col = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Ready"))')
        col.wait_for(state="visible", timeout=15000)
        ab = col.locator('button:has-text("All")')
        if ab.count() > 0:
            ab.first.click(); page.wait_for_timeout(3000)
        # Select OUR project by name (columns are not ordered newest-last).
        link = col.locator(f'b.titleTextFont:has-text("{project_name["v"]}")').first
        link.wait_for(state="visible", timeout=15000)
        link.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        link.click(); page.wait_for_timeout(2000)
    retry_step(click_ready_project)
    step("Project moved to Ready", "pass", page)

    # ── Move to Active ─────────────────────────────────────────────
    def click_active_button():
        ab = page.locator('button[mat-raised-button][color="primary"]:has-text("Active")').first
        ab.wait_for(state="visible", timeout=5000)
        ab.click(); page.wait_for_timeout(2000)
    retry_step(click_active_button)

    def complete_active_checklist():
        cbs = page.locator('mat-list-option:not(.mat-list-item-disabled)')
        if cbs.count() > 0:
            for i in range(cbs.count()):
                cb = cbs.nth(i)
                if cb.get_attribute("aria-selected") == "false":
                    cb.click(); page.wait_for_timeout(300)
            page.wait_for_timeout(1000)
        btn = page.locator('button[mat-flat-button][color="primary"]:has-text("Active")').first
        btn.wait_for(state="visible", timeout=5000)
        btn.click(); page.wait_for_timeout(2000)
        from utils.overlay_helper import confirm_abacus_prompt
        confirm_abacus_prompt(page)
    retry_step(complete_active_checklist)

    def verify_active_state():
        if project_id["v"]:
            open_project_in_state(page, project_id["v"], "Active")
            return
        page.wait_for_timeout(3000); page.reload(); page.wait_for_timeout(3000)
        col = page.locator('div.kanbanBoard-block-wrap:has(span.md-title:has-text("Active"))')
        col.wait_for(state="visible", timeout=15000)
        ab = col.locator('button:has-text("All")')
        if ab.count() > 0:
            ab.first.click(); page.wait_for_timeout(3000)
        # Select OUR project by name (columns are not ordered newest-last).
        link = col.locator(f'b.titleTextFont:has-text("{project_name["v"]}")').first
        link.wait_for(state="visible", timeout=15000)
        link.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        link.click(); page.wait_for_timeout(2000)
    retry_step(verify_active_state)
    step("Project reached Active", "pass", page)
    if stop_after == "active":
        return _done()

    # ── Time Sheet: add billable entry ─────────────────────────────
    def click_time_sheet_tab():
        open_time_sheet_tab(page)  # waits for the records (and "Km from location") to load
    retry_step(click_time_sheet_tab)

    def click_add_timesheet_entry():
        a = page.locator('mat-icon:has-text("add")').first
        a.wait_for(state="visible", timeout=5000)
        a.click(); page.wait_for_timeout(2000)
    retry_step(click_add_timesheet_entry)

    def select_project_manager():
        # Staging Abacus rejects booking lines for employees it has as "not employed": the
        # super_user's own person and4working@gmail.com (15172) and Roman Klym (8879). Reto Kaeser
        # (Abacus 1000) is accepted (Largo, 2026-10-25). Book the hours on him when he is offered.
        d = page.locator('mat-select[formcontrolname="employees"]').first
        d.wait_for(state="visible", timeout=5000)
        d.click(); page.wait_for_timeout(1000)
        opts = page.locator('.mat-select-panel mat-option')
        texts = [t.strip() for t in opts.all_inner_texts()]
        reto = next((i for i, t in enumerate(texts) if t.startswith(EMPLOYED_TIMESHEET_EMPLOYEE)), None)
        if reto is None:
            opts.first.click(); page.wait_for_timeout(500)
        else:
            for i in range(len(texts)):
                selected = opts.nth(i).get_attribute("aria-selected") == "true"
                if (i == reto) != selected:
                    opts.nth(i).click(); page.wait_for_timeout(300)
        page.keyboard.press("Escape"); page.wait_for_timeout(500)
    retry_step(select_project_manager)

    def select_billable():
        # Some projects default the "Billable Actions" dropdown to "Billable" already;
        # only switch it when it currently shows "Not Billable".
        d = page.locator('mat-select:has(span:has-text("Not Billable"))')
        if d.count() == 0:
            return
        d.first.click(); page.wait_for_timeout(1000)
        page.locator('mat-option:has-text("Billable")').first.click(); page.wait_for_timeout(1000)
    retry_step(select_billable)

    def set_work_hours():
        # Log real working hours so the entry carries a non-zero Work time (fromTime/toTime
        # auto-computes workTime). Only when a caller asked for it.
        if not work_hours:
            return
        frm, till = work_hours
        for fc, val in (("fromTime", frm), ("toTime", till)):
            inp = page.locator(f'input[formcontrolname="{fc}"]:visible').first
            if inp.count():
                inp.click(click_count=3); page.wait_for_timeout(200)
                inp.fill(val); page.wait_for_timeout(300)
                page.keyboard.press("Tab"); page.wait_for_timeout(400)
    retry_step(set_work_hours)

    def select_reason():
        # SILO-2039: the mandatory "Reason" (Grund) select was REMOVED from the working-hours
        # dialog on 23.07.2026 — its job (the Abacus title / services-invoicing description) now
        # falls to the price list's invoice text. Skip it when it is not there instead of failing;
        # a hard wait here took down the whole invoicing suite after that deploy.
        d = page.locator('mat-select[formcontrolname="reason"]').first
        if d.count() == 0:
            return
        d.wait_for(state="visible", timeout=5000)
        d.click(); page.wait_for_timeout(1000)
        page.locator('mat-option').first.click(); page.wait_for_timeout(1000)
    retry_step(select_reason)

    def select_price_list():
        # First still-empty select in the dialog. With Reason gone this is the Price List, which is
        # what the entry needs to be invoiceable at all. Assert it rather than trusting position.
        # Scope it to the dialog: after opening the project by URL the page behind it shows an
        # empty "Km from location" select, which the old page-wide selector clicked (2026-10-26).
        es = page.locator('mat-dialog-container mat-select[formcontrolname="priceList"]')
        es.first.wait_for(state="visible", timeout=5000)
        es.first.click(); page.wait_for_timeout(1000)
        page.locator('.mat-select-panel mat-option').first.click(); page.wait_for_timeout(1000)
    retry_step(select_price_list)

    def enter_price():
        p = page.locator('input[formcontrolname="price"]').first
        p.wait_for(state="visible", timeout=5000)
        p.click(click_count=3); page.wait_for_timeout(300)
        p.fill("999.99"); page.wait_for_timeout(500)
    retry_step(enter_price)

    def click_save_timesheet():
        sb = page.locator('button[mat-flat-button][color="primary"]:has-text("save")').first
        sb.wait_for(state="visible", timeout=5000)
        sb.click(); page.wait_for_timeout(2000)
    retry_step(click_save_timesheet)
    step("Added billable Time Sheet entry (999.99)", "pass", page)

    # ── Sign the timesheet ─────────────────────────────────────────
    def click_edit_for_signature():
        e = page.locator('mat-icon:has-text("edit")').first
        e.wait_for(state="visible", timeout=5000)
        e.click(); page.wait_for_timeout(2000)
    retry_step(click_edit_for_signature)

    def click_next_signature():
        n = page.locator('button:has-text("next")').first
        n.wait_for(state="visible", timeout=5000)
        n.click(); page.wait_for_timeout(2000)
    retry_step(click_next_signature)

    def click_ok_after_signatures():
        ok = page.locator('button[mat-flat-button][color="primary"]:has-text("ok")').first
        ok.wait_for(state="visible", timeout=5000)
        ok.click(); page.wait_for_timeout(3000)
    retry_step(click_ok_after_signatures)

    # OwnCloud on: the Documents dialog must open, show the stored signed PDF, and is closed
    # without sending. OwnCloud off: no dialog is the old KNOWN DEFECT (Largo, Q-20261026-2).
    signed = handle_signed_documents_dialog(page, project_id=project_id["v"])
    step(describe_signed(signed), "fail" if (not signed["owncloud"] and signed["opened"]) else "pass", page)

    # ── Confirm the timesheet (approve) ────────────────────────────
    def navigate_to_timesheet_page():
        t = page.locator('a:has-text("Time Sheet")').first
        t.wait_for(state="visible", timeout=5000)
        t.click(); page.wait_for_timeout(3000)
    retry_step(navigate_to_timesheet_page)

    def click_confirm_timesheet():
        # The Time Sheet page lists EVERY unapproved entry of the tenant, newest first, so the
        # first "confirm" can belong to another project. Search for ours, confirm its row and
        # read the approval back from the API.
        box = page.locator('div.filter-block input[matinput]').first
        box.wait_for(state="visible", timeout=10000)
        box.fill(project_name["v"])
        box.press("End")  # the search is wired to (keyup)
        row = page.locator("tr.mat-row").filter(has_text=project_name["v"]).first
        row.wait_for(state="visible", timeout=20000)
        c = row.locator('button[mat-flat-button][color="primary"]:has-text("confirm")').first
        c.wait_for(state="visible", timeout=5000)
        c.click(); page.wait_for_timeout(3000)
        if project_id["v"]:
            recs, pending = [], ["?"]
            for _ in range(10):  # the confirm request is async; poll the stored approval
                body = api(page, f"/api/timeSheetsForProject/{project_id['v']}").get("json") or []
                recs = body if isinstance(body, list) else (body.get("timeSheets") or body.get("records") or [])
                pending = [r.get("_id") for r in recs if isinstance(r, dict) and r.get("approval") != "done"]
                if recs and not pending:
                    break
                page.wait_for_timeout(1000)
            if not recs or pending:
                raise RuntimeError(f"time sheet of {project_name['v']} not approved after confirm "
                                   f"({len(recs)} record(s), pending {pending})")
    retry_step(click_confirm_timesheet)

    def navigate_back_to_project():
        page.go_back(); page.wait_for_timeout(3000)
    retry_step(navigate_back_to_project)
    step("Signed + confirmed (approved) the timesheet", "pass", page)

    return _done()
