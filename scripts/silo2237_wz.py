"""SILO-2237 part 2: the WZ 1000 / 1300 / 2000 offer problem on HKU.

Two things to establish:
  (a) the product-group archiving guard blocks an in-use group with 409, and
  (b) the WZ devices at/above 1000 now have a Price List and Product Group in
      the Hot Water / Universal Application sub-templates, so an offer can be
      created (Andrii comment 48248 fixed WZ 1300; Roman then asked for the
      same across WZ 2000 and the rest in comment 48252, which is the part
      nobody has confirmed).

READ ONLY except for the deliberate archive attempt, which is expected to be
refused. If it ever succeeds the script reverts immediately.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

SINGLE = ["heater", "heaterDiscount", "siloConnect", "silo", "tube", "montage",
          "transport", "transportTax", "energy", "montageSale", "montageSale2",
          "transportSale", "installationPermit", "fillLevelMonitoring"]
ARRAY = ["peripherals", "workList", "energyList"]


def ref_id(v):
    if isinstance(v, dict):
        return str(v.get("_id")) if v.get("_id") else None
    return str(v) if v else None


def name_of(v):
    if isinstance(v, dict):
        n = v.get("name")
        if isinstance(n, dict):
            return n.get("en") or n.get("de")
        return n or v.get("_id")
    return v


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        units = api(page, "/api/costUnits")["json"] or []

        # ---- (a) product group archiving guard ----
        used_grp = set()
        for u in units:
            for t in u.get("templates") or []:
                for s in t.get("subTemplates") or []:
                    for f in SINGLE:
                        e = s.get(f)
                        if isinstance(e, dict):
                            g = ref_id(e.get("group"))
                            if g:
                                used_grp.add(g)
                    for af in ARRAY:
                        for e in (s.get(af) or []):
                            if isinstance(e, dict):
                                g = ref_id(e.get("group"))
                                if g:
                                    used_grp.add(g)

        target = sorted(used_grp)[0]
        print(f"--- archiving an IN-USE product group {target} ---")
        res = api(page, "/api/equipmentGroupArchiving", "POST", {"id": target})
        print("status:", res["status"])
        if res["status"] == 409:
            us = (res["json"] or {}).get("usages") or []
            print(f"BLOCKED as required, {len(us)} usage(s)")
            for u in us[:3]:
                cn = u.get("costUnitName") or {}
                tn = u.get("templateName") or {}
                print(f"   {cn.get('en')} / {tn.get('en')} ({u.get('field')})")
        elif res["status"] == 200:
            print("*** NOT BLOCKED - archived. Reverting. ***")
            g = api(page, f"/api/equipmentGroup?id={target}")["json"]
            g = g[0] if isinstance(g, list) else g
            rev = api(page, "/api/equipmentGroup", "PUT", {**(g or {}), "archived": False})
            print("revert:", rev["status"])

        # ---- (b) WZ sub-templates on Hot Water / Universal Application ----
        print("\n--- WZ devices in Hot Water / Universal Application (HKU) ---")
        for u in units:
            cn = (u.get("name") or {})
            if (cn.get("en") or "").strip() != "Hot Water":
                continue
            for t in u.get("templates") or []:
                tn = (t.get("name") or {})
                if "Universal" not in (tn.get("en") or ""):
                    continue
                print(f"costUnit={cn.get('en')} template={tn.get('en')}")
                for s in t.get("subTemplates") or []:
                    dev = name_of((s.get("heater") or {}).get("group"))
                    if not dev or "WZ" not in str(dev):
                        continue
                    energy = s.get("energy") or {}
                    heater = s.get("heater") or {}
                    print(f"   {str(dev):10s} "
                          f"heater.group={'Y' if heater.get('group') else 'N'} "
                          f"heater.priceList={'Y' if heater.get('priceList') else 'N'} "
                          f"energy.group={'Y' if energy.get('group') else 'N'} "
                          f"energy.priceList={'Y' if energy.get('priceList') else 'N'}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
