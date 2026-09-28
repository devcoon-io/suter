"""SILO-2254 detail dump: what the flagged slots actually contain on HKU.

Reaching the else-branch means template[slot] is truthy (the equipments array is
built with `i.tube && {...}`), so the only question is whether group and
priceList are BOTH missing (slot object present but empty -> the false error the
ticket is about) or EXACTLY ONE is missing (genuinely half-configured -> the
error is correct and must survive).

Also prints the heater group / device name per sub-template so the browser run
can pick the right rows in the UI.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

OUT = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2254")
OUT.mkdir(parents=True, exist_ok=True)

SLOT_KEYS = ["heater", "siloConnect", "silo", "tube", "montage", "transport",
             "transportTax", "montageSale", "montageSale2", "transportSale",
             "energy", "installationPermit", "fillLevelMonitoring"]


def nm(v, lang="en"):
    if isinstance(v, dict):
        return v.get(lang) or v.get("de") or json.dumps(v, ensure_ascii=False)
    return v


def norm(v):
    return v.get("_id") if isinstance(v, dict) else v


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True)
        try:
            login(page, "super_user")
            switch_tenant(page, "HKU")
            cus = api(page, "/api/costUnits").get("json") or []

            report = []
            for cu in cus:
                for t in cu.get("templates", []) or []:
                    for sub in t.get("subTemplates", []) or []:
                        heater = sub.get("heater") or {}
                        hg = heater.get("group") if isinstance(heater, dict) else None
                        device = nm(hg.get("name")) if isinstance(hg, dict) else None
                        slots = {}
                        for k in SLOT_KEYS:
                            v = sub.get(k)
                            if not v:
                                continue
                            g = norm(v.get("group")) if isinstance(v, dict) else None
                            pl = norm(v.get("priceList")) if isinstance(v, dict) else None
                            state = ("both" if g and pl else
                                     "group_only" if g else
                                     "pricelist_only" if pl else "EMPTY")
                            slots[k] = {
                                "state": state,
                                "keys": sorted(v.keys()) if isinstance(v, dict) else str(type(v)),
                            }
                        report.append({
                            "costUnit": nm(cu.get("name")),
                            "accountingNumber": cu.get("accountingNumber"),
                            "template": nm(t.get("name")),
                            "device": device,
                            "subTemplateId": sub.get("_id"),
                            "slots": slots,
                        })

            (OUT / "hku_slot_detail.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False))

            print("=" * 100)
            print("EMPTY slots (the false-positive class SILO-2254 fixes)")
            print("=" * 100)
            for r in report:
                empt = [k for k, v in r["slots"].items() if v["state"] == "EMPTY"]
                if empt:
                    print(f"  {r['costUnit']:<12} | {str(r['template']):<24} | "
                          f"{str(r['device']):<22} | EMPTY: {empt}")
                    for k in empt:
                        print(f"        {k}.keys = {r['slots'][k]['keys']}")

            print()
            print("=" * 100)
            print("HALF-CONFIGURED slots (error must STILL appear)")
            print("=" * 100)
            for r in report:
                half = [(k, v["state"]) for k, v in r["slots"].items()
                        if v["state"] in ("group_only", "pricelist_only")]
                if half:
                    print(f"  {r['costUnit']:<12} | {str(r['template']):<24} | "
                          f"{str(r['device']):<22} | {half}")
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
