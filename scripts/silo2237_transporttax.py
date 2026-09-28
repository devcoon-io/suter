"""SILO-2237 follow-up: WZ 1000 logs
    templateEquipments: missing/archived group or price list for [transportTax]
yet still creates its offer. What is dropped, and does it cost money?

The offer builder adds a static only when
    a[O] && a[O].group && (O === 'silo' || a[O].priceList)
otherwise the static is collected into the warning set and SILENTLY OMITTED
from the offer. So a warned static means a position that should have been on
the offer is missing, with no user-visible error.

This inspects the transportTax entry on the WZ 1000 sub-template to see which
half is missing (unset vs archived), and whether other devices share the problem.
Read-only.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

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
        problems = []

        for u in units:
            cn = (u.get("name") or {}).get("en") or ""
            for t in u.get("templates") or []:
                tn = (t.get("name") or {}).get("en") or ""
                for s in t.get("subTemplates") or []:
                    dev = str(nm((s.get("heater") or {}).get("group")) or "?")
                    for f in FIELDS:
                        e = s.get(f)
                        if not isinstance(e, dict):
                            continue
                        g, pl = e.get("group"), e.get("priceList")
                        if not g and not pl:
                            continue          # not requested at all: fine
                        g_arch = isinstance(g, dict) and g.get("archived")
                        p_arch = isinstance(pl, dict) and pl.get("archived")
                        ok = bool(g) and (f == "silo" or bool(pl))
                        if not ok or g_arch or p_arch:
                            problems.append({
                                "costUnit": cn, "template": tn, "device": dev,
                                "field": f,
                                "group": "missing" if not g else
                                         ("ARCHIVED" if g_arch else "ok"),
                                "priceList": "missing" if not pl else
                                             ("ARCHIVED" if p_arch else "ok"),
                            })

        print(f"{len(problems)} sub-template static(s) that the offer builder "
              f"would DROP silently on HKU:\n")
        print(f"{'costUnit':11s} {'template':24s} {'device':10s} "
              f"{'field':16s} {'group':9s} priceList")
        for r in problems:
            print(f"{r['costUnit'][:11]:11s} {r['template'][:24]:24s} "
                  f"{r['device'][:10]:10s} {r['field']:16s} "
                  f"{r['group']:9s} {r['priceList']}")

        by_field = {}
        for r in problems:
            by_field.setdefault(r["field"], 0)
            by_field[r["field"]] += 1
        print("\nby field:", by_field)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
