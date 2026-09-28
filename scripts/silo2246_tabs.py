"""SILO-2246 under the CORRECTED scope: non-money numbers MUST convert too.

Roman 2026-09-02: "we discussed this with simon, it's not money only, it
everywhere should be."

So the finding I logged as a FAIL is the requirement. It flips from defect to
acceptance criterion, and it now needs POSITIVE evidence: hours / kWh / litres
must render German on EUR tenants and Swiss on CHF tenants.

I proved this from the deployed pipe (no money flag in transform(e,n,...i)) but
never on screen, because no EUR tenant holds a 4-digit non-money value so the
thousands separator never appears.

The piped non-money fields sit near the translate keys
    heaterHoursLog.initialHours .finalHours .totalHours .kWh .totalKWh .totalDays
which is a PROJECT tab, not a /statistics route (those 404'd earlier).

Step 1 here: enumerate the real project navItems and find the surface that
renders hours and kWh.

Read-only.
"""
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"

TABS_JS = """() => {
  const out = [];
  for (const el of document.querySelectorAll('a[href*="navItem"], [routerlink]')) {
    const h = el.getAttribute('href') || '';
    const m = h.match(/navItem=([a-zA-Z]+)/);
    if (m) out.push({nav: m[1], text: (el.innerText||'').trim().slice(0,26)});
  }
  return out;
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        projects = api(page, "/api/projects?limit=40")["json"] or []
        if isinstance(projects, dict):
            projects = projects.get("data") or projects.get("projects") or []
        pid = "6a7b04f285fd8f0dc2d6448f"

        page.goto(f"{BASE}/projects/kanbanBoard/{pid}",
                  wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(9000)

        tabs = page.evaluate(TABS_JS)
        print("navItems found in links:")
        for t in tabs:
            print("   ", t)

        # also read the visible tab strip text
        strip = page.evaluate(
            """() => [...document.querySelectorAll('[role=tab], .mat-tab-label, nav a')]
                 .map(e => (e.innerText||'').trim()).filter(t => t && t.length < 30)""")
        print("\ntab strip:", strip[:24])
        page.screenshot(path=str(OUT / "hku_project_tabs.jpeg"), quality=70,
                        type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
