"""SILO-2246: what does a SUD/E4R proposal actually look like?"""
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
        for t in ("SUD", "E4R"):
            switch_tenant(page, t)
            projects = api(page, "/api/projects?limit=60")["json"] or []
            if isinstance(projects, dict):
                projects = projects.get("data") or projects.get("projects") or []
            print(f"\n=== {t}: {len(projects)} projects ===")
            shown = 0
            for pr in projects[:30]:
                pid = pr.get("_id")
                props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
                if not props:
                    continue
                pp = props[0]
                print(f"   project {pid} proposal {pp.get('_id')}")
                for k, v in pp.items():
                    if isinstance(v, list) and v:
                        print(f"      {k}: list[{len(v)}] "
                              f"keys={list(v[0].keys())[:9] if isinstance(v[0], dict) else v[0]}")
                    elif isinstance(v, (int, float)) and v:
                        print(f"      {k}: {v}")
                shown += 1
                if shown >= 2:
                    break
        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
