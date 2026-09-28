"""SILO-2246 recon: confirm API access and find EUR/CHF projects with offers."""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("SUD", "SET"):
            switch_tenant(page, tenant)
            print(f"\n================ {tenant} ================")
            print("url:", page.url)

            comp = api(page, "/api/company")
            if comp["status"] == 200 and comp["json"]:
                c = comp["json"]
                c = c[0] if isinstance(c, list) else c
                print("company:", {k: c.get(k) for k in
                                   ("name", "shortName", "currency", "country", "_id")})
            else:
                print("company:", comp["status"], (comp["text"] or "")[:200])

            for route in ("/api/projects", "/api/projectsList", "/api/kanbanProjects"):
                r = api(page, route)
                body = r["json"] if r["json"] is not None else r["text"]
                n = len(body) if isinstance(body, list) else "n/a"
                print(f"  {route:24s} -> {r['status']}, list_len={n}")
                if isinstance(body, list) and body:
                    print("     sample keys:", sorted(body[0].keys())[:18])
                    break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
