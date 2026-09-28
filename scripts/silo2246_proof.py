"""SILO-2246 CORRECTED SCOPE: browser proof on the proposal screen, with video.

Requirement (Roman relaying Simon): German format EVERYWHERE on EUR tenants,
money and non-money alike.

Timesheets are empty on every tenant including SET, so that surface cannot show
anything. The proposal screen is better: the earlier HKU screenshot showed it
carries BOTH money columns (EUR/Unit, Amount) and a NON-money column (Days),
plus Qty. Raising a price above 1000 also raises the totals above 1000, so one
edit produces several 4-digit money figures to observe.

For non-money, the Days column holds 31 on that HKU offer. Days is piped through
numberSeparator (2 call sites), so a days value over 1000 would show the
separator. Rather than fake an absurd date range, read what the column actually
renders and report honestly what the screen can and cannot prove.

Plan, all through the browser and recorded:
  1. HKU (EUR): raise a proposal price to 4321.5, reload, screenshot the table
  2. SET (CHF): same, as the control
  3. restore both

Writes to staging and reverts.
"""
import json
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
VID = OUT / "video"

SWISS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")

TARGETS = {"HKU": "6a7b04f285fd8f0dc2d6448f", "SET": None}


def shot(page, name):
    p = OUT / f"{name}.jpeg"
    page.screenshot(path=str(p), quality=78, type="jpeg", full_page=True)
    print(f"      [shot] {p.name}")


def find_prices(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "price" and isinstance(v, (int, float)):
                yield node, k, v, path
            else:
                yield from find_prices(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from find_prices(v, f"{path}[{i}]")


def run(page, tenant, pid):
    switch_tenant(page, tenant)
    if pid is None:
        projects = api(page, "/api/projects?limit=40")["json"] or []
        if isinstance(projects, dict):
            projects = projects.get("data") or projects.get("projects") or []
        for pr in projects[:25]:
            props = api(page, f"/api/proposalsByProject?id={pr['_id']}")["json"] or []
            if props and list(find_prices(props[0])):
                pid = pr["_id"]
                break
    props = api(page, f"/api/proposalsByProject?id={pid}")["json"] or []
    prop = props[0]
    holder, key, original, path = list(find_prices(prop))[0]

    print(f"\n=== {tenant}: project {pid}")
    print(f"    {path}.{key}: {original} -> 4321.5")
    holder[key] = 4321.5
    print("    PUT ->", api(page, "/api/proposal", "PUT", prop)["status"])

    try:
        page.goto("about:blank", wait_until="domcontentloaded")
        page.wait_for_timeout(1000)
        page.goto(f"{BASE}/projects/kanbanBoard/{pid}?navItem=proposal",
                  wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(10000)
        txt = page.evaluate("() => document.body.innerText")
        print(f"    url    : {page.url}")
        print(f"    german : {GERMAN.findall(txt)[:8]}")
        print(f"    swiss  : {SWISS.findall(txt)[:8]}")
        shot(page, f"proposal_{tenant}_4321")
    finally:
        holder[key] = original
        print("    restored ->", api(page, "/api/proposal", "PUT", prop)["status"])


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=90)
        try:
            login(page)
            for tenant, pid in TARGETS.items():
                run(page, tenant, pid)
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2246_proposal_proof.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
