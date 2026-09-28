"""SILO-2242 live test: perform a manual FULL DELETE through the UI and verify
the billing copy is stored with an empty records array and the invoice reflects it.

Fixture: SET 6a779cfa1d83bfb565d5c0b9 (QA2046B), state postProcessing.
Section: Energy (its manual-change dialog carries one position, QA-WL-1).

Steps
  1. Read the billing copy and Energy total BEFORE.
  2. Open Energy -> pan_tool -> the manual change dialog.
  3. Press the row's 'delete' to remove the only position, then Approve.
  4. Re-read the stored billing copy from the API and the on-screen total.

Expected on the fixed build: energy.records is stored as an EMPTY ARRAY (not
absent), which isSectionReplaced() and applyBillingCopy() both treat as a real
change. The pre-fix build dropped it.

Does NOT complete the invoice, so nothing is submitted to Abacus.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)

PID = "6a779cfa1d83bfb565d5c0b9"
DATE = "2026-09-01"

DIALOG_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open:false};
  return {open:true,
    component: d.firstElementChild ? d.firstElementChild.tagName : '',
    inputs: [...d.querySelectorAll('input')].map(i => ({
      fc: i.getAttribute('formcontrolname')||'', val: i.value})),
    deletes: [...d.querySelectorAll('button')].filter(
      b => ((b.querySelector('mat-icon')||{}).textContent||'').trim() === 'delete').length,
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
             .filter(Boolean)};
}"""


def copy_state(page):
    r = api(page, f"/api/billingByProject?id={PID}&date={DATE}")
    b = r["json"] or {}
    bt = b.get("billingTemplate") or {}
    return bt.get("billingCopy"), b


def show(label, copy):
    print(f"\n--- {label} ---")
    if not copy:
        print("   (no billing copy)")
        return
    for sec in ("equipments", "work", "energy"):
        s = copy.get(sec) or {}
        recs = s.get("records")
        print(f"   {sec:11s} applied={str(s.get('applied')):5s} "
              f"records={'None' if recs is None else f'[{len(recs)}]'} "
              f"total={s.get('total')} totalDiff={s.get('totalDiff')}")
    print(f"   overall applied={copy.get('applied')}")


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        before, _ = copy_state(page)
        show("BILLING COPY BEFORE", before)

        page.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(6000)
        page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
        page.wait_for_timeout(6000)
        page.locator("*:text-is('Energy')").first.click(force=True)
        page.wait_for_timeout(5000)
        page.locator("button:has(mat-icon:text-is('pan_tool'))").first.click(force=True)
        page.wait_for_timeout(5000)

        d = page.evaluate(DIALOG_JS)
        print("\ndialog:", d.get("component"), "| deletes:", d.get("deletes"),
              "| inputs:", [(i["fc"], i["val"][:26]) for i in d.get("inputs") or []])
        page.screenshot(path=str(OUT / "del_01_before.jpeg"), quality=70, type="jpeg")

        # Remove every position -> the FULL DELETE case.
        # The 'delete' control TOGGLES the row (click again and it returns), so
        # clicking in a loop alternates 4 inputs -> 0 -> 4. Click once per row
        # and stop as soon as the rows are gone.
        state = page.evaluate(DIALOG_JS)
        n_before = len(state.get("inputs") or [])
        for attempt in range(6):
            cur = len(page.evaluate(DIALOG_JS).get("inputs") or [])
            if cur == 0:
                print(f"   all rows removed after {attempt} click(s)")
                break
            btn = page.locator(
                "mat-dialog-container button:has(mat-icon:text-is('delete'))").first
            if not btn.count():
                break
            btn.click(force=True)
            page.wait_for_timeout(2000)
            print(f"   delete click {attempt + 1}: inputs {cur} -> "
                  f"{len(page.evaluate(DIALOG_JS).get('inputs') or [])}")

        after_del = page.evaluate(DIALOG_JS)
        print("after deleting rows -> deletes:", after_del.get("deletes"),
              "inputs:", len(after_del.get("inputs") or []),
              f"(started with {n_before})")
        page.screenshot(path=str(OUT / "del_02_emptied.jpeg"), quality=70, type="jpeg")

        approve = page.locator(
            "mat-dialog-container button:has-text('Approve')").first
        if approve.count():
            print("pressing Approve")
            approve.click(force=True)
            page.wait_for_timeout(5000)
        else:
            print("NO Approve button")

        # Approve advances to a REASON step inside the same dialog
        # (buttons: close / Back / Save). Without pressing Save nothing is
        # persisted, which looks exactly like "the manual change did not apply".
        st = page.evaluate(DIALOG_JS)
        print("dialog after approve:", st.get("component"), st.get("buttons"))
        page.screenshot(path=str(OUT / "del_03_reason_step.jpeg"), quality=70,
                        type="jpeg")

        reason = page.locator(
            "mat-dialog-container textarea, "
            "mat-dialog-container input[formcontrolname='reason']").first
        if reason.count():
            reason.fill("QA SILO-2242: manual full delete verification")
            page.wait_for_timeout(800)
            print("filled reason")

        save = page.locator("mat-dialog-container button:has-text('Save')").first
        if save.count():
            print("pressing Save")
            save.click(force=True)
            page.wait_for_timeout(7000)
        else:
            print("NO Save button on the reason step")

        page.screenshot(path=str(OUT / "del_04_after_save.jpeg"), quality=70,
                        type="jpeg")

        page.wait_for_timeout(3000)
        after, bafter = copy_state(page)
        show("BILLING COPY AFTER", after)

        print("\n=== VERDICT INPUT ===")
        en = (after or {}).get("energy") or {}
        recs = en.get("records")
        print(f"   energy.records stored as: "
              f"{'EMPTY ARRAY' if isinstance(recs, list) and not recs else recs}")
        print(f"   isSectionReplaced(energy) = "
              f"{bool(recs is not None) and not en.get('applied')}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
