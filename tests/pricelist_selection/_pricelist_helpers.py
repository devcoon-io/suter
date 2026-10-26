"""Shared helpers for the SILO-2039 / SUP-342 price-list selection suite.

Feature under test: each price-list position carries three flags —
    timeSheetWork (Time Sheet) · materialListWork (Material List) · additionalServiceWork
— that decide whether the position can be picked in the corresponding project screen. Positions
default to OFF. A position also carries a `graduation`; for `daytime` it holds FOUR price tiers:
    [0] Mo-Fr 08:00-18:00   [1] Mo-Fr 18:01-07:59   [2] Saturdays   [3] Su & Holidays

Hard-won gotchas baked in here — every one of these produced a false result during investigation:

1. NEVER replay /api/priceLists with a token captured before a tenant switch. Switching tenant
   mints a new JWT (reLogin), so a stale token silently returns the PREVIOUS tenant's list. Always
   read the response the app itself receives -> `capture_price_lists`.
2. Clicking a `mat-checkbox` host does nothing. Click the inner `input[type=checkbox]` and then
   ASSERT the class flipped -> `set_flags`.
3. The price-list API stores GERMAN descriptions (`Montage / Demontage WL`) while the UI renders
   English (`Assembly / disassembly WL`). Match on either -> `matches_label`.
4. The edit dialog can reopen with Price blank, which disables Save. Re-enter the tier prices
   before saving -> `set_flags`.
5. A lingering `.cdk-overlay-backdrop` swallows clicks on the tenant selector -> `clear_overlays`.
6. Project screens are `?navItem=<key>`; equipment uses lowercase `owncloud` while projects use
   `ownCloud`. Don't guess route keys — verify the dialog actually opened.
7. NEVER verify a deployed change against a project that existed before the deploy. Its timesheet
   rows were written by the old build, so an old Reason text or a price frozen at booking time
   reads as a live defect. Build the project in-test -> `build_fresh_project`.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

BASE = "https://st.sutertechnologies.com"
SAVE_BTN = ('button:has-text("Save"), button:has-text("Speichern"), '
            'button:has-text("Enregistrer"), button:has-text("Update")')
FLAGS = ("timeSheetWork", "materialListWork", "additionalServiceWork")


def txt(d):
    """Localised field -> string (API stores de/en/fr)."""
    return (d.get("de") or d.get("en") or d.get("fr") or "") if isinstance(d, dict) else str(d or "")


# Since commit 6a9900d8b ("added labels to pricelists") the Time Sheet price-list picker
# appends the position's application, e.g. "Assembly / disassembly WL (WA)", "Journey time (DH)"
# (getApplicationSuffix in project-time-sheet.component.ts). Compare positions without it.
APP_SUFFIX = re.compile(r"\s*\([A-Z\u00c4\u00d6\u00dc]{1,4}\)\s*$")


def strip_app_suffix(label):
    return APP_SUFFIX.sub("", label or "")


def matches_label(desc, label):
    """True if `desc` is the same position as `label`, allowing for DE/EN naming and the
    picker's application suffix."""
    norm = lambda s: re.sub(r"[^a-z0-9]+", " ", strip_app_suffix(s).lower()).strip()
    desc, label = strip_app_suffix(desc), strip_app_suffix(label)
    a, b = norm(desc), norm(label)
    if a == b:
        return True
    # Montage / Demontage WL  <->  Assembly / disassembly WL
    de2en = norm(desc.replace("Montage / Demontage", "Assembly / disassembly"))
    en2de = norm(desc.replace("Assembly / disassembly", "Montage / Demontage"))
    return b in (de2en, en2de)


def clear_overlays(page):
    for _ in range(4):
        try:
            if page.locator(".cdk-overlay-backdrop").count() == 0:
                return
            page.keyboard.press("Escape")
            page.wait_for_timeout(600)
        except Exception:
            return


def login(page, email, password, login_url):
    page.goto(login_url, wait_until="domcontentloaded", timeout=25000)
    page.locator('input[formcontrolname="username"]').first.wait_for(state="visible", timeout=30000)
    page.locator('input[formcontrolname="username"]').first.fill(email)
    page.locator('input[formcontrolname="password"]').first.fill(password)
    page.locator('button[type="submit"]:has-text("login")').first.click()
    page.wait_for_url(lambda u: "login" not in u.lower(), timeout=25000)
    page.wait_for_timeout(2500)


def select_tenant(page, tenant):
    """Switch tenant via the shared sidebar switcher (SILO-2339). Returns True on success."""
    from utils.auth_helper import select_tenant as _select
    for _ in range(2):
        clear_overlays(page)
        try:
            return _select(page, tenant)
        except AssertionError:
            return False
        except Exception:
            try:
                page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=25000)
            except Exception:
                pass
    return False


def capture_price_lists(page, navs=("work", "silo", "dehumidification", "warmAir")):
    """Visit the admin price-list tabs and return the items the APP received.

    Never replays the API — see gotcha 1. Returns a de-duplicated list of position dicts.
    """
    bucket = []
    handler = (lambda r: bucket.append(r.json())
               if "/api/priceLists" in r.url and r.request.method == "GET" else None)
    page.on("response", handler)
    try:
        for nav in navs:
            page.goto(f"{BASE}/admin/priceList?navItem={nav}",
                      wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(5500)
    finally:
        page.remove_listener("response", handler)

    items, seen = [], set()

    def walk(o):
        if isinstance(o, dict):
            if o.get("unit") is not None and o.get("_id") and o["_id"] not in seen \
                    and (o.get("description") or o.get("invoiceText")):
                seen.add(o["_id"])
                items.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    for body in bucket:
        walk(body)
    return items


def tiers_of(item):
    """[(days, price), ...] for a position."""
    pt = item.get("pricePerTimes")
    return [(x.get("days"), x.get("price")) for x in pt if isinstance(x, dict)] \
        if isinstance(pt, list) else []


def find_position(items, label):
    """The position whose de, en or fr description is `label`. Matching every language matters:
    SET renamed some German descriptions to "(Löschen) ..." on staging (2026-09/10) while the
    English one stayed the same."""
    for i in items:
        d = i.get("description")
        names = [v for v in d.values() if v] if isinstance(d, dict) else [txt(d)]
        if any(matches_label(n, label) for n in names):
            return i
    return None


def open_position(page, label, nav="work"):
    """Open a price-list position's edit dialog. Returns True if it opened."""
    page.goto(f"{BASE}/admin/priceList?navItem={nav}", wait_until="domcontentloaded", timeout=25000)
    page.wait_for_timeout(6000)
    for candidate in (label, label.replace("Assembly / disassembly", "Montage / Demontage"),
                      label.replace("Montage / Demontage", "Assembly / disassembly")):
        row = page.locator(f"text={candidate}").first
        if row.count():
            row.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            row.click()
            page.wait_for_timeout(3500)
            return page.locator('mat-checkbox[formcontrolname="timeSheetWork"]').first.count() > 0
    return False


def read_flags(page):
    out = {}
    for fc in FLAGS:
        cb = page.locator(f'mat-checkbox[formcontrolname="{fc}"]').first
        out[fc] = ("mat-checkbox-checked" in (cb.get_attribute("class") or "")) if cb.count() else None
    return out


def set_flags(page, **wanted):
    """Tick/untick flags in an OPEN edit dialog and save. Asserts each toggle really flipped.

    Re-enters tier prices first when the dialog blanked them (gotcha 4), otherwise Save is
    disabled. Returns the flag state as it was before the change.
    """
    before = read_flags(page)
    prices = page.locator('mat-form-field:has(mat-label:text-is("Price")) input')
    existing = [(prices.nth(i).input_value() or "").strip() for i in range(prices.count())]

    changed = False
    for fc, want in wanted.items():
        cb = page.locator(f'mat-checkbox[formcontrolname="{fc}"]').first
        if not cb.count():
            continue
        cur = "mat-checkbox-checked" in (cb.get_attribute("class") or "")
        if cur == want:
            continue
        for sel in ('input[type="checkbox"]', ".mat-checkbox-inner-container", "label"):
            target = cb.locator(sel).first
            if not target.count():
                continue
            target.click(force=True)
            page.wait_for_timeout(700)
            now = "mat-checkbox-checked" in (page.locator(
                f'mat-checkbox[formcontrolname="{fc}"]').first.get_attribute("class") or "")
            if now == want:
                changed = True
                break
        else:
            raise RuntimeError(f"could not toggle {fc} — refusing to continue (gotcha 2)")
        now = "mat-checkbox-checked" in (page.locator(
            f'mat-checkbox[formcontrolname="{fc}"]').first.get_attribute("class") or "")
        if now != want:
            raise RuntimeError(f"{fc} did not flip to {want} — test would be void (gotcha 2)")

    if not changed:
        page.keyboard.press("Escape")
        page.wait_for_timeout(800)
        return before

    for i in range(prices.count()):
        if not (prices.nth(i).input_value() or "").strip() and i < len(existing) and existing[i]:
            prices.nth(i).fill(existing[i])
            page.wait_for_timeout(250)

    save = page.locator(SAVE_BTN).first
    if not (save.count() and save.is_enabled()):
        page.keyboard.press("Escape")
        raise RuntimeError("Save disabled — flags not persisted")
    save.click()
    page.wait_for_timeout(4500)
    return before


def watch_company(page):
    """Capture the current tenant's companyId from the /api/reLogin sent on tenant switch.

    Returns a dict that fills in as {'id': ...}. Attach BEFORE calling select_tenant.
    """
    holder = {"id": None}

    def on_request(r):
        if "/api/reLogin" in r.url and r.method == "POST":
            try:
                import json as _json
                body = _json.loads(r.post_data or "{}")
                if body.get("companyId"):
                    holder["id"] = body["companyId"]
            except Exception:
                pass

    page.on("request", on_request)
    return holder


def open_timesheet_and_capture(page, project_url):
    """Open the working-hours dialog and return (opened, option_items).

    The Price List dropdown is fed by **/api/priceListsTimeSheetWork**. Reading that payload gives
    each option's `_id` and `companyId`, which is the only reliable way to judge tenant scoping —
    labels cannot be trusted, because a tenant's own position and a foreign one can render under
    the same text (the API stores de/en/fr and falls back when a translation is missing).
    """
    captured = []
    handler = (lambda r: captured.append(r.json())
               if re.search(r"/api/priceLists\w*Work", r.url) else None)
    page.on("response", handler)
    try:
        opened = open_timesheet_dialog(page, project_url)
        page.wait_for_timeout(1500)
    finally:
        page.remove_listener("response", handler)

    items, seen = [], set()

    def walk(o):
        if isinstance(o, dict):
            if o.get("_id") and o.get("description") and o["_id"] not in seen:
                seen.add(o["_id"])
                items.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    for body in captured:
        walk(body)
    return opened, items


def describe(item):
    """Readable identity of a price-list option for failure messages."""
    d = item.get("description") or {}
    de = d.get("de") if isinstance(d, dict) else str(d)
    en = d.get("en") if isinstance(d, dict) else ""
    return (f"{de!r}" + (f" / {en!r}" if en and en != de else "")
            + f" [_id …{str(item.get('_id'))[-6:]}, companyId …{str(item.get('companyId'))[-6:]}]")


def open_board(page):
    page.locator('li:has(mat-icon[data-mat-icon-name="kanban"])').first.click()
    page.wait_for_timeout(4000)
    for btn in page.locator('button:has-text("All"), button:has-text("Alle")').all():
        try:
            btn.click()
            page.wait_for_timeout(150)
        except Exception:
            pass
    page.wait_for_timeout(2200)


def build_fresh_project(page, prefix="Test_PriceList", application="Warm Air",
                        device_name="S 150", work_hours=None):
    """Create a brand-new project and drive it to Active. Returns (project_url, name).

    Gotcha 7: **never verify a deployed change on a project that predates the deploy.** Existing
    board projects carry rows written by the OLD build — a stale Reason string or an old price
    frozen onto a booked position reads exactly like a live defect (or masks one). Every check in
    this suite therefore starts from a project created after the deploy.
    """
    from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet
    name = build_active_project_with_timesheet(
        page, lambda *a, **k: None, project_prefix=prefix, application=application,
        assign_device=bool(device_name), device_name=device_name, work_hours=work_hours)
    return page.url.split("?")[0], name


def find_project(page, prefer=r"active"):
    """Open a project (preferring a column matching `prefer`). Returns its base URL.

    Only for read-only surveys of pre-existing data. To verify a deployed change use
    `build_fresh_project` — see gotcha 7.
    """
    open_board(page)
    cards = page.evaluate(r"""()=>{
      const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
      const cs=[...document.querySelectorAll('b.titleTextFont')].filter(vis);
      return cs.map((c,i)=>{let col='?',n=c;
        for(let k=0;k<12&&n;k++){n=n.parentElement; if(!n)break;
          const h=n.querySelector('h1,h2,h3,h4,[class*=header],[class*=title]');
          if(h&&h!==c&&(h.innerText||'').trim()&&(h.innerText||'').trim().length<40){
            col=(h.innerText||'').trim().split('\n')[0]; break;}}
        return {i,col,name:(c.innerText||'').trim().slice(0,44)};});}""")
    if not cards:
        return None, None
    pick = next((c for c in cards if re.search(prefer, c["col"], re.I)), cards[0])
    page.locator("b.titleTextFont").nth(pick["i"]).click()
    page.wait_for_timeout(4500)
    return page.url.split("?")[0], pick


def open_project_tab(page, *labels):
    """Click a project tab by any of its localised labels. Returns the label clicked, or None.

    Do NOT reach these screens with a guessed `?navItem=` key (gotcha 6): `invoicing` and
    `materialList` both load the project with the Overview tab still selected, so the sub-navigation
    reads as empty and the screen looks broken when it is merely not open. The tab strip is also
    paginated — the trailing chevron has to be clicked until the wanted tab is rendered.
    """
    for _ in range(6):
        for lbl in labels:
            t = page.locator(f'a[mat-tab-link]:has-text("{lbl}")').first
            if t.count():
                t.click()
                page.wait_for_timeout(4500)
                return lbl
        nxt = page.locator('.mat-tab-header-pagination-after, '
                           'button.mat-tab-header-pagination-after').first
        if not nxt.count():
            return None
        try:
            nxt.click()
            page.wait_for_timeout(600)
        except Exception:
            return None
    return None


def open_timesheet_dialog(page, project_url):
    """Open the working-hours Create-record dialog. Returns True if it opened."""
    page.goto(f"{project_url}?navItem=timeSheet", wait_until="domcontentloaded", timeout=25000)
    page.wait_for_timeout(6000)
    add = page.locator('button:has(mat-icon:text-is("add")), mat-icon:text-is("add_circle")').first
    if not add.count():
        return False
    add.click()
    page.wait_for_timeout(4000)
    return page.locator('mat-select[formcontrolname="priceList"]').first.count() > 0


def condition_descriptions(page, project_url):
    """Descriptions of the positions agreed in the project's offer (Invoicing > Conditions).

    The Equipment list picker is scoped to these, not to the whole price list — SILO-2039 #47693
    asks for exactly that ("the transport from the offer gets used"). So a position offered there
    without its `materialListWork` flag is legitimate when it comes from the offer, and only a
    position that is in neither set is a real leak.

    Note these rows are rendered from each position's **invoiceText**, not its short description
    (`Montage / Demontage nach effektivem Aufwand`, not `Montage / Demontage WL`).
    """
    page.goto(project_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    if not open_project_tab(page, "Invoicing", "Fakturierung"):
        return []
    for lbl in ("Conditions", "Konditionen"):
        el = page.locator(f'span.mat-list-item-content:has-text("{lbl}")').first
        if el.count():
            el.click()
            page.wait_for_timeout(5000)
            break
    else:
        return []
    return page.evaluate(r"""()=>{
      const out=new Set();
      for(const r of document.querySelectorAll('table tbody tr'))
        for(const c of r.querySelectorAll('td')){
          const t=(c.innerText||'').split('\n')[0].trim();
          if(t.length>4 && /[A-Za-zÀ-ÿ]{4,}/.test(t) && !/^\d/.test(t)) out.add(t);}
      return [...out];}""")


def open_equipment_list_picker(page, project_url):
    """Open the Equipment list (Material List) delivery dialog. True if its picker is present.

    Not reachable by an add button — the dialog is the delivery action (`local_shipping`) on the
    Material List tab, and its price-list control is `staticWork`, not `priceList`.
    """
    page.goto(project_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    if not open_project_tab(page, "Material List", "Materialliste",
                            "Equipment list", "Equipmentliste"):
        return False
    btn = page.locator('button:has(mat-icon:text-is("local_shipping"))').first
    if not btn.count():
        return False
    btn.click(force=True)
    page.wait_for_timeout(4500)
    return page.locator('mat-select[formcontrolname="staticWork"]').count() > 0


def open_additional_service_picker(page, project_url):
    """Open the Additional Services create dialog. True if its `priceList` picker is present."""
    page.goto(project_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)
    if not open_project_tab(page, "Invoicing", "Fakturierung"):
        return False
    for lbl in ("Additional Services", "Zusatzleistungen"):
        el = page.locator(f'span.mat-list-item-content:has-text("{lbl}")').first
        if el.count():
            el.click()
            page.wait_for_timeout(4500)
            break
    else:
        return False
    add = page.locator('button:has(mat-icon:text-is("add")), mat-icon:text-is("add_circle")').first
    if not add.count():
        return False
    add.click()
    page.wait_for_timeout(4500)
    return page.locator('mat-select[formcontrolname="priceList"]').count() > 0


def options_of(page, fc):
    """Open the `fc` dropdown in the current dialog, read its options, close it again."""
    sel = page.locator(f'mat-select[formcontrolname="{fc}"]').first
    if not sel.count():
        return None
    sel.click()
    page.wait_for_timeout(1700)
    opts = [o.strip() for o in
            page.locator("div.cdk-overlay-pane mat-option").all_text_contents() if o.strip()]
    page.keyboard.press("Escape")
    page.wait_for_timeout(700)
    return opts


def fill_timesheet(page, date=None, frm=None, till=None, pick_employee=True):
    if pick_employee:
        try:
            em = page.locator('mat-select[formcontrolname="employees"]').first
            em.click()
            page.wait_for_timeout(1400)
            page.locator("div.cdk-overlay-pane mat-option").first.click()
            page.wait_for_timeout(700)
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)
        except Exception:
            pass
    for fc, val in (("date", date), ("fromTime", frm), ("toTime", till)):
        if not val:
            continue
        try:
            el = page.locator(f'input[formcontrolname="{fc}"]').first
            el.click(click_count=3)
            page.wait_for_timeout(220)
            el.fill(val)
            el.press("Tab")
            page.wait_for_timeout(900)
        except Exception:
            pass


def pricelist_options(page):
    """Open the Price List dropdown and return its option labels (dropdown left closed)."""
    sel = page.locator('mat-select[formcontrolname="priceList"]').first
    if not sel.count():
        return []
    sel.click()
    page.wait_for_timeout(1700)
    opts = [o.strip() for o in page.locator("div.cdk-overlay-pane mat-option").all_text_contents()]
    page.keyboard.press("Escape")
    page.wait_for_timeout(600)
    return opts


def select_pricelist(page, label):
    """Select a price list by exact label. Returns the chosen text, or None."""
    sel = page.locator('mat-select[formcontrolname="priceList"]').first
    if not sel.count():
        return None
    sel.click()
    page.wait_for_timeout(1700)
    opt = page.locator("div.cdk-overlay-pane mat-option").filter(
        has_text=re.compile(rf"^\s*{re.escape(strip_app_suffix(label))}(\s*\([A-Z\u00c4\u00d6\u00dc]{{1,4}}\))?\s*$"))
    if not opt.count():
        opt = page.locator(f'div.cdk-overlay-pane mat-option:text-is("{label}")')
    if not opt.count():
        page.keyboard.press("Escape")
        return None
    chosen = (opt.first.inner_text() or "").strip()
    opt.first.click()
    page.wait_for_timeout(2500)
    return chosen


def select_pricelist_item(page, item):
    """Select the dropdown option for a price-list `item` dict. Returns the chosen label, or None.

    Matches on any of the position's de/en/fr descriptions: the API stores German while the UI
    renders the logged-in language, so an exact-label match against one of them misses (gotcha 3).
    """
    d = item.get("description") if isinstance(item.get("description"), dict) else {}
    wanted = [v for v in (d.get("de"), d.get("en"), d.get("fr")) if v] or [txt(item.get("description"))]
    for label in wanted:
        chosen = select_pricelist(page, label)
        if chosen:
            return chosen
    # Last resort: compare every rendered option with matches_label.
    for label in pricelist_options(page):
        if any(matches_label(w, label) for w in wanted):
            return select_pricelist(page, label)
    return None


def read_price(page):
    try:
        return (page.locator('input[formcontrolname="price"]').first.input_value() or "").strip()
    except Exception:
        return ""


def close_dialog(page):
    """Close a dialog without saving, dismissing any discard prompt."""
    try:
        page.keyboard.press("Escape")
        page.wait_for_timeout(900)
        for lbl in ("Yes", "Ja", "Oui", "Ok", "Discard"):
            btn = page.locator(f'button:has-text("{lbl}")').first
            if btn.count() and btn.is_visible():
                btn.click()
                page.wait_for_timeout(800)
                return
    except Exception:
        pass


def norm_price(v):
    """'110.00' -> '110' so tier comparisons are robust."""
    s = (v or "").strip().replace("'", "")
    return s[:-3] if s.endswith(".00") else s
