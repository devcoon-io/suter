"""SILO-2242: find the date at which a postProcessing project actually has
billable positions, so the manual change dialog has rows to edit.

The billing screen loads /api/billingByProject?id=<pid>&date=<date>. Staging's
postProcessing projects were created in August, so on today's date every section
reads 0.00 and the manual change dialog opens EMPTY. That is a data-selection
problem, not a defect.
"""
import json
import sys
sys.dont_write_bytecode = True
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api


def summarise(b):
    if not isinstance(b, dict):
        return None
    out = {}
    for key in ("invoicingList", "invoicingEnergy", "invoicingWork",
                "billingTemplate", "equipments", "energy", "work"):
        v = b.get(key)
        if isinstance(v, list):
            out[key] = len(v)
        elif isinstance(v, dict):
            inner = {k: (len(x) if isinstance(x, list) else x)
                     for k, x in v.items() if isinstance(x, (list, int, float))}
            out[key] = inner
    for key in ("total", "totalBilling", "accumulated"):
        if b.get(key):
            out[key] = b[key]
    return out


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        pr = api(page, "/api/projects")
        pp = [x for x in (pr["json"] or []) if x.get("state") == "postProcessing"]

        for proj in pp[:4]:
            pid = proj["_id"]
            print(f"\n===== {str(proj.get('number')):10s} "
                  f"{str(proj.get('name'))[:36]} {pid}")
            print("   startDate:", proj.get("startDate"), "endDate:", proj.get("endDate"))

            for d in ("2026-08-10", "2026-08-15", "2026-08-20", "2026-08-25",
                      "2026-08-31", "2026-09-01"):
                r = api(page, f"/api/billingByProject?id={pid}&date={d}")
                s = summarise(r["json"])
                if s:
                    interesting = {k: v for k, v in s.items()
                                   if v and v not in ({}, 0)}
                    if interesting:
                        print(f"   {d}: {json.dumps(interesting)[:220]}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
