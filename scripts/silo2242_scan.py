"""SILO-2242: find a project + section that actually has billable records in the
current period, so the manual change dialog can be exercised.

The manual-change trigger ('switch_access_shortcut_add') only appears on sections
that have something to change. Most staging projects show 0.00 for the current
period, so a scan is needed before any end-to-end attempt.

READ ONLY. Opens nothing that writes; completes no invoice.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

SECTIONS = ("Rental Equipment", "Service", "Energy")


def scan(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}", wait_until="domcontentloaded",
              timeout=40000)
    page.wait_for_timeout(6000)
    tab = page.locator("a[mat-tab-link]:has-text('Invoicing')").first
    if not tab.count():
        return None
    tab.click(force=True)
    page.wait_for_timeout(6000)

    out = {}
    for sec in SECTIONS:
        loc = page.locator(f"*:text-is('{sec}')").first
        if not loc.count():
            continue
        try:
            loc.click(force=True)
            page.wait_for_timeout(4000)
        except Exception:
            continue
        info = page.evaluate(
            """() => {
              const trig = [...document.querySelectorAll('button')].find(
                b => (b.querySelector('mat-icon')||{}).textContent
                       ?.trim() === 'switch_access_shortcut_add');
              const rows = [...document.querySelectorAll('tr')]
                .map(tr => [...tr.querySelectorAll('td')]
                     .map(c => (c.innerText||'').trim()).filter(Boolean))
                .filter(r => r.length >= 3);
              return {trigger: !!trig, dataRows: rows.length, sample: rows.slice(0,3)};
            }"""
        )
        out[sec] = info
    return out


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        pr = api(page, "/api/projects")
        cands = [x for x in (pr["json"] or [])
                 if x.get("state") in ("active", "postProcessing", "prepared")]
        print(f"scanning {len(cands)} candidate projects\n")

        for proj in cands[:10]:
            res = scan(page, proj["_id"])
            if not res:
                continue
            hot = {k: v for k, v in res.items() if v["trigger"] and v["dataRows"]}
            flag = "  <<< USABLE" if hot else ""
            print(f"{str(proj.get('number')):10s} {str(proj.get('name'))[:32]:32s}{flag}")
            for sec, v in res.items():
                print(f"     {sec:18s} trigger={v['trigger']!s:5s} "
                      f"rows={v['dataRows']}")
            if hot:
                print("     sample:", list(hot.values())[0]["sample"][:2])
                print("     PID:", proj["_id"])
                break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
