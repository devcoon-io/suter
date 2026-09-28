"""SILO-2242: capture the API routes the invoicing/billing screen actually uses."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)

calls = []


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        pr = api(page, "/api/projects")
        projects = [x for x in (pr["json"] or []) if x.get("state") == "active"]
        proj = projects[0]
        print("project:", proj.get("number"), str(proj.get("name"))[:45], proj["_id"])

        page.on("request", lambda r: calls.append((r.method, r.url.split("/api/")[-1]))
                if "/api/" in r.url else None)

        for nav in ("invoicing", "billingDashboard"):
            calls.clear()
            page.goto(f"{BASE}/projects/kanbanBoard/{proj['_id']}?navItem={nav}",
                      wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(9000)
            print(f"\n=== navItem={nav} -> {page.url}")
            seen = set()
            for m, u in calls:
                k = (m, u.split("?")[0])
                if k not in seen:
                    seen.add(k)
                    print(f"   {m:5s} {u[:105]}")
            page.screenshot(path=str(OUT / f"{nav}.jpeg"), quality=60, type="jpeg",
                            full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
