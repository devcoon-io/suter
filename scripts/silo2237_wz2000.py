"""SILO-2237 part 3: does WZ 2000 still fail offer creation on HKU?

Finding from the sub-template scan (Hot Water / Universal Application, HKU):

    WZ 1000    heater Y/Y   energy group=Y  priceList=Y
    WZ 1300    heater Y/Y   energy group=Y  priceList=Y
    WZ 2000    heater Y/Y   energy group=N  priceList=N   <-- still unset
    WZ 40      heater Y/Y   energy group=N  priceList=N   <-- also unset

Andrii fixed WZ 1300 by hand (comment 48248) and Roman asked for the same on
WZ 2000 "and for all the other as well" (comment 48252). WZ 2000 looks like it
was missed.

Before reporting that, this checks the innocent explanation: maybe the energy
section is not required for an offer, in which case WZ 40 (also unset) would be
equally affected and the ticket's own evidence (WZ 40 works, WZ 1000+ does not)
would not line up. The bundle warns exactly on this condition:
    "templateEquipments: missing/archived group or price list for", ...

This is read-only: it inspects configuration and the client's own validation
warning, and creates no project.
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
        rows = []
        for u in units:
            cn = (u.get("name") or {}).get("en") or ""
            for t in u.get("templates") or []:
                tn = (t.get("name") or {}).get("en") or ""
                for s in t.get("subTemplates") or []:
                    dev = nm((s.get("heater") or {}).get("group"))
                    if not dev or "WZ" not in str(dev):
                        continue
                    missing = []
                    for f in SINGLE:
                        e = s.get(f)
                        if isinstance(e, dict) and (e.get("group") or e.get("priceList")):
                            if not e.get("group"):
                                missing.append(f + ".group")
                            if not e.get("priceList"):
                                missing.append(f + ".priceList")
                    # archived references are the other half of the bug
                    archived = []
                    for f in SINGLE:
                        e = s.get(f)
                        if isinstance(e, dict):
                            for key in ("group", "priceList"):
                                v = e.get(key)
                                if isinstance(v, dict) and v.get("archived"):
                                    archived.append(f"{f}.{key}")
                    rows.append((cn, tn, str(dev), s.get("_id"),
                                 sorted(set(missing)), sorted(set(archived)),
                                 bool((s.get("energy") or {}).get("group")),
                                 bool((s.get("energy") or {}).get("priceList"))))

        print(f"{'costUnit':10s} {'template':24s} {'device':9s} "
              f"{'energy.grp':10s} {'energy.pl':9s} archived-refs")
        for cn, tn, dev, sid, missing, archived, eg, ep in rows:
            if "Universal" not in tn:
                continue
            print(f"{cn[:10]:10s} {tn[:24]:24s} {dev:9s} "
                  f"{str(eg):10s} {str(ep):9s} {archived if archived else ''}")

        print("\n--- devices with NO energy group/priceList in Universal Application ---")
        bad = [r for r in rows if "Universal" in r[1] and not (r[6] and r[7])]
        for r in bad:
            print(f"   {r[2]:10s} subTemplate={r[3]}")
        print(f"\n{len(bad)} device(s) unset")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
