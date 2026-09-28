"""SILO-2246 "Money only": PROVE the non-money defect on a live screen.

HKU heater 6a86625473c72c643ad6bc0e has an `operationHours` field. No EUR tenant
currently holds a 4-digit hours value, so the thousands separator never shows and
the defect is invisible on existing data. Create the condition, read the screen,
put it back.

Prediction from the deployed pipe (no money flag in transform(e,n,...i)):
    operationHours 1234.5  ->  EUR renders 1.234,50   (German, wrong per 48289)
                               CHF renders 1'234.50   (Swiss)

Writes to staging and reverts.
"""
import json
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2246_retest"
OUT.mkdir(parents=True, exist_ok=True)

HID = "6a86625473c72c643ad6bc0e"
SWISS = re.compile(r"\d{1,3}(?:'\d{3})+\.\d{2}")
GERMAN = re.compile(r"\d{1,3}(?:\.\d{3})+,\d{2}")


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        r = api(page, f"/api/heater?id={HID}")
        h = r["json"]
        if isinstance(h, list):
            h = h[0] if h else {}
        original = h.get("operationHours")
        print(f"heater {HID}: operationHours = {original!r}")

        h["operationHours"] = 1234.5
        up = api(page, "/api/heater", "PUT", h)
        print("PUT /api/heater ->", up["status"])

        try:
            page.goto("about:blank", wait_until="domcontentloaded")
            page.wait_for_timeout(1000)
            page.goto(f"{BASE}/devices/heaters", wait_until="domcontentloaded",
                      timeout=40000)
            page.wait_for_timeout(9000)
            txt = page.evaluate("() => document.body.innerText")
            sw, de = SWISS.findall(txt), GERMAN.findall(txt)
            print(f"\nHKU (EUR) heater list:")
            print(f"   Swiss  1'234.50 style : {sw[:6]}")
            print(f"   German 1.234,50 style : {de[:6]}")
            print(f"   contains '1.234,50': {'1.234,50' in txt}")
            print(f"   contains \"1'234.50\": {chr(39).join(['1','234.50']) in txt}")
            page.screenshot(path=str(OUT / "nonmoney_HKU_hours.jpeg"),
                            quality=75, type="jpeg", full_page=True)

            # detail view too
            page.goto(f"{BASE}/devices/heater/{HID}",
                      wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(8000)
            t2 = page.evaluate("() => document.body.innerText")
            print(f"\n   detail view German: {GERMAN.findall(t2)[:6]}")
            print(f"   detail view Swiss : {SWISS.findall(t2)[:6]}")
            page.screenshot(path=str(OUT / "nonmoney_HKU_hours_detail.jpeg"),
                            quality=75, type="jpeg", full_page=True)
        finally:
            h["operationHours"] = original
            rev = api(page, "/api/heater", "PUT", h)
            print("\nrestored operationHours ->", rev["status"])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
