"""SILO-2237 part 5: does WZ 2000's missing energy config actually matter?

The client builds an offer's positions from the sub-template's "statics":
    if (a[O] && a[O].group && (O === 'silo' || a[O].priceList))  -> add position
    else  -> collect into a warning set
        console.warn("templateEquipments: missing/archived group or price list for", ...)

A static only matters if it is REQUESTED for that device. So the question is not
"is energy unset" but "does this sub-template request an energy static". This
compares the full static configuration of WZ 1300 (fixed) against WZ 2000
(unset) and WZ 40 (also unset but reported working in the ticket).

Read-only.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

WATCH = ("WZ 40", "WZ 600", "WZ 1000", "WZ 1300", "WZ 2000")

FIELDS = ["heater", "heaterDiscount", "siloConnect", "silo", "tube", "montage",
          "transport", "transportTax", "energy", "montageSale", "montageSale2",
          "transportSale", "installationPermit", "fillLevelMonitoring"]


def nm(v):
    if isinstance(v, dict):
        n = v.get("name")
        if isinstance(n, dict):
            return n.get("en") or n.get("de")
        return n
    return v


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        units = api(page, "/api/costUnits")["json"] or []
        for u in units:
            if ((u.get("name") or {}).get("en") or "") != "Hot Water":
                continue
            for t in u.get("templates") or []:
                if "Universal" not in ((t.get("name") or {}).get("en") or ""):
                    continue
                for s in t.get("subTemplates") or []:
                    dev = str(nm((s.get("heater") or {}).get("group")) or "")
                    if dev not in WATCH:
                        continue
                    print(f"\n===== {dev} (subTemplate {s.get('_id')}) =====")
                    print("   energyType flag :", s.get("energyType"))
                    print("   energySource    :", nm(s.get("energySource")))
                    for f in FIELDS:
                        e = s.get(f)
                        if not isinstance(e, dict):
                            continue
                        g, pl = e.get("group"), e.get("priceList")
                        if not g and not pl:
                            continue
                        g_arch = g.get("archived") if isinstance(g, dict) else None
                        p_arch = pl.get("archived") if isinstance(pl, dict) else None
                        ok = bool(g) and (f == "silo" or bool(pl))
                        flag = "" if ok else "   <-- WOULD WARN"
                        print(f"   {f:20s} group={'Y' if g else 'N'}"
                              f"{'(arch)' if g_arch else '':6s} "
                              f"priceList={'Y' if pl else 'N'}"
                              f"{'(arch)' if p_arch else '':6s}{flag}")
                    # what the offer builder would drop
                    dropped = [f for f in FIELDS
                               if isinstance(s.get(f), dict)
                               and (s[f].get("group") or s[f].get("priceList"))
                               and not (s[f].get("group")
                                        and (f == "silo" or s[f].get("priceList")))]
                    print("   -> statics dropped:", dropped or "none")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
