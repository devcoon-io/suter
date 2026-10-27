"""Shared helpers for the SILO-2179 Profit Center transition tests.

SILO-2179 / SUP-449: the Profit Center must be changeable **until phase READY**. Simon confirmed the
scope in SUP-449 — that means it has to be offered in EVERY forward transition up to Active:

    Offered -> Ordered   (Angebote -> AVOR)
    Ordered -> Ready     (AVOR -> Bereit)
    Ready   -> Active

The control lives inside the phase-transition **Checklist** dialog (not the project edit form and not
the Proposal tab), next to `Proposal version` / `Proposal Unit`. These helpers create a project from
scratch and then, for each transition, open the checklist, assert the Profit Center is offered, and
complete the transition.

Selectors are taken from the proven flow in tests/invoicing/_prep_flow_helpers.py.
"""
import re
import time
from datetime import datetime, UTC

from utils.customer_helper import pick_first_non_red_customer_option
from utils.data_gaps import (ABACUS_ORDER_GAP_TENANTS, TenantDataGap, abacus_error_shown,
                              abacus_order_gap_reason, all_customers_red, no_equipment_warning)
from utils.offer_equipment_helper import ensure_step_two_equipment
from utils.project_devices_helper import product_group_select

BASE = "https://st.sutertechnologies.com"


def retry_step(func, max_attempts=3, wait_seconds=6):
    last = None
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < max_attempts:
                time.sleep(wait_seconds)
    raise last


def _pick(page, fc, prefer=None):
    """Open a mat-select by formcontrolname and choose an option (first, or one matching `prefer`)."""
    sel = page.locator(f'mat-select[formcontrolname="{fc}"]').first
    if not sel.count():
        return None
    try:
        sel.scroll_into_view_if_needed()
        sel.click(force=True)
        page.wait_for_timeout(1300)
    except Exception:  # noqa: BLE001
        return None
    opts = page.locator("mat-option")
    texts = []
    for i in range(opts.count()):
        try:
            if opts.nth(i).is_visible():
                texts.append((i, (opts.nth(i).inner_text() or "").strip()))
        except Exception:  # noqa: BLE001
            pass
    if not texts:
        return None
    idx, label = texts[0]
    if prefer:
        for i, t in texts:
            if prefer.lower() in t.lower():
                idx, label = i, t
                break
    opts.nth(idx).click()
    page.wait_for_timeout(900)
    return label


def create_offer_project(page, prefix="Test_PC", application="Warm Air", device_name="S 150"):
    """Create a project through the 3-step proposal wizard. Returns the generated project name.

    Mirrors tests/invoicing/_prep_flow_helpers.build_active_project_with_timesheet's create phase.
    """
    def open_proposal():
        page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first.click()
        page.wait_for_timeout(1200)
        page.locator('ul.nav.navbar-nav li a:has-text("Proposal")').first.click()
        page.wait_for_timeout(3500)
    retry_step(open_proposal)

    _pick(page, "costUnitAbacus", prefer=application)
    page.wait_for_timeout(900)
    # a lingering CDK backdrop blocks the next control on heating products
    try:
        if page.locator(".cdk-overlay-backdrop").count() > 0:
            page.keyboard.press("Escape")
            page.wait_for_timeout(600)
        toggle = page.locator('button:has(mat-icon:text-is("keyboard_arrow_right"))').first
        if toggle.count() and toggle.is_visible():
            toggle.click()
            page.wait_for_timeout(900)
    except Exception:  # noqa: BLE001
        pass
    _pick(page, "leadSource")
    _pick(page, "officeAbacus")          # Profit Center at creation
    _pick(page, "offerLanguage", prefer="German")

    # equipment — required, the wizard refuses to create without it ("The project doesn't contain
    # any equipment"). Skipped silently for products that have no sub-template.
    def assign_equipment():
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(900)
        name_input = page.locator('input[formcontrolname="name"][type="text"]').first
        if not name_input.count():
            return
        name_input.wait_for(state="visible", timeout=5000)
        name_input.fill(device_name)
        page.wait_for_timeout(500)
        sub = page.locator('mat-select[formcontrolname="subTemplate"]').first
        if sub.count():
            sub.wait_for(state="visible", timeout=5000)
            sub.click()
            page.wait_for_timeout(1000)
            opt = page.locator(f'mat-option:has-text("{device_name}")').first
            if opt.count():
                opt.click()
                page.wait_for_timeout(1000)
        sd = page.locator('input[formcontrolname="startMomentDate"]').first
        if sd.count():
            sd.click(click_count=3)
            page.wait_for_timeout(300)
            sd.fill(datetime.now().strftime("%d.%m.%Y"))
            page.wait_for_timeout(500)
    try:
        retry_step(assign_equipment)
    except Exception:  # noqa: BLE001
        pass

    project_name = f"{prefix}_{datetime.now(UTC).strftime('%d_%m_%Y_%H_%M_%S')}"

    def fill_form():
        for fc, val in (("postcode", "5242"), ("town", "Lupfig"), ("subName", project_name),
                        ("street", "Industriestrasse"), ("nr", "33")):
            i = page.locator(f'input[formcontrolname="{fc}"]').first
            if i.count():
                i.fill(val)
                page.wait_for_timeout(400)
        try:
            ok = page.locator('button:has-text("ok")').first
            if ok.is_visible(timeout=2000):
                ok.click()
                page.wait_for_timeout(1000)
        except Exception:  # noqa: BLE001
            pass
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1000)
    retry_step(fill_form)

    # step 1 -> 2
    def next_1():
        nb = page.locator('button[mat-flat-button]:has-text("next")').first
        nb.wait_for(state="visible", timeout=10000)
        nb.click()
        page.wait_for_timeout(2500)
        try:
            ok = page.locator('button:has-text("Ok")').first
            if ok.is_visible(timeout=3000):
                ok.click()
                page.wait_for_timeout(1000)
        except Exception:  # noqa: BLE001
            pass
    retry_step(next_1)

    # step 2: keep the template's equipment; when it brought none (E4R, HKU, EBR on staging) add
    # one line by hand. Not retried: a retry would add a second line. Raises TenantDataGap when
    # the add-item dialog offers nothing.
    ensure_step_two_equipment(page)

    # step 2 -> 3
    def next_2():
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1500)
        nb = page.locator('button[mat-flat-button][color="primary"]:has-text("next")').last
        nb.wait_for(state="visible", timeout=10000)
        nb.click()
        page.wait_for_timeout(2500)
    retry_step(next_2)

    # the customer lives on the LAST step, not step 1
    def select_customer():
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(1000)
        ci = page.locator('input[aria-label="Project customer"]:visible').first
        ci.scroll_into_view_if_needed()
        page.wait_for_timeout(800)
        ci.click()
        page.wait_for_timeout(2000)
        try:
            pick_first_non_red_customer_option(page)  # RED credit check -> prepayment project
        except AssertionError:
            if all_customers_red(page):
                raise TenantDataGap("every customer of this tenant is credit-check RED, so any new "
                                    "project is a prepayment project and cannot go Ordered -> Ready")
            raise
        page.wait_for_timeout(1000)
    retry_step(select_customer)

    def create():
        cb = page.locator('button[mat-flat-button]:has-text("create")').first
        cb.wait_for(state="visible", timeout=10000)
        cb.click()
        page.wait_for_timeout(3000)
    retry_step(create)

    offer_nr = page.locator('h3:has-text("Offer Nr.:")').first
    try:
        offer_nr.wait_for(state="visible", timeout=30000)
    except Exception:
        if no_equipment_warning(page):
            raise TenantDataGap(f"the {application} product of this tenant has no equipment, so the "
                                f"proposal cannot be created ('The project doesn't contain any equipment')")
        raise
    page.wait_for_timeout(2000)
    return project_name


def set_invoice_issuer(page):
    """An invoice issuer is required before a project may leave Offered."""
    def _do():
        page.locator('a[mat-tab-link]:has-text("Overview")').first.click()
        page.wait_for_timeout(1800)
        edit = page.locator('button:has(mat-icon:has-text("edit"))').first
        edit.wait_for(state="visible", timeout=10000)
        edit.click()
        page.wait_for_timeout(2000)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        issuer = page.locator('input[aria-label="Project invoice issuer"]').first
        issuer.wait_for(state="visible", timeout=10000)
        issuer.click()
        page.wait_for_timeout(1000)
        opt = page.locator("mat-option").first
        opt.wait_for(state="visible", timeout=5000)
        opt.click()
        page.wait_for_timeout(500)
        save = page.locator('button[mat-flat-button]:has-text("save")').first
        save.click()
        page.wait_for_timeout(2500)
    try:
        retry_step(_do)
    except Exception:  # noqa: BLE001
        pass


def read_checklist(page):
    """Fields of the open transition Checklist dialog, or None when no dialog is open."""
    return page.evaluate(r"""()=>{
      const d=document.querySelector('mat-dialog-container'); if(!d) return null;
      return {
        selects:[...d.querySelectorAll('mat-select')].map(s=>{
          const ff=s.closest('mat-form-field'); const l=ff&&ff.querySelector('mat-label');
          return {label:(l?l.innerText:'').replace(/\s+/g,' ').trim(),
                  value:(s.innerText||'').replace(/\s+/g,' ').trim(),
                  disabled:s.getAttribute('aria-disabled')==='true'};}),
        text:(d.innerText||'').replace(/\s+/g,' ').slice(0,300)};}""")


def profit_center_in_checklist(checklist):
    """(present, value, options_label) for the Profit Center select inside a checklist payload."""
    if not checklist:
        return False, None
    for s in checklist["selects"]:
        if re.search(r"profit\s*center|profit.?zentrum", s["label"], re.I):
            return True, s["value"]
    return False, None


def profit_center_options(page):
    """Open the Profit Center select inside the dialog and return its options (closes it after)."""
    idx = page.evaluate(r"""()=>{
      const d=document.querySelector('mat-dialog-container'); if(!d) return -1;
      const sels=[...d.querySelectorAll('mat-select')];
      for(let i=0;i<sels.length;i++){
        const ff=sels[i].closest('mat-form-field'); const l=ff&&ff.querySelector('mat-label');
        if(l && /profit\s*center/i.test(l.innerText||'')) return i;}
      return -1;}""")
    if idx < 0:
        return []
    node = page.locator("mat-dialog-container mat-select").nth(idx)
    current = (node.inner_text() or "").strip()
    try:
        node.click(force=True)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for _ in range(6):                      # the overlay renders asynchronously
        page.wait_for_timeout(800)
        out = page.evaluate(r"""()=>[...document.querySelectorAll('.cdk-overlay-pane mat-option')]
            .filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0;})
            .map(e=>(e.innerText||'').trim()).filter(Boolean)""")
        if out:
            break
    # re-select the value it already had so nothing is changed; never press Escape (closes the dialog)
    if out:
        try:
            keep = page.locator(f'.cdk-overlay-pane mat-option:has-text("{current}")').first
            (keep if keep.count() else page.locator(".cdk-overlay-pane mat-option").first).click()
            page.wait_for_timeout(900)
        except Exception:  # noqa: BLE001
            pass
    return out


def reopen(page, url):
    """Re-open the project after a transition (the app drops back to the kanban board)."""
    page.goto(url, wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(7000)


def open_transition(page, to_phase):
    """Click the forward transition button (e.g. 'Ordered'/'Ready'/'Active'). True if a dialog opened."""
    for sel in (f'button[mat-raised-button][color="primary"]:has-text("{to_phase}")',
                f'button[mat-raised-button]:has-text("{to_phase}")',
                f'button:has-text("{to_phase}")'):
        b = page.locator(sel).first
        if b.count() and b.is_visible():
            try:
                b.scroll_into_view_if_needed()
                b.click(force=True)
                page.wait_for_timeout(4500)
                return read_checklist(page) is not None
            except Exception:  # noqa: BLE001
                continue
    return False


def complete_transition(page, to_phase, tenant=None):
    """Tick every checklist box and confirm the transition. Answers the Abacus prompt if it appears.

    With `tenant`: raises TenantDataGap when the move to Ordered shows "An Abacus error has
    occurred" on a tenant whose staging Abacus cannot order (data_gaps.ABACUS_ORDER_GAP_TENANTS:
    E4R, no mandant 99200). The error is watched for while the old fixed pauses ran, so the timing is unchanged."""
    abacus_error = False
    cbs = page.locator("mat-pseudo-checkbox")
    for i in range(cbs.count()):
        cb = cbs.nth(i)
        try:
            if cb.is_visible() and "mat-pseudo-checkbox-checked" not in (cb.get_attribute("class") or ""):
                cb.click()
                page.wait_for_timeout(200)
        except Exception:  # noqa: BLE001
            pass
    btn = page.locator(f'button[mat-flat-button]:has-text("{to_phase}")').first
    if btn.count() and not btn.is_disabled():
        btn.click()
        abacus_error = abacus_error_shown(page, timeout=3500) or abacus_error
    # "…do not want to create a project in Abacus?" and similar confirms
    for lbl in ("ok", "Ok", "OK", "yes", "Yes", "confirm", "Confirm"):
        c = page.locator(f'div.cdk-overlay-pane button:has-text("{lbl}"), '
                         f'mat-dialog-container button:has-text("{lbl}")').first
        try:
            if c.count() and c.is_visible() and not c.is_disabled():
                # force + short timeout: a lingering CDK backdrop otherwise intercepts the click
                # and Playwright blocks for the full 30s default
                c.click(force=True, timeout=8000)
                abacus_error = abacus_error_shown(page, timeout=3000) or abacus_error
                break
        except Exception:  # noqa: BLE001
            continue
    abacus_error = abacus_error_shown(page, timeout=3000) or abacus_error
    if tenant in ABACUS_ORDER_GAP_TENANTS and to_phase == "Ordered" and abacus_error:
        raise TenantDataGap(abacus_order_gap_reason(tenant))


def close_dialog(page):
    for sel in ('mat-dialog-container button:has(mat-icon:text-is("close"))',
                'mat-dialog-container mat-icon:text-is("close")'):
        b = page.locator(sel).first
        if b.count() and b.is_visible():
            try:
                b.click(force=True)
                page.wait_for_timeout(1200)
                return
            except Exception:  # noqa: BLE001
                pass


def current_phase(page):
    """Phase shown in the project header, e.g. '(Ordered)'."""
    try:
        txt = page.locator("body").inner_text()
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"\((Offered|Ordered|Ready|Active|Invoicing)\)", txt)
    return m.group(1) if m else None


def assign_physical_device(page, project_name, device_name="S 150"):
    """Assign a physical device to an Ordered project — the prerequisite for reaching Ready.

    Ported verbatim from tests/invoicing/_prep_flow_helpers.build_active_project_with_timesheet.
    """
    def find_and_open_ordered():
        page.wait_for_timeout(1500)
        page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
        page.locator('div.kanbanBoard-block-wrap-content').first.wait_for(state="visible", timeout=45000)
        page.wait_for_timeout(1200)
        for ab in page.locator('button:has-text("All"), button:has-text("all")').all():
            try:
                ab.click(); page.wait_for_timeout(150)
            except Exception:  # noqa: BLE001
                pass
        page.wait_for_timeout(800)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(1000)
        link = page.locator(f'b.titleTextFont:has-text("{project_name}"), a:has-text("{project_name}")').first
        if link.count() == 0:
            # each column is paginated at 10 — the board search box is the only reliable route
            box = page.locator('mat-form-field input[type="text"]').first
            if box.count():
                box.click(); box.fill(project_name); page.wait_for_timeout(600)
                box.press("Enter"); page.wait_for_timeout(4000)
                link = page.locator(f'b.titleTextFont:has-text("{project_name}"), '
                                    f'a:has-text("{project_name}")').first
        link.wait_for(state="visible", timeout=15000)
        link.scroll_into_view_if_needed(); page.wait_for_timeout(300)
        link.click(); page.wait_for_timeout(3000)
    retry_step(find_and_open_ordered)

    def open_devices():
        eb = page.locator('button:has(mat-icon:has-text("edit"))').first
        eb.wait_for(state="visible", timeout=10000)
        eb.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        eb.click(); page.wait_for_timeout(3000)
        dt = page.locator('a[mat-tab-link]:has-text("Devices")').first
        dt.wait_for(state="visible", timeout=10000)
        dt.click(); page.wait_for_timeout(2000)
    retry_step(open_devices)

    def drag_to_project():
        page.wait_for_timeout(2000)
        dev = page.locator('ul.devices-list li.device_drag').first
        dev.wait_for(state="visible", timeout=10000)
        target = page.locator(f'span.event-name:has-text("{project_name}")').first
        target.wait_for(state="visible", timeout=10000)
        dev.drag_to(target); page.wait_for_timeout(2000)
    retry_step(drag_to_project)

    def pick_and_drag_into_slot():
        dd = product_group_select(page)
        dd.wait_for(state="visible", timeout=5000)
        dd.click(); page.wait_for_timeout(1000)
        opt = page.locator(f'mat-option span.mat-option-text:has-text("{device_name}")').first
        opt.wait_for(state="visible", timeout=5000)
        opt.click(); page.wait_for_timeout(1500)
        dev = page.locator('ul.devices-list li.device_drag').first
        dev.wait_for(state="visible", timeout=10000)
        nodes = page.locator('mat-tree.gantt-chart-row mat-tree-node')
        slot = None
        for i in range(nodes.count()):
            node = nodes.nth(i)
            if node.get_attribute("aria-level") == "2":
                nm = node.locator("span.event-name")
                if nm.is_visible() and device_name in nm.inner_text():
                    if i + 1 < nodes.count() and nodes.nth(i + 1).get_attribute("aria-level") == "3":
                        slot = nodes.nth(i + 1).locator(".event-period").first
                        break
        if slot:
            dev.drag_to(slot)
        page.wait_for_timeout(2000)
        try:
            ok = page.locator('button:has-text("Ok")').first
            if ok.is_visible(timeout=3000):
                ok.click(); page.wait_for_timeout(1500)
        except Exception:  # noqa: BLE001
            pass
    retry_step(pick_and_drag_into_slot)

    def save():
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(1000)
        sb = page.locator('button[mat-flat-button]:has-text("save")').first
        sb.wait_for(state="visible", timeout=10000)
        sb.click(); page.wait_for_timeout(2000)
        try:
            ok = page.locator('button[mat-flat-button]:has-text("ok")').first
            if ok.is_visible(timeout=3000):
                ok.click(); page.wait_for_timeout(1500)
        except Exception:  # noqa: BLE001
            pass
    retry_step(save)
