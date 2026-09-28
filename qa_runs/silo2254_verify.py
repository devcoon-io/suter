"""SILO-2254 / SUP-524 browser verification on HKU staging (per-case fresh load).

WHAT THE TICKET SAYS
  On HKU, tab Angebot (/projects/offerRequest), picking a device raises
  "Für ein oder mehrere Positionen dieses Geräts fehlen Preisangaben."
  although all prices are maintained. The offer still saves.

WHAT THE DEPLOYED FIX DOES (bundle main.fe93b0748b27955d.js)
    isSlotPartiallyFilled(e){ return Boolean(e) && Boolean(e.group) !== Boolean(e.priceList) }
    ... } else this.isSlotPartiallyFilled(i[O]) && b.add(O)
  PRE-FIX the else-branch added EVERY slot failing the positive test, including
  a slot object present but completely empty (no group AND no priceList) -> the
  false error. POST-FIX only a slot with exactly one of the two set is reported.

DISCRIMINATING INPUTS, all inside Warm Air:
  Building / Air heater EK3C -> montage slot EMPTY        OLD: error  NEW: silent
  Facade   / HLF 70 (kW)     -> tube priceList, no group  OLD: error  NEW: error
  Building / S 150           -> fully configured          OLD: silent NEW: silent
  A device with no problem at all cannot tell the builds apart, and if the fix
  had simply deleted the error call then HLF 70 would be silent too. The pair is
  what makes this a verification rather than a demonstration.

TWO TRAPS THIS SCRIPT IS BUILT AROUND
  1. The subTemplate dropdown NARROWS once a device is chosen (the first run saw
     33 devices collapse to 18 air-only ones, so 'HLF 70 (kW)' read as missing
     when it was simply filtered out). Each case therefore gets its OWN page
     load and is the FIRST selection made.
  2. The error is a mat-snack-bar with no duration, so it never self-dismisses
     and would otherwise leak into the next case's verdict. A fresh load removes
     that risk entirely, and the script still asserts the bar is clear before
     selecting.

NO WRITES. Step one is filled only as far as the device selection; nothing is
saved, so nothing is persisted on staging.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, finish_video

OUT = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2254")
VID = OUT / "video"
OUT.mkdir(parents=True, exist_ok=True)

BASE = "https://st.sutertechnologies.com"

# (costUnit, usage/mainTemplate, device, expectation, why)
CASES = [
    ("Warm Air", "Building", "Air heater EK3C", "silent",
     "montage slot present but EMPTY -> the false error SUP-524 reports"),
    ("Warm Air", "Facade", "HLF 70 (kW)", "error",
     "tube has a priceList but no group -> genuinely half-configured, must NOT go silent"),
    ("Warm Air", "Building", "S 150", "silent",
     "fully configured control, silent under both builds"),
]

SNACK_JS = r"""
(() => [...document.querySelectorAll(
    'mat-snack-bar-container, .mat-mdc-snack-bar-container, snack-bar-container')]
  .map(b => ({cls: b.className,
              text: (b.innerText || '').replace(/\s+/g,' ').trim().slice(0,400)})))()
"""


def dump_options(page):
    return page.evaluate("""() => [...document.querySelectorAll('mat-option')]
        .map((o,i) => ({i, text:(o.innerText||'').trim(),
                        disabled:o.classList.contains('mat-option-disabled')}))""")


def pick_option(page, labels):
    opts = dump_options(page)
    for want in labels:
        for o in opts:
            if o["text"].strip() == want and not o["disabled"]:
                page.locator("mat-option").nth(o["i"]).click(force=True)
                return o["text"], opts
    for want in labels:
        for o in opts:
            if want.lower() in o["text"].lower() and not o["disabled"]:
                page.locator("mat-option").nth(o["i"]).click(force=True)
                return o["text"], opts
    return None, opts


def clear_backdrops(page):
    """Dismiss any lingering CDK overlay backdrop.

    soul.md: lingering CDK backdrops swallow clicks. After a mat-select closes,
    the backdrop can outlive it and intercept pointer events on the NEXT
    select, which surfaces as a 30s click timeout that looks like a missing
    control. Escape plus force=True on the click is the reliable combination.
    """
    for _ in range(3):
        if not page.locator("div.cdk-overlay-backdrop").count():
            return
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)


def run_case(page, console_msgs, cost_unit, usage, device, expect, why):
    console_msgs.clear()
    page.goto(f"{BASE}/projects/offerRequest", wait_until="domcontentloaded")
    page.wait_for_timeout(7000)

    assert not page.evaluate(SNACK_JS), "a snackbar survived the reload"

    clear_backdrops(page)
    page.locator("mat-select[formcontrolname='costUnitAbacus']").click(force=True)
    page.wait_for_timeout(1300)
    got, _ = pick_option(page, [cost_unit])
    assert got, f"cost unit {cost_unit} not selectable"
    page.wait_for_timeout(2500)

    clear_backdrops(page)
    page.locator("mat-select[formcontrolname='mainTemplate']").first.click(force=True)
    page.wait_for_timeout(1300)
    got, _ = pick_option(page, [usage])
    assert got, f"usage {usage} not selectable"
    page.wait_for_timeout(2500)

    # clear anything the usage change raised, so the verdict is about the device
    pre = page.evaluate(SNACK_JS)
    console_msgs.clear()

    clear_backdrops(page)
    sub = page.locator("mat-select[formcontrolname='subTemplate']").first
    sub.click(force=True)
    page.wait_for_timeout(1600)
    all_opts = dump_options(page)
    chosen, _ = pick_option(page, [device])
    if not chosen:
        page.keyboard.press("Escape")
        return {"device": device, "usage": usage, "status": "OPTION_NOT_FOUND",
                "options": [o["text"] for o in all_opts]}
    page.wait_for_timeout(4000)

    snacks = page.evaluate(SNACK_JS)
    errs = [s for s in snacks
            if "fehlen Preisangaben" in s["text"]
            or "missing price" in s["text"].lower()
            or "Preisangaben" in s["text"]
            or "error-snackbar" in s["cls"]]
    warns = [c for c in console_msgs
             if "missing/archived group or price list" in c["text"]]

    got_state = "error" if errs else "silent"
    slug = (device.replace(" ", "_").replace("/", "")
            .replace("(", "").replace(")", ""))
    shot = OUT / f"case_{usage}_{slug}_{got_state}.jpeg"
    page.screenshot(path=str(shot), type="jpeg", quality=72)

    return {
        "device": device, "usage": usage, "costUnit": cost_unit,
        "expected": expect, "observed": got_state,
        "pass": got_state == expect, "why": why,
        "selectText": sub.inner_text().strip(),
        "preSnackbars": pre, "snackbars": snacks, "consoleWarns": warns,
        "optionCount": len(all_opts), "screenshot": str(shot),
    }


def main():
    results, console_msgs = [], []
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True, video_dir=VID, slow_mo=95)
        page.on("console", lambda m: console_msgs.append(
            {"type": m.type, "text": m.text[:300]}))
        try:
            login(page, "super_user")
            switch_tenant(page, "HKU")
            comp = api(page, "/api/company").get("json") or {}
            print("tenant:", comp.get("shortName") or comp.get("name"),
                  "| currency:", repr(comp.get("currency")))

            for cu, usage, dev, expect, why in CASES:
                print("\n" + "-" * 78)
                print(f"CASE  {cu} / {usage} / {dev}")
                print(f"      {why}")
                r = run_case(page, console_msgs, cu, usage, dev, expect, why)
                results.append(r)
                if r.get("status") == "OPTION_NOT_FOUND":
                    print("      !! option not found. available:",
                          r["options"][:40])
                    continue
                print(f"      select reads : {r['selectText']!r}")
                print(f"      options shown: {r['optionCount']}")
                print(f"      expected     : {r['expected']}")
                print(f"      observed     : {r['observed']}  "
                      f"{'PASS' if r['pass'] else 'FAIL'}")
                for s in r["snackbars"]:
                    print(f"      snackbar     : {s['text'][:220]!r}")
                for w in r["consoleWarns"]:
                    print(f"      console.warn : {w['text'][:220]!r}")
                print(f"      screenshot   : {Path(r['screenshot']).name}")

            (OUT / "results.json").write_text(
                json.dumps(results, indent=2, ensure_ascii=False))
            print("\n" + "=" * 78)
            for r in results:
                if "pass" in r:
                    print(f"  {'PASS' if r['pass'] else 'FAIL'}  "
                          f"{r['usage']:<10} {r['device']:<20} "
                          f"expected {r['expected']:<7} got {r['observed']}")
                else:
                    print(f"  ????  {r['usage']:<10} {r['device']:<20} {r['status']}")
            print("=" * 78)
        finally:
            vp = finish_video(page, ctx, browser,
                              dest=OUT / "silo2254_verification.webm")
            print("video:", vp)


if __name__ == "__main__":
    main()
