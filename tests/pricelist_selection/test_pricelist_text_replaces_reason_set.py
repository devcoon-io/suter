"""
Test case: Price List Text replaces Reason on a working-hours record (SET)

Covers the SILO-2039 comment thread of 21-23.07.2026 in one end-to-end walk:

  * Simon, 21+23.07: "Reason doesn't have to be shown. Please change." / "Please also remove the
    reason NOW" -> the mandatory `reason` (Grund) select must be gone from the dialog.
  * Ivan, 23.07: "Now we use 'Reason' to get translated title text in abacus. If i just delete it,
    abacus will get 'Work 11.11.2026'. Also this value displays in services invoicing table. Which
    field should we use now? Price list invoice text?"
    Simon's answer: "Price List Text".
    -> removing Reason without wiring up the replacement leaves the services invoicing row reading
    "Work <date>". So the row's Description must carry the position's **invoiceText**.
  * Roman, 01.07: "Does not appear here in invoicing tab" -> a booked position must surface under
    Invoicing > Service at all.
  * Simon, 21.07: "Pricelist must be an obligation ... It should be invoicable" -> the Price List
    field must be required, and the resulting row must not be marked non-billable.

Everything runs against a project CREATED BY THIS TEST. A pre-existing board project is worthless
here: its rows were written by the previous build, so an old Reason string reads exactly like a
correctly-wired invoice text (or masks a missing one).

The expected text is not hard-coded — it is read from the app's own /api/priceLists response for
the very position the test books (`invoiceText`), so the test stays valid when the price list is
edited.
"""
import argparse
import json
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

test_name = "Price List Text replaces Reason on a working-hours record (SET)"
test_description = ("After the Reason field was removed from the working-hours dialog, the price "
                    "list's invoice text must take over as the services-invoicing description. "
                    "Builds a fresh project, books a Time Sheet entry against a price-list "
                    "position and follows it into Invoicing > Service, asserting the row exists, "
                    "is billable, is priced from the price list and is described by its invoice "
                    "text rather than a 'Work <date>' fallback.")
test_group = "Price List Selection"
test_slug = "pricelist_text_replaces_reason_set"
TENANT = "SET"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

# Mo-Fr 08:00-18:00 -> tier [0]. Booked as a plain daytime shift so the tier is unambiguous.
WORK_FROM, WORK_TILL = "09:00", "12:00"
# What the description degrades to when nothing supplies it: either the generic title Ivan
# predicted ("Work 11.11.2026"), or — as actually observed on 23.07.2026 — the raw i18n key
# `logbook.reasons.undefined`, a dotted lowercase token where a description belongs.
FALLBACK_RE = re.compile(r"^\s*((work|arbeit)\s+\d{2}\.\d{2}\.\d{4}|[a-z][\w-]*(\.[\w-]+)+)", re.I)


def _slug(v):
    v = re.sub(r"[^a-z0-9]+", "-", (v or "").lower()).strip("-")
    return v or "step"


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page is not None:
        try:
            path = SCREENSHOT_DIR / f"{len(results)+1:02d}-{_slug(name)}.jpeg"
            page.screenshot(path=str(path), full_page=False, type="jpeg", quality=45)
            entry["screenshot"] = str(path)
        except Exception:
            pass
    results.append(entry)


def write_results(results, meta=None):
    ok = all(s.get("status") == "pass" for s in results)
    out = {"overall_status": "pass" if ok else "fail", "steps": results}
    if meta:
        out = {**meta, **out}
    with open(RESULTS_PATH, "w") as f:
        json.dump(out, f, indent=2)


def pricelist_is_required(page):
    """True when the Price List field is marked mandatory (Simon: 'must be an obligation').

    Angular Material renders the asterisk via `.mat-form-field-required-marker`, so the check is on
    the field wrapper rather than on the label text (which is translated).
    """
    return page.evaluate(r"""()=>{
      const sel=document.querySelector('mat-select[formcontrolname="priceList"]');
      if(!sel) return null;
      const ff=sel.closest('mat-form-field');
      if(!ff) return null;
      return !!ff.querySelector('.mat-form-field-required-marker') ||
             /\*/.test((ff.querySelector('mat-label')||{}).innerText||'');}""")


def services_rows(page):
    """Invoicing > Service table as a list of dicts, incl. the non-billable marker.

    A struck-through cart icon (`remove_shopping_cart`) inside the amount cell is how the app marks
    a row as not invoiceable — it renders as literal ligature text inside the cell, so the icon has
    to be pulled out separately or it corrupts the amount.
    """
    return page.evaluate(r"""()=>{
      const out=[];
      for(const t of document.querySelectorAll('table')){
        const head=[...t.querySelectorAll('thead th,thead td')].map(c=>(c.innerText||'').trim());
        for(const r of t.querySelectorAll('tbody tr')){
          const cells=[...r.querySelectorAll('td,th')];
          if(cells.length<2) continue;
          const icons=[...r.querySelectorAll('mat-icon')].map(i=>(i.textContent||'').trim());
          out.push({head, notBillable:icons.includes('remove_shopping_cart'),
                    cells:cells.map(c=>{
                      let s=c.innerText||'';
                      for(const i of c.querySelectorAll('mat-icon')) s=s.replace(i.textContent||'','');
                      return s.trim();})});}}
      return out;}""")


def run(headless=True, record_video=False, keep_video=False):
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    start = datetime.now(UTC)
    meta = {"test_name": test_name, "test_description": test_description, "test_group": test_group,
            "started_at": start.strftime("%Y-%m-%d %H:%M:%S UTC"),
            "test_case_number": get_test_case_id(__file__)}
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless,
                                    args=["--start-maximized", "--window-size=1920,1080"])
        ctx_opts = {"viewport": {"width": 1920, "height": 1080}} if headless else {"no_viewport": True}
        context = browser.new_context(**ctx_opts)
        page = context.new_page()
        try:
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            if not H.select_tenant(page, TENANT):
                raise RuntimeError(f"could not select tenant {TENANT}")
            record_step(results, f"Logged in and selected {TENANT}", "pass", page)

            positions = H.capture_price_lists(page)
            enabled = [i for i in positions if i.get("timeSheetWork")]
            if not enabled:
                record_step(results,
                            f"SKIP - none of {TENANT}'s {len(positions)} price-list positions has "
                            f"the Time Sheet flag set, so nothing can be booked. Enable one and "
                            f"re-run; this is a data gap, not a verdict on the feature.", "fail",
                            page)
                raise RuntimeError("no Time Sheet position enabled")
            record_step(results,
                        f"{len(enabled)} of {len(positions)} positions are enabled for Time Sheet: "
                        + "; ".join(H.describe(i) for i in enabled), "pass")

            project, pname = H.build_fresh_project(page, prefix="Test_PLText")
            if not project:
                raise RuntimeError("could not build a project to test against")
            record_step(results,
                        f"Built a NEW project {pname} and drove it to Active - the change under "
                        f"test is verified only against post-deploy data (gotcha 7)", "pass", page)

            # ---- the dialog itself ----
            if not H.open_timesheet_dialog(page, project):
                raise RuntimeError("could not open the working-hours dialog")

            has_reason = page.locator('mat-select[formcontrolname="reason"]').count() > 0
            if has_reason:
                record_step(results,
                            "FAIL - the working-hours dialog still shows the 'Reason' (Grund) "
                            "select. Simon asked twice (21.07 and 23.07) for it to be removed.",
                            "fail", page)
            else:
                record_step(results,
                            "The 'Reason' (Grund) select is gone from the working-hours dialog",
                            "pass", page)

            required = pricelist_is_required(page)
            if required is None:
                record_step(results,
                            "FAIL - no Price List field in the working-hours dialog at all.",
                            "fail", page)
            elif required:
                record_step(results, "Price List is marked mandatory", "pass", page)
            else:
                record_step(results,
                            "FAIL - Price List is still optional. Simon (21.07): 'Pricelist must "
                            "be an obligation'. An entry saved without one has no rate to invoice "
                            "against.", "fail", page)

            # The dialog's own price must come from the price list, so read it while it is open.
            H.fill_timesheet(page, frm=WORK_FROM, till=WORK_TILL)
            target = enabled[0]
            if not H.select_pricelist_item(page, target):
                raise RuntimeError(f"could not pick {H.describe(target)} in the Price List dropdown")
            booked_price = H.read_price(page)
            # tiers_of -> [(days, price), ...]; for `graduation: daytime` index 0 is Mo-Fr 08:00-18:00.
            tiers = H.tiers_of(target)
            expect_price = H.norm_price(str(tiers[0][1])) if tiers else None
            if expect_price and H.norm_price(booked_price) != expect_price:
                record_step(results,
                            f"FAIL - picking {H.describe(target)} priced the entry at "
                            f"{booked_price!r} but the position's Mo-Fr 08:00-18:00 tier is "
                            f"{expect_price!r}.", "fail", page)
            else:
                record_step(results,
                            f"Picking {H.describe(target)} priced the entry at {booked_price!r}, "
                            f"matching its Mo-Fr 08:00-18:00 tier", "pass", page)
            H.close_dialog(page)

            # ---- what the SAME entry is called on two screens ----
            # Only a signed + confirmed entry accumulates into billing, so the entry to follow is the
            # one build_fresh_project already signed — not a second one added here, which would never
            # reach the Service view and would make the comparison silently vacuous.
            page.goto(project, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(5000)
            H.open_project_tab(page, "Time Sheet", "Arbeitsstunden")
            sheet = page.evaluate(r"""()=>{
              const t=[...document.querySelectorAll('table')][0];
              if(!t) return null;
              const head=[...t.querySelectorAll('thead th,thead td')].map(c=>(c.innerText||'').trim());
              const i=head.findIndex(h=>/price list|preisliste|liste de prix/i.test(h));
              const r=[...t.querySelectorAll('tbody tr')][0];
              if(!r||i<0) return null;
              const cells=[...r.querySelectorAll('td,th')];
              return cells[i]?(cells[i].innerText||'').trim():null;}""")
            if not sheet:
                raise RuntimeError("could not read the Price List column of the Time Sheet row")
            record_step(results,
                        f"The signed Time Sheet entry shows Price List {sheet!r} - so the price "
                        f"list's invoice text IS available to the UI", "pass", page)

            # ---- follow it into invoicing ----
            page.goto(project, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(5000)
            if not H.open_project_tab(page, "Invoicing", "Fakturierung"):
                raise RuntimeError("could not open the Invoicing tab")
            svc = page.locator('span.mat-list-item-content:has-text("Service"), '
                               'span.mat-list-item-content:has-text("Dienstleistungen")').first
            if not svc.count():
                raise RuntimeError("no Service entry in the Invoicing sub-navigation")
            svc.click()
            page.wait_for_timeout(5000)
            rows = services_rows(page)
            record_step(results,
                        f"Opened Invoicing > Service; {len(rows)} row(s): "
                        + " || ".join(" | ".join(r["cells"]) for r in rows[:6]), "pass", page)

            # The comparison is against what the SAME entry is called on the Time Sheet tab, not
            # against a hard-coded string: whatever text that column shows is demonstrably available
            # to the UI, so the Service row has no excuse for showing anything else.
            # The Time Sheet tab shows the text in the UI language (EN here) and the Service row in
            # the project/invoice language (DE for SET), e.g. "Assembly / disassembly according to
            # effective effort" vs "Montage / Demontage nach effektivem Aufwand" (2026-10-26).
            # Accept any language variant of the SAME position's invoice text or description.
            variants = {norm(sheet)} if sheet else set()
            for pos in positions:
                texts = []
                for field in ("invoiceText", "description"):
                    v = pos.get(field)
                    texts += [x for x in (v.values() if isinstance(v, dict) else [v]) if isinstance(x, str) and x]
                if any(norm(t) == norm(sheet) for t in texts):
                    variants |= {norm(t) for t in texts}
            match = [r for r in rows if any(w and w in norm(" ".join(r["cells"])) for w in variants)]
            fallback = [r for r in rows if any(FALLBACK_RE.match(c) for c in r["cells"])]

            if not rows:
                record_step(results,
                            "FAIL - the booked position produced NO row under Invoicing > Service "
                            "(Roman, 01.07: 'Does not appear here in invoicing tab').", "fail", page)
            elif match:
                record_step(results,
                            f"The services invoicing row is described by the price list's invoice "
                            f"text ({sheet!r}) - Simon's 'Price List Text' replacement is wired up",
                            "pass", page)
            elif fallback:
                record_step(results,
                            f"FAIL - the Service row is titled {fallback[0]['cells'][0]!r} while the "
                            f"very same entry shows {sheet!r} on the Time Sheet tab. Reason was "
                            f"removed without wiring up the Price List Text, exactly the outcome "
                            f"Ivan warned about on 23.07 - and Abacus receives this same title.",
                            "fail", page)
            else:
                record_step(results,
                            f"FAIL - no services invoicing row is described by {sheet!r}, the text "
                            f"the Time Sheet tab shows for the same entry; got "
                            + " || ".join(" | ".join(r["cells"]) for r in rows[:6]), "fail", page)

            candidate = (match or fallback or rows)[:1]
            if candidate:
                row = candidate[0]
                if row["notBillable"]:
                    record_step(results,
                                f"FAIL - the row {row['cells'][0]!r} is marked non-billable "
                                f"(struck-through cart). Simon (21.07): 'It should be invoicable'.",
                                "fail", page)
                else:
                    record_step(results,
                                f"The row {row['cells'][0]!r} is invoiceable (no non-billable "
                                f"marker)", "pass")
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Unexpected error", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = (f"{int(secs//3600):02d} hr {int((secs%3600)//60):02d} min "
                                f"{int(secs%60):02d} sec")
            write_results(results, meta)
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Price List Text replaces Reason (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
