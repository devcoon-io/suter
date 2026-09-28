"""SILO-2246 recon 2: find a project with a proposal on each EUR/CHF tenant,
and confirm how each tenant's currency normalises."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

TENANTS = ("SUD", "HKU", "EBR", "E4R", "SET")


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in TENANTS:
            switch_tenant(page, tenant)
            comp = api(page, "/api/company")
            c = comp["json"]
            c = c[0] if isinstance(c, list) else c
            cur = c.get("currency") if c else None

            pr = api(page, "/api/projects")
            projects = pr["json"] if isinstance(pr["json"], list) else []

            with_prop = [x for x in projects if x.get("proposal")]
            print(f"\n=== {tenant} === currency={cur!r} projects={len(projects)} "
                  f"with_proposal={len(with_prop)}")
            for x in with_prop[:4]:
                print(f"    {x.get('number')} | {str(x.get('name'))[:40]:40s} "
                      f"| state={x.get('state')} | _id={x.get('_id')}")
            if not with_prop and projects:
                x = projects[0]
                print(f"    (no proposal) first: {x.get('number')} "
                      f"{str(x.get('name'))[:40]} state={x.get('state')} _id={x.get('_id')}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
