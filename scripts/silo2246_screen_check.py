"""SILO-2246 refutation check: the ticket says 'only in the PDFs'.

So the on-screen proposal figures on a EUR tenant must still render in the old
Swiss style, because SILO-2246 deliberately left NumberSeparatorPipe untouched.
If the screen ALSO changed, the change is wider than the ticket asked for and
the verdict is PARTIAL, not PASS.
"""
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246"

SWISS = re.compile(r"\d{1,3}(?:['’]\d{3})+\.\d{2}")
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        for tenant in ("SUD", "SET"):
            switch_tenant(page, tenant)
            pr = api(page, "/api/projects")
            projects = sorted((pr["json"] or []),
                              key=lambda x: 0 if x.get("state") == "offered" else 1)
            if not projects:
                continue
            proj = projects[0]
            page.goto(f"{BASE}/projects/kanbanBoard/{proj['_id']}?navItem=proposal",
                      wait_until="domcontentloaded")
            page.wait_for_timeout(8000)

            body = page.evaluate("() => document.body.innerText")
            swiss = SWISS.findall(body)
            german = GERMAN.findall(body)
            print(f"\n=== {tenant} ON-SCREEN proposal")
            print(f"   swiss-style on screen : {len(swiss)} {swiss[:6]}")
            print(f"   german-style on screen: {len(german)} {german[:6]}")
            page.screenshot(path=str(OUT / f"screen_{tenant}.jpeg"),
                            quality=60, type="jpeg")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
