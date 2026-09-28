"""SILO-2246 recon 3: locate the offer PDF trigger on a project page."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        pr = api(page, "/api/projects")
        projects = pr["json"]
        proj = next((x for x in projects if x.get("state") == "offered"), projects[0])
        pid = proj["_id"]
        print("project:", proj.get("number"), proj.get("name"), "state:", proj.get("state"))
        print("_id:", pid)

        # what does the full project record carry re: proposal?
        full = api(page, f"/api/project?id={pid}")
        print("\n/api/project status:", full["status"])
        if full["json"]:
            j = full["json"]
            j = j[0] if isinstance(j, list) else j
            keys = sorted(j.keys())
            print("has proposal key:", "proposal" in keys)
            prop = j.get("proposal")
            if prop:
                print("proposal type:", type(prop).__name__,
                      "len:" , len(prop) if hasattr(prop, "__len__") else "")

        page.goto(f"{BASE}/projects/{pid}", wait_until="domcontentloaded")
        page.wait_for_timeout(6000)
        page.screenshot(path=str(OUT / "recon-project.jpeg"), quality=60, type="jpeg",
                        full_page=True)

        # Enumerate every tab and every button that might produce a PDF
        tabs = page.locator("div.mat-tab-label, .mat-tab-label-content").all_inner_texts()
        print("\nTABS:", [t.strip() for t in tabs if t.strip()][:20])

        btns = page.evaluate(
            """() => [...document.querySelectorAll('button, a, mat-icon')]
                 .map(b => (b.innerText || b.getAttribute('svgicon') ||
                            b.getAttribute('aria-label') || '').trim())
                 .filter(t => t && t.length < 40)"""
        )
        uniq = sorted(set(btns))
        print("\nCONTROLS:", uniq[:60])
        print("\nPDF-ish:", [b for b in uniq if any(k in b.lower()
              for k in ("pdf", "print", "download", "offer", "proposal", "angebot"))])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
