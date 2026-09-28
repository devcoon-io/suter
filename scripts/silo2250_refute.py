"""SILO-2250 STEP 5: REFUTATION on a second, independent fixture.

The first run passed: on project 6a858efc8c7b235cf59a9da7 deleting position [0]
of 3 removed exactly 6a867bc01709fb7dc9b3606d and left the last row alive
(total 972.00 -> 189.00).

But one delete is weak evidence. With the OLD code, splice(-1,1) always kills
the LAST element, so deleting index 0 of 3 and deleting the MIDDLE of 3 are both
distinguishable from the bug, yet a single sample could still hide an ordering
coincidence. Two more cases make it solid:

  A. delete the MIDDLE position of 3   -> middle must go, last must stay
  B. delete the LAST position          -> this is the case where correct and
                                          buggy behaviour LOOK THE SAME, so
                                          verify by _id, not by row text

Fixture: project 6a82fe5c1f81ff9e9f0cbfd5 (3 equipments, untouched so far).

Writes to staging. QA project, not customer data.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2250"
VID = OUT / "video"
PID = "6a82fe5c1f81ff9e9f0cbfd5"


def shot(page, name):
    p = OUT / f"{name}.jpeg"
    page.screenshot(path=str(p), quality=82, type="jpeg", full_page=True)
    print(f"    [shot] {p.name}")


def rows_of(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('table tbody tr')]
             .map(tr => (tr.innerText||'').replace(/\\s+/g,' ').trim().slice(0,70))
             .filter(t => t)""")


def api_ids(page, pid):
    r = api(page, f"/api/billingByProject?id={pid}")
    data = r["json"]
    for it in (data if isinstance(data, list) else [data]):
        bt = (it or {}).get("billingTemplate") or {}
        if bt.get("equipments"):
            return [e.get("_id") for e in bt["equipments"]]
    return []


def open_tab(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}",
              wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(7000)
    page.locator('a[mat-tab-link]:has-text("Invoicing")').first.click(force=True)
    page.wait_for_timeout(7000)
    page.locator("text='Rental Equipment'").first.click(force=True)
    page.wait_for_timeout(7000)


def delete_row(page, idx, label):
    before_ids = api_ids(page, PID)
    before_rows = rows_of(page)
    print(f"\n=== {label}: deleting row index {idx} ===")
    for i, r in enumerate(before_rows[:4]):
        print(f"   before [{i}] {r}")
    print("   ids before:", before_ids)
    if idx >= len(before_ids):
        print("   not enough rows, skipping")
        return

    expected_gone = before_ids[idx]
    row = page.locator("table tbody tr").nth(idx)
    row.locator("mat-icon:text-is('edit')").first.click(force=True)
    page.wait_for_timeout(5000)
    page.locator("mat-dialog-container button:has-text('Remove')").first.click(force=True)
    page.wait_for_timeout(2500)
    conf = page.locator("mat-dialog-container button:has-text('Ok'), "
                        "mat-dialog-container button:has-text('Yes')")
    if conf.count():
        conf.first.click(force=True)
    page.wait_for_timeout(9000)
    shot(page, f"09_{label}")

    after_ids = api_ids(page, PID)
    after_rows = rows_of(page)
    for i, r in enumerate(after_rows[:4]):
        print(f"   after  [{i}] {r}")
    print("   ids after :", after_ids)
    removed = [i for i in before_ids if i not in after_ids]
    print(f"   expected removed: {expected_gone}")
    print(f"   actually removed: {removed}")
    if removed == [expected_gone]:
        print("   >>> PASS: exactly the chosen position was removed")
    elif removed == [before_ids[-1]]:
        print("   >>> FAIL: the LAST position was removed (SUP-520 bug)")
    else:
        print("   >>> UNEXPECTED")


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=110)
        try:
            login(page)
            switch_tenant(page, "SET")
            open_tab(page, PID)
            shot(page, "09_fixture2_before")
            # case A: the MIDDLE of three
            delete_row(page, 1, "middle_of_3")
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2250_refute.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
