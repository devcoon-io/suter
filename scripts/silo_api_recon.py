"""Capture a genuine post-login API request header from the staging client."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant

seen = []


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)

        def on_request(req):
            if "/api/" in req.url:
                h = {k.lower(): v for k, v in req.headers.items()}
                auth = h.get("authorization")
                if auth:
                    seen.append((req.method, req.url.split("?")[0], auth[:30], len(auth)))

        page.on("request", on_request)

        login(page)
        switch_tenant(page, "SUD")
        page.wait_for_timeout(2000)

        print("token-staging raw prefix:",
              (page.evaluate("() => localStorage.getItem('token-staging')") or "")[:40])
        print("\nreal API requests carrying a non-empty Authorization header:")
        for row in seen[:8]:
            print("  ", row)
        if not seen:
            print("   NONE seen")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
