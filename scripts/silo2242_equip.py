"""Check whether the Rental Equipment manual-change dialog can add positions,
which would make the SILO-2242 regression test repeatable."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"

DLG = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open:false};
  return {open:true, component: d.firstElementChild?.tagName || '',
    inputs: d.querySelectorAll('input').length,
    buttons: [...d.querySelectorAll('button')].map(b => ({
      txt: (b.innerText||'').trim().slice(0,16),
      icon: ((b.querySelector('mat-icon')||{}).textContent||'').trim()})),
    text: (d.innerText||'').slice(0,300)};
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        pr = api(page, "/api/projects")
        pp = [x for x in (pr["json"] or []) if x.get("state") == "postProcessing"]

        for proj in pp[:4]:
            pid = proj["_id"]
            page.goto(f"{BASE}/projects/kanbanBoard/{pid}",
                      wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(5500)
            t = page.locator("a[mat-tab-link]:has-text('Invoicing')").first
            if not t.count():
                continue
            t.click(force=True)
            page.wait_for_timeout(5500)
            page.locator("*:text-is('Rental Equipment')").first.click(force=True)
            page.wait_for_timeout(4000)
            pan = page.locator("button:has(mat-icon:text-is('pan_tool'))").first
            if not pan.count():
                continue
            pan.click(force=True)
            page.wait_for_timeout(4500)

            d = page.evaluate(DLG)
            icons = [b["icon"] for b in d.get("buttons") or []]
            print(f"\n{pid} {str(proj.get('name'))[:34]}")
            print("   component:", d.get("component"), "inputs:", d.get("inputs"))
            print("   button icons:", icons)
            print("   has add:", "add" in icons)
            if "add" in icons:
                page.locator(
                    "mat-dialog-container button:has(mat-icon:text-is('add'))"
                ).first.click(force=True)
                page.wait_for_timeout(3000)
                after = page.evaluate(DLG)
                print("   after add -> inputs:", after.get("inputs"),
                      "component:", after.get("component"))
                print("   text:", (after.get("text") or "")[:200].replace("\n", " | "))
                page.screenshot(path=str(OUT / "equip_add.jpeg"), quality=72,
                                type="jpeg")
                print("   USABLE FIXTURE:", pid)
                break
            page.keyboard.press("Escape")
            page.wait_for_timeout(1200)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
