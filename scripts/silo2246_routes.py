"""Discover the API calls the proposal screen actually makes."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

calls = []


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        pr = api(page, "/api/projects")
        proj = (pr["json"] or [])[0]
        pid = proj["_id"]
        print("project:", proj.get("number"), pid)

        page.on("request", lambda r: calls.append((r.method, r.url.split("/api/")[-1]))
                if "/api/" in r.url else None)

        page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                  wait_until="domcontentloaded")
        page.wait_for_timeout(9000)

        print("\nAPI calls on the proposal screen:")
        seen = set()
        for m, u in calls:
            k = (m, u.split("?")[0])
            if k in seen:
                continue
            seen.add(k)
            print(f"   {m:5s} {u[:110]}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
