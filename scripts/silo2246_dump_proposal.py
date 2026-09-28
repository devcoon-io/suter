"""SILO-2246: dump a proposal's real price fields to find where large figures live."""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api


def walk(obj, prefix="", out=None, depth=0):
    """Collect every numeric leaf with its path."""
    if out is None:
        out = []
    if depth > 6:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            walk(v, f"{prefix}.{k}" if prefix else k, out, depth + 1)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:4]):
            walk(v, f"{prefix}[{i}]", out, depth + 1)
    elif isinstance(obj, (int, float)) and obj:
        out.append((prefix, obj))
    return out


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        pr = api(page, "/api/projects")
        for proj in (pr["json"] or []):
            d = api(page, f"/api/proposalsByProject?id={proj['_id']}")
            props = d["json"]
            if not isinstance(props, list) or not props:
                continue
            prop = props[0]
            print(f"\n=== project {proj.get('number')} {str(proj.get('name'))[:40]}")
            print("proposal top-level keys:", sorted(prop.keys()))
            nums = walk(prop)
            big = [(k, v) for k, v in nums if abs(v) >= 100]
            big.sort(key=lambda kv: -abs(kv[1]))
            print("numeric leaves >= 100:")
            for k, v in big[:25]:
                print(f"    {k:60s} {v}")
            break

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
