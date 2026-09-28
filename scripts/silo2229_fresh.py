"""SILO-2229 verification: create a project AFTER the deploy and check its
OwnCloud folders.

Andrii's comment 48276: the new folders are only created for freshly created
projects, never backfilled onto existing ones. The SILO-2229 merge landed on
staging-new at 2026-09-01 10:29 UTC, and every project already on staging
predates that, so none of them can prove or disprove the change. This creates
one new project and reads its folder list.

Expected folders after the change (api/app/lib/ownCloud.js on staging-new):
  Acquisition, Order, Photo, DeliveryNotes, Plans, Reports, Invoices, SEPA,
  DeregistrationReturn, ServiceComplaints, Orders

Note the pre-existing 'Order' (singular) now sits beside the new 'Orders'
(plural). Worth flagging as a usability risk, it is not a bug in itself.
"""
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "docs" / "artifacts" / "silo2046_retest"))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2229"
OUT.mkdir(parents=True, exist_ok=True)

WANT_NEW = {
    "DeregistrationReturn": ["deregistration", "abmeldung", "rückholung", "ruckholung"],
    "ServiceComplaints": ["service", "reklamation", "complaint"],
    "Orders": ["orders", "bestellungen"],
}


def read_folders(page, pid):
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=ownCloud",
              wait_until="domcontentloaded", timeout=40000)
    page.wait_for_timeout(9000)
    # The folder list is a flat set of rows in the left panel. Reading the
    # mat-icon's closest row returns empty text in this build, so take the
    # panel's own innerText and filter out the chrome instead.
    names = page.evaluate(
        """() => {
          const panels = [...document.querySelectorAll('div')]
            .filter(d => (d.innerText || '').includes('Acquisition')
                      && (d.innerText || '').length < 600);
          if (!panels.length) return [];
          const smallest = panels[panels.length - 1];
          return (smallest.innerText || '')
            .split('\\n')
            .map(s => s.trim())
            .filter(s => s && !['folder', 'folder_open', 'search'].includes(s));
        }"""
    )
    return names


def main():
    from _new_lib import create_project  # proven creation flow from SILO-2046

    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True)
        login(page)
        switch_tenant(page, "SET")

        before = {x["_id"] for x in (api(page, "/api/projects")["json"] or [])}
        ts = datetime.now(UTC).strftime("%d%m_%H%M")
        name = create_project(page, f"QA2229_{ts}")
        print("created:", name)

        after = api(page, "/api/projects")["json"] or []
        new = [x for x in after if x["_id"] not in before]
        if not new:
            print("could not identify the new project")
            ctx.close(); browser.close(); return
        proj = new[0]
        print("new project:", proj.get("number"), proj.get("name"),
              "created", proj.get("createdAt"), proj["_id"])

        folders = read_folders(page, proj["_id"])
        print("\nFOLDERS ON THE NEW PROJECT:")
        for f in folders:
            print("   -", f)

        print("\nSILO-2229 requirement check:")
        blob = " | ".join(folders).lower()
        for canonical, aliases in WANT_NEW.items():
            hit = [a for a in aliases if a in blob]
            print(f"   {canonical:22s} present={bool(hit)}  matched={hit}")

        page.screenshot(path=str(OUT / "new_project_owncloud.jpeg"),
                        quality=65, type="jpeg", full_page=True)
        print("\nscreenshot ->", OUT / "new_project_owncloud.jpeg")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
