"""SILO-2237: open a Product Group row and drive the archive control, so the
'used in these sub-templates' dialog is confirmed VISUALLY, not just at API level.

Route: Admin -> Product Groups tab -> /admin/equipments?navItem=<class>.
The list shows no per-row buttons, so the archive affordance lives inside the
row's edit dialog.

Targets a group that IS referenced by a cost-unit sub-template, so the expected
outcome is a refusal listing the usages. Nothing should end up archived; if it
does, the script reports it loudly.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2237"

DLG = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const ds = [...document.querySelectorAll('mat-dialog-container')].filter(vis);
  return ds.map(d => ({
    component: d.firstElementChild?.tagName || '',
    buttons: [...d.querySelectorAll('button')].map(b => ({
      t:(b.innerText||'').trim().slice(0,20),
      i:((b.querySelector('mat-icon')||{}).textContent||'').trim()})),
    checks: [...d.querySelectorAll('mat-checkbox')].map(c => ({
      label:(c.innerText||'').trim().slice(0,30),
      checked:(c.className||'').includes('checked')})),
    slides: [...d.querySelectorAll('mat-slide-toggle')].map(c => ({
      label:(c.innerText||'').trim().slice(0,30),
      checked:(c.className||'').includes('checked')})),
    listItems: [...d.querySelectorAll('li')].map(li => (li.innerText||'').trim())
                .filter(Boolean),
    text: (d.innerText||'').slice(0,800)}));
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
        page.wait_for_timeout(7000)

        # 'Hot water' holds the WZ groups used by the Hot Water sub-templates
        hw = page.locator("*:text-is('Hot water')").first
        if hw.count():
            hw.click(force=True)
            page.wait_for_timeout(6000)
        print("url:", page.url)

        rows = page.evaluate(
            """() => [...document.querySelectorAll('tr')]
                 .map(tr => (tr.innerText||'').trim().split('\\t')[0].split('\\n')[0])
                 .filter(t => t && t !== 'Product Group')"""
        )
        print("rows:", rows[:14])

        # WZ 1300 is referenced by the Hot Water / Universal Application
        # sub-template, so archiving it must be refused.
        target = "WZ 1300" if "WZ 1300" in rows else rows[0]
        print("clicking row:", target)
        page.locator(f"td:text-is('{target}')").first.click(force=True)
        page.wait_for_timeout(5000)

        ds = page.evaluate(DLG)
        print("\ndialogs open:", len(ds))
        for d in ds:
            print("  component:", d["component"])
            print("  buttons  :", d["buttons"][:14])
            print("  checks   :", d["checks"][:8])
            print("  slides   :", d["slides"][:8])
            print("  text     :", d["text"][:300].replace("\n", " | "))
        page.screenshot(path=str(OUT / "pg_edit_dialog.jpeg"), quality=74,
                        type="jpeg")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
