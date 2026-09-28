"""SILO-2237 VISUAL: press Archiving on an in-use Product Group and capture the
dialog that lists where it is still used.

Roman comment 48234 asks for two things:
  1. a Price List / Product Group cannot be archived while a sub-template uses it
  2. the system SHOWS the list of places it is still used

The API half is proven (409 + usages). This proves the user-facing half.

Path to the control, which is not obvious:
  Admin -> Product Groups tab -> /admin/equipments?navItem=water
  -> click the span.cursor-pointer INSIDE the name cell (the row and the td
     are both inert)
  -> APP-EQUIPMENT-GROUP dialog -> 'Archiving' button

Target WZ 1300, which the Hot Water / Universal Application sub-template
references, so archiving must be refused and nothing changes.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2237"
OUT.mkdir(parents=True, exist_ok=True)

TARGET = "WZ 1300"

DLG = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const ds = [...document.querySelectorAll('mat-dialog-container')].filter(vis);
  return ds.map(d => ({
    component: d.firstElementChild?.tagName || '',
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
              .filter(Boolean),
    listItems: [...d.querySelectorAll('li')].map(li => (li.innerText||'').trim())
                .filter(Boolean),
    html: d.innerHTML.length,
    text: (d.innerText||'').slice(0,1200)}));
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        page.goto(f"{BASE}/admin/priceList", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(7000)
        page.locator("*:text-is('Product Groups')").first.click(force=True)
        page.wait_for_timeout(6000)
        page.locator("*:text-is('Hot water')").first.click(force=True)
        page.wait_for_timeout(6000)

        page.locator(f"span.cursor-pointer:text-is('{TARGET}')").first.click(force=True)
        page.wait_for_timeout(5000)
        print("edit dialog:", [d["component"] for d in page.evaluate(DLG)])
        page.screenshot(path=str(OUT / "vis_1_edit.jpeg"), quality=75, type="jpeg")

        arch = page.locator("mat-dialog-container button:has-text('Archiving')").first
        print("Archiving button:", arch.count() > 0)
        arch.click(force=True)
        page.wait_for_timeout(3500)

        ds = page.evaluate(DLG)
        print("\nafter Archiving -> dialogs:", [d["component"] for d in ds])
        for d in ds:
            print(f"   {d['component']}: buttons={d['buttons'][:8]}")
            print(f"      text: {d['text'][:200]}")
        page.screenshot(path=str(OUT / "vis_2_confirm.jpeg"), quality=75, type="jpeg")

        # confirm the "are you sure" so the guard actually fires
        ok = page.locator("mat-dialog-container button:has-text('Ok')").last
        if ok.count():
            print("\nconfirming with Ok")
            ok.click(force=True)
            page.wait_for_timeout(5000)

        ds2 = page.evaluate(DLG)
        print("\nRESULT dialogs:", [d["component"] for d in ds2])
        for d in ds2:
            print(f"\n=== {d['component']} ===")
            print("buttons  :", d["buttons"][:8])
            print("listItems:", d["listItems"][:10])
            print("text     :\n", d["text"][:900])
        page.screenshot(path=str(OUT / "vis_3_guard_dialog.jpeg"), quality=78,
                        type="jpeg")

        snack = page.evaluate(
            "() => [...document.querySelectorAll('simple-snack-bar,"
            ".mat-snack-bar-container')].map(e => (e.innerText||'').trim())")
        print("\nsnackbars:", snack)

        # confirm nothing was archived
        page.wait_for_timeout(1500)
        groups = api(page, "/api/equipmentGroups")["json"] or []
        hit = [g for g in groups
               if str((g.get("name") or {}).get("en") or g.get("name")) == TARGET]
        if hit:
            print(f"\n{TARGET} archived flag now: {hit[0].get('archived')}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
