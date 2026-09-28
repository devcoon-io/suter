"""SILO-2242 verification: manual invoice change on a postProcessing project.

KEY GATE, from the deployed build:
    get isManualChangeAvailable() {
      const u = this.authService.currentUser();
      return (u?._id === this.project?.employee?._id || u.manualInvoicingChange)
             && 'postProcessing' === this.project.state;
    }
So the manual-change control only exists when the project is in postProcessing
AND the user either owns the project or holds manualInvoicingChange. On any
other state the button is simply absent, which is NOT a defect.

The control is the 'pan_tool' icon (tooltip billing.manualInvoiceChange), NOT
'switch_access_shortcut_add' - that one is initTemplate() and opens a generic
'Are you sure?' confirm. Clicking the wrong one looks exactly like "the manual
change dialog never opens".

READ ONLY with respect to Abacus: no invoice is completed.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)

STATE_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  return [...document.querySelectorAll('mat-dialog-container')].filter(vis).map(d => ({
    component: d.firstElementChild ? d.firstElementChild.tagName : '',
    title: ((d.querySelector('h1,h2,h3')||{}).innerText||'').trim().slice(0,70),
    buttons: [...d.querySelectorAll('button')].map(b => (b.innerText||'').trim())
             .filter(Boolean),
    inputs: [...d.querySelectorAll('input')].map(i => ({
      fc: i.getAttribute('formcontrolname')||'', val: (i.value||'').slice(0,16)})),
    rows: [...d.querySelectorAll('tr')].map(
      tr => [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim())
             .filter(Boolean)).filter(r => r.length),
    text: (d.innerText||'').slice(0,400)
  }));
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        pr = api(page, "/api/projects")
        pp = [x for x in (pr["json"] or []) if x.get("state") == "postProcessing"]
        print(f"{len(pp)} postProcessing projects on SET")

        for proj in pp[:6]:
            pid = proj["_id"]
            page.goto(f"{BASE}/projects/kanbanBoard/{pid}",
                      wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(6000)
            tab = page.locator("a[mat-tab-link]:has-text('Invoicing')").first
            if not tab.count():
                continue
            tab.click(force=True)
            page.wait_for_timeout(6000)

            found = {}
            for sec in ("Rental Equipment", "Service", "Energy"):
                loc = page.locator(f"*:text-is('{sec}')").first
                if not loc.count():
                    continue
                loc.click(force=True)
                page.wait_for_timeout(4000)
                has = page.evaluate(
                    """() => !![...document.querySelectorAll('button')].find(
                         b => (b.querySelector('mat-icon')||{}).textContent
                                ?.trim() === 'pan_tool')"""
                )
                found[sec] = has

            print(f"\n{str(proj.get('number')):10s} {str(proj.get('name'))[:34]:34s} "
                  f"pan_tool per section: {found}")

            if any(found.values()):
                sec = next(k for k, v in found.items() if v)
                print(f"  -> exercising '{sec}'")
                page.locator(f"*:text-is('{sec}')").first.click(force=True)
                page.wait_for_timeout(4000)
                page.locator(
                    "button:has(mat-icon:text-is('pan_tool'))").first.click(force=True)
                page.wait_for_timeout(4000)
                for i, d in enumerate(page.evaluate(STATE_JS)):
                    print(f"   dialog {i}: {d['component']} | {d['title']} | "
                          f"{d['buttons']}")
                page.screenshot(path=str(OUT / f"pantool_{pid[:8]}.jpeg"),
                                quality=68, type="jpeg")
                print("   PID:", pid)
                break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
