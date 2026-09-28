"""Find a postProcessing project whose Energy/Equipment manual-change dialog
still opens with at least one position, for use as the SILO-2242 fixture."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

DLG = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open:false, inputs:0};
  return {open:true, component: d.firstElementChild?.tagName || '',
          inputs: d.querySelectorAll('input').length};
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        pr = api(page, "/api/projects")
        pp = [x for x in (pr["json"] or []) if x.get("state") == "postProcessing"]
        print(f"{len(pp)} postProcessing projects\n")

        for proj in pp:
            pid = proj["_id"]
            page.goto(f"{BASE}/projects/kanbanBoard/{pid}",
                      wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(5500)
            tab = page.locator("a[mat-tab-link]:has-text('Invoicing')").first
            if not tab.count():
                continue
            tab.click(force=True)
            page.wait_for_timeout(5500)

            for sec in ("Energy", "Rental Equipment", "Service"):
                loc = page.locator(f"*:text-is('{sec}')").first
                if not loc.count():
                    continue
                loc.click(force=True)
                page.wait_for_timeout(3500)
                pan = page.locator("button:has(mat-icon:text-is('pan_tool'))").first
                if not pan.count():
                    continue
                pan.click(force=True)
                page.wait_for_timeout(4000)
                d = page.evaluate(DLG)
                if d.get("inputs", 0) > 0:
                    print(f"USABLE  {pid}  section={sec}  "
                          f"inputs={d['inputs']}  {d['component']}")
                    print(f"        {proj.get('number')} {str(proj.get('name'))[:40]}")
                page.keyboard.press("Escape")
                page.wait_for_timeout(1200)
                page.keyboard.press("Escape")
                page.wait_for_timeout(1000)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
