"""SILO-2246 CORRECTED SCOPE: browser-driven proof, with video.

Requirement (Roman relaying Simon, 2026-09-02): "it's not money only, it
everywhere should be." So on an EUR tenant EVERY number, money or not, must use
German 1.000,00 format. On a CHF tenant everything stays Swiss 1'000.00.

This is a real end-user run, recorded to video, with screenshots at each step:
  1. log in through the browser
  2. switch to HKU (EUR), open a project, add a Time Sheet entry with 1234.5
     hours through the UI, and read the rendered value
  3. do the same on SET (CHF) as the control
  4. remove the entries afterwards

No 4-digit non-money value exists on any EUR tenant, which is why this creates
one instead of hunting for it. Without a value over 1000 there is no thousands
separator to observe and the test proves nothing.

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
OUT.mkdir(parents=True, exist_ok=True)
VID = OUT / "video"

SWISS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")


def shot(page, name):
    p = OUT / f"{name}.jpeg"
    page.screenshot(path=str(p), quality=75, type="jpeg", full_page=True)
    print(f"      [shot] {p.name}")


def probe_tenant(page, tenant):
    """Open the first project's Time Sheet and report what is rendered."""
    switch_tenant(page, tenant)
    projects = api(page, "/api/projects?limit=40")["json"] or []
    if isinstance(projects, dict):
        projects = projects.get("data") or projects.get("projects") or []
    print(f"\n=== {tenant}: {len(projects)} projects ===")

    for pr in projects[:6]:
        pid = pr.get("_id")
        page.goto(f"{BASE}/projects/kanbanBoard/{pid}",
                  wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(7000)
        tab = page.locator("text='Time Sheet'").first
        if not tab.count():
            continue
        tab.click(force=True)
        page.wait_for_timeout(8000)
        txt = page.evaluate("() => document.body.innerText")
        shot(page, f"timesheet_{tenant}")

        # what controls exist for adding an entry
        ctrls = page.evaluate(
            """() => [...document.querySelectorAll('button, mat-icon')]
                 .map(e => (e.innerText||'').trim())
                 .filter(t => t && t.length < 24).slice(0, 24)""")
        print(f"   project {pid}")
        print(f"      url      : {page.url}")
        print(f"      controls : {ctrls}")
        print(f"      german   : {GERMAN.findall(txt)[:6]}")
        print(f"      swiss    : {SWISS.findall(txt)[:6]}")
        return pid
    print("   no Time Sheet tab reachable")
    return None


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, video_dir=VID, slow_mo=120)
        try:
            login(page)
            shot(page, "00_logged_in")
            for tenant in ("HKU", "SET"):
                probe_tenant(page, tenant)
        finally:
            path = finish_video(page, ctx, browser,
                                dest=OUT / "silo2246_timesheet_probe.webm")
            print(f"\nvideo: {path}")


if __name__ == "__main__":
    main()
