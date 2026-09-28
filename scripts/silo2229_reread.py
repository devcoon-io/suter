"""SILO-2229 verification: the three new OwnCloud project folders.

Reads the folder list from the app-project-owncloud component on a project that
was created AFTER the SILO-2229 deploy, which is the only kind of project that
can prove anything (comment 48276: existing projects are not backfilled).
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2229"
OUT.mkdir(parents=True, exist_ok=True)

PID = "6a96bd9ffcacf6b443f04825"   # QA2229_0109_1156, created 2026-09-01T11:57:19Z

WANT = {
    "«Abmeldung / Rückholung»": "Deregistration / Return",
    "«Service / Reklamationen»": "Service / Complaints",
    "«Bestellungen»": "Orders",
}

FOLDERS_JS = """() => {
  const host = document.querySelector('app-project-owncloud');
  if (!host) return {error: 'app-project-owncloud not found', rows: []};
  const rows = (host.innerText || '')
    .split('\\n')
    .map(s => s.trim())
    .filter(s => s && !['folder', 'folder_open', 'search', 'close'].includes(s));
  return {error: null, rows};
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        proj = api(page, f"/api/project?id={PID}")["json"]
        proj = proj[0] if isinstance(proj, list) else proj
        print("project  :", proj.get("name"))
        print("createdAt:", proj.get("createdAt"))
        print("deployed :  2026-09-01T10:29:18Z (SILO-2229 merged into staging-new)")

        page.goto(f"{BASE}/projects/kanbanBoard/{PID}?navItem=ownCloud",
                  wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(10000)

        res = page.evaluate(FOLDERS_JS)
        if res["error"]:
            print("ERROR:", res["error"])
            ctx.close(); browser.close(); return

        # folder names stop where the file-detail pane starts
        rows, folders = res["rows"], []
        for r in rows:
            if r.endswith("/") or "Bytes" in r or "Drop files" in r:
                break
            folders.append(r)

        print(f"\n{len(folders)} folders on this project:")
        for f in folders:
            marker = "  <-- NEW" if f in WANT.values() else ""
            print(f"   - {f}{marker}")

        print("\nSILO-2229 requirements:")
        all_ok = True
        for label, expected in WANT.items():
            present = expected in folders
            all_ok = all_ok and present
            print(f"   {label:28s} -> {expected:24s} present={present}")
        print(f"\nALL THREE PRESENT: {all_ok}")

        order_like = [f for f in folders if f.lower().startswith("order")]
        print(f"\nOrder-like folders now coexisting: {order_like}")

        page.screenshot(path=str(OUT / "verified_new_project.jpeg"),
                        quality=65, type="jpeg", full_page=True)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
