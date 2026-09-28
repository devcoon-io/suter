"""SILO-2242: find a postProcessing project whose manual-change dialog has rows,
so a real edit and a full delete can be exercised.

READ ONLY here: opens each dialog, counts rows, closes without approving.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

SECTIONS = ("Rental Equipment", "Service", "Energy")

DIALOG_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open:false};
  return {
    open: true,
    component: d.firstElementChild ? d.firstElementChild.tagName : '',
    inputCount: d.querySelectorAll('input').length,
    deleteBtns: [...d.querySelectorAll('button')].filter(
      b => ['delete','close','remove','clear'].includes(
        ((b.querySelector('mat-icon')||{}).textContent||'').trim())).length,
    rows: [...d.querySelectorAll('tr')].map(
      tr => [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim())
             .filter(Boolean)).filter(r => r.length),
    text: (d.innerText||'').slice(0,200)
  };
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        pr = api(page, "/api/projects")
        pp = [x for x in (pr["json"] or []) if x.get("state") == "postProcessing"]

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

            print(f"\n=== {str(proj.get('number')):10s} "
                  f"{str(proj.get('name'))[:34]} {pid}")
            for sec in SECTIONS:
                loc = page.locator(f"*:text-is('{sec}')").first
                if not loc.count():
                    continue
                loc.click(force=True)
                page.wait_for_timeout(3500)
                pan = page.locator("button:has(mat-icon:text-is('pan_tool'))").first
                if not pan.count():
                    print(f"   {sec:18s} no pan_tool")
                    continue
                pan.click(force=True)
                page.wait_for_timeout(3500)
                d = page.evaluate(DIALOG_JS)
                print(f"   {sec:18s} open={d.get('open')} "
                      f"inputs={d.get('inputCount')} "
                      f"delBtns={d.get('deleteBtns')} "
                      f"rows={len(d.get('rows') or [])}")
                if d.get("rows"):
                    for r in d["rows"][:4]:
                        print("        ", r)
                page.keyboard.press("Escape")
                page.wait_for_timeout(1500)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
