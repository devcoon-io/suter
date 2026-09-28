"""SILO-2252 recon: the Billing Dashboard as deployed.

Reads the dashboard API for each invoice phase and dumps the totals block plus
the per-project fields the new columns are built from, so the browser run knows
which tenant and which phase actually have data to exercise.

The deployed client reads:
    get dueTotal()      { return this.totals?.dueTotal ?? 0 }
    get dueCount()      { return this.totals?.dueCount ?? 0 }
    get filteredCount() { return this.totals?.projectCount ?? 0 }
    get selectedTotal() { return (this.billingDashboard||[])
                                 .filter(e => e.checked)
                                 .reduce((a,n) => a + (n.totalDelta ?? 0), 0) }
so `totals` must come back from the API or every headline number is 0.
"""
import json
import sys
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

OUT = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2252")
OUT.mkdir(parents=True, exist_ok=True)

PHASES = ["initial", "recurring", "closing"]
TENANTS = ["SET", "HKU"]

FIELDS = ["name", "number", "totalDelta", "totalAbacus", "invoicingInterval",
          "lastInvoiceDate", "nextInvoiceDueDate", "isInvoiceDue",
          "invoiceDueAmount", "invoicePrepared", "invoicePreparedAt",
          "invoicePreparedBy", "onAccount"]


def main():
    summary = {}
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True)
        try:
            login(page, "super_user")
            for tenant in TENANTS:
                switch_tenant(page, tenant)
                summary[tenant] = {}
                print("=" * 90)
                print("TENANT", tenant)
                print("=" * 90)
                for phase in PHASES:
                    # The deployed client calls:
                    #   getBillingDashboardByQuery(page, limit, order, search, phase)
                    #     -> /api/billingDashboardByQuery?page=&limit=&order=&search=&phase=
                    # NOT /api/billingDashboard?invoicePhase=, which exists but is a
                    # different (unpaged) route and returns a bare array, so reading
                    # `totals` off it yields nothing and looks like a missing feature.
                    path = (f"/api/billingDashboardByQuery?page=0&limit=25"
                            f"&order=&search=&phase={phase}")
                    res = api(page, path)
                    j = res.get("json")
                    if not isinstance(j, dict):
                        print(f"  {phase:<10} status={res.get('status')} "
                              f"body={str(res.get('text'))[:160]}")
                        summary[tenant][phase] = {"status": res.get("status"),
                                                  "text": str(res.get("text"))[:400]}
                        continue

                    projects = j.get("projects") or []
                    totals = j.get("totals")
                    print(f"\n  {phase:<10} status={res.get('status')} "
                          f"count={j.get('count')} projects={len(projects)}")
                    print(f"    totals = {json.dumps(totals)}")

                    rows = []
                    for pr in projects[:8]:
                        row = {k: pr.get(k) for k in FIELDS}
                        if isinstance(row.get("invoicePreparedBy"), dict):
                            row["invoicePreparedBy"] = (
                                row["invoicePreparedBy"].get("realName")
                                or row["invoicePreparedBy"].get("username"))
                        rows.append(row)
                        print(f"      {str(row['name'])[:26]:<28} "
                              f"delta={str(row['totalDelta']):<12} "
                              f"int={str(row['invoicingInterval']):<10} "
                              f"due={str(row['isInvoiceDue']):<6} "
                              f"dueAmt={str(row['invoiceDueAmount']):<12} "
                              f"last={str(row['lastInvoiceDate'])[:10]:<12} "
                              f"prep={str(row['invoicePrepared'])}")
                    summary[tenant][phase] = {
                        "status": res.get("status"), "count": j.get("count"),
                        "totals": totals, "sample": rows,
                        "keys": sorted(projects[0].keys()) if projects else [],
                    }
            (OUT / "dashboard_api.json").write_text(
                json.dumps(summary, indent=2, ensure_ascii=False, default=str))
            print("\nwrote", OUT / "dashboard_api.json")
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
