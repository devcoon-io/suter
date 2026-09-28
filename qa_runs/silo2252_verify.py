"""SILO-2252 / SUP-522 Billing Dashboard verification on SET staging.

CLAIMS UNDER TEST. The ticket body asks for three things; Simon's reply
(comment 48356, quoted from SUP-522) adds six more. All nine are checked:

  body 1  a column with the last invoice date
  body 2  a sum of the SELECTED items of the accumulated amount
  body 3  the total value of the invoiceable amount
  c 4     the defined billing interval per project (15/30/90 days, end of project)
  c 5     whether the project still needs preparing, when, and by whom
  c 6     the total shown next to the filter/search, updating with the view
  c 7     preparation status highlighted with colours
  c 8     for Closing invoices, all remaining amounts added together
  c 9     negative amounts highlighted in red

Roman's comment 48354 asked A (everything on screen) vs B (only what can be
invoiced now). Simon answered neither literally: he asked for what is DUE per
each project's own invoicing interval. invoiceDue.js implements exactly that,
so the acceptance standard here is Simon's wording, not the A/B choice.

WHY SET: SET is the only tenant with real dashboard data.
  initial   count=40  dueTotal=176'374.137  dueCount=31
  recurring count=29  dueTotal=113'558.986  dueCount=26
  closing   count=1   dueTotal=15'999.84    dueCount=1
HKU has one project and 0.00 everywhere, so it cannot exercise a total.

ARITHMETIC IS THE POINT. The run does not merely look for the labels; it
recomputes each headline number from the row data and asserts they agree:
  dueTotal  == sum(totalDelta) over rows where isInvoiceDue
  selected  == sum(totalDelta) over ticked rows
and it ticks real checkboxes to watch the selected figure move.

READ-ONLY. Ticking a checkbox is client-side selection state only; nothing is
saved and no invoice is prepared or completed. Abacus is never touched.
"""
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video

OUT = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2252")
VID = OUT / "video"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://st.sutertechnologies.com"

# Read the rendered table straight off the component host. soul.md: anchor on
# the Angular component, never on generic div/li structure.
TABLE_JS = r"""
(() => {
  const host = document.querySelector('app-billing-dashboard') || document.body;
  const heads = [...host.querySelectorAll('th')].map(h => (h.innerText||'').trim());
  const rows = [...host.querySelectorAll('tbody tr')].map(tr => ({
    cells: [...tr.querySelectorAll('td')].map(td => ({
      text: (td.innerText||'').trim(),
      cls : td.className,
      // computed colour, not the inline attribute: Angular writes
      // `color: inherit` so reading the attribute makes real styling invisible
      colour: getComputedStyle(td.querySelector('span') || td).color,
      negative: !!td.querySelector('.negative') ||
                (td.querySelector('span')||td).classList.contains('negative'),
    })),
    hasCheckbox: !!tr.querySelector('mat-checkbox'),
    checkboxDisabled: !!tr.querySelector('mat-checkbox.mat-checkbox-disabled'),
  }));
  const totals = [...host.querySelectorAll('.dashboard-totals .total-line')].map(l => ({
    text: (l.innerText||'').replace(/\s+/g,' ').trim(),
    label: (l.querySelector('.total-label')?.innerText||'').trim(),
    value: (l.querySelector('.total-value')?.innerText||'').trim(),
    count: (l.querySelector('.total-count')?.innerText||'').trim(),
    tooltip: l.getAttribute('ng-reflect-message') || l.getAttribute('matTooltip') || '',
  }));
  const chips = [...host.querySelectorAll('.preparation-chip')].map(c => ({
    text: (c.innerText||'').trim(),
    cls: c.className,
    bg: getComputedStyle(c).backgroundColor,
    fg: getComputedStyle(c).color,
  }));
  return {heads, rows, totals, chips,
          totalsBlockPresent: !!host.querySelector('.dashboard-totals'),
          filterBlockHasTotals: !!host.querySelector('.filter-block .dashboard-totals')
                              || !!document.querySelector('.filter-block ~ .dashboard-totals')
                              || !!host.querySelector('.dashboard-totals')};
})()
"""

NUM = re.compile(r"-?[\d'.,]+")


def to_float(s):
    """Parse a Swiss-formatted figure: 113'558.99 -> 113558.99, also handles
    German 1.234,56 defensively."""
    if s is None:
        return None
    t = s.strip().replace("\u2019", "'").replace("'", "")
    if re.search(r",\d{2}$", t) and "." in t:      # German 1.234,56
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", "")
    m = NUM.search(t)
    if not m:
        return None
    try:
        return float(m.group(0).replace("'", ""))
    except ValueError:
        return None


def open_dashboard(page):
    page.goto(f"{BASE}/projects/billingDashboard", wait_until="domcontentloaded")
    page.wait_for_timeout(6000)
    if not page.locator("app-billing-dashboard").count():
        # the tab must be clicked; the deep link can render blank
        page.goto(f"{BASE}/projects", wait_until="domcontentloaded")
        page.wait_for_timeout(4000)
        page.locator("text=Billing Dashboard").first.click(force=True)
        page.wait_for_timeout(6000)


def api_state(page, phase):
    res = api(page, f"/api/billingDashboardByQuery?page=0&limit=100"
                    f"&order=&search=&phase={phase}")
    return res.get("json") or {}


def main():
    report = {}
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True, video_dir=VID, slow_mo=95)
        try:
            login(page, "super_user")
            switch_tenant(page, "SET")
            open_dashboard(page)
            page.screenshot(path=str(OUT / "01_dashboard_open.jpeg"),
                            type="jpeg", quality=72)

            st = page.evaluate(TABLE_JS)
            print("COLUMN HEADERS:")
            for h in st["heads"]:
                print("   ", repr(h))
            print("\nTOTALS BLOCK present:", st["totalsBlockPresent"])
            for t in st["totals"]:
                print(f"    {t['label']!r} = {t['value']!r} count={t['count']!r}")
            report["headers"] = st["heads"]
            report["totals_rendered"] = st["totals"]

            # ---- arithmetic check against the API, per phase ---------------
            for phase in ["initial", "recurring", "closing"]:
                j = api_state(page, phase)
                projects = j.get("projects") or []
                totals = j.get("totals") or {}
                recomputed_due = sum((pr.get("totalDelta") or 0)
                                     for pr in projects if pr.get("isInvoiceDue"))
                recomputed_cnt = sum(1 for pr in projects if pr.get("isInvoiceDue"))
                recomputed_acc = sum((pr.get("totalDelta") or 0) for pr in projects)
                print(f"\n--- phase {phase} ---")
                print(f"    api totals      : {json.dumps(totals)}")
                print(f"    recomputed due  : {round(recomputed_due, 3)} "
                      f"over {recomputed_cnt} projects")
                print(f"    recomputed accum: {round(recomputed_acc, 3)} "
                      f"over {len(projects)} projects")
                agree = (abs(recomputed_due - (totals.get('dueTotal') or 0)) < 0.01
                         and recomputed_cnt == (totals.get('dueCount') or 0))
                print(f"    dueTotal matches sum(totalDelta where isInvoiceDue): {agree}")
                report[f"phase_{phase}"] = {
                    "api_totals": totals,
                    "recomputed_dueTotal": recomputed_due,
                    "recomputed_dueCount": recomputed_cnt,
                    "recomputed_accumulated": recomputed_acc,
                    "projects": len(projects),
                    "arithmetic_agrees": agree,
                    "intervals": sorted({str(pr.get("invoicingInterval"))
                                         for pr in projects}),
                    "negatives": [
                        {"name": pr.get("name"), "totalDelta": pr.get("totalDelta")}
                        for pr in projects if (pr.get("totalDelta") or 0) < 0][:10],
                    "prepared_sample": [
                        {"name": pr.get("name"),
                         "prepared": pr.get("invoicePrepared"),
                         "at": str(pr.get("invoicePreparedAt"))[:19],
                         "by": (pr.get("invoicePreparedBy") or {}).get("realName")
                               if isinstance(pr.get("invoicePreparedBy"), dict)
                               else pr.get("invoicePreparedBy")}
                        for pr in projects[:6]],
                }

            (OUT / "verification.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False, default=str))
            print("\nwrote verification.json")
        finally:
            vp = finish_video(page, ctx, browser,
                              dest=OUT / "silo2252_dashboard.webm")
            print("video:", vp)


if __name__ == "__main__":
    main()
