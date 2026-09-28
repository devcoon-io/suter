"""SILO-2254 / SUP-524 probe.

Simon: on HKU, tab Angebot (/projects/offerRequest), a red error
"Für ein oder mehrere Positionen dieses Geräts fehlen Preisangaben."
appears even though all prices are maintained, and the offer still saves.

The deployed bundle (main.fe93b0748b27955d.js) adds a guard the local refs do
not have:

    isSlotPartiallyFilled(e){ return Boolean(e) && Boolean(e.group) !== Boolean(e.priceList) }
    ... else this.isSlotPartiallyFilled(i[O]) && b.add(O)

PRE-FIX the else-branch fired for EVERY slot that failed the positive test,
including slots that are simply absent from the template (group AND priceList
both undefined) -> false error. POST-FIX only a slot with exactly one of the
two set (a genuinely half-configured slot) is reported.

This script does NOT create anything. It reads the HKU cost unit templates via
the API and computes, per sub-template, which slots the OLD logic would have
flagged versus the NEW logic. That tells us which cost unit reproduces Simon's
false error, so the browser run can target it.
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

# The static slots templateEquipments builds, exactly as in the deployed bundle.
# (name, static)  -- 'energyType' maps to template key 'energy'
SLOTS = [
    ("heater", "heater"), ("siloConnect", "siloConnect"), ("silo", "silo"),
    ("tube", "tube"), ("montage", "montage"), ("transport", "transport"),
    ("transportTax", "transportTax"), ("montageSale", "montageSale"),
    ("montageSale2", "montageSale2"), ("transportSale", "transportSale"),
    ("energyType", "energy"), ("energy", "energy"),
    ("installationPermit", "installationPermit"),
    ("fillLevelMonitoring", "fillLevelMonitoring"),
]


def norm(v):
    if v is None:
        return None
    if isinstance(v, dict):
        return v.get("_id")
    return v


def analyse(sub):
    """Return (old_flagged, new_flagged) sets of template keys."""
    old, new = set(), set()
    for static, key in SLOTS:
        slot = sub.get(key)
        # the equipments array only contains an entry when template[<slot>] is truthy
        # for most statics; energyType/energy are both gated on template.energy
        gate = sub.get(key)
        if not gate:
            continue
        group = norm(gate.get("group")) if isinstance(gate, dict) else None
        pricelist = norm(gate.get("priceList")) if isinstance(gate, dict) else None
        positive = bool(gate) and bool(group) and (static == "silo" or bool(pricelist))
        if positive:
            continue
        old.add(key)  # PRE-FIX: every non-positive slot was reported
        if bool(gate) and (bool(group) != bool(pricelist)):
            new.add(key)  # POST-FIX: only half-configured slots
    return old, new


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True)
        try:
            login(page, "super_user")
            switch_tenant(page, "HKU")
            comp = api(page, "/api/company")
            print("company:", json.dumps(comp.get("json", {}), default=str)[:300])

            res = api(page, "/api/costUnits")
            cus = res.get("json") or []
            print("cost units:", len(cus), "status", res.get("status"))

            rows = []
            for cu in cus:
                for t in cu.get("templates", []) or []:
                    for sub in t.get("subTemplates", []) or []:
                        old, new = analyse(sub)
                        if old or new:
                            rows.append({
                                "costUnit": cu.get("name"),
                                "accountingNumber": cu.get("accountingNumber"),
                                "costUnitId": cu.get("_id"),
                                "template": (t.get("name") if isinstance(t.get("name"), str)
                                             else json.dumps(t.get("name"), ensure_ascii=False)),
                                "subTemplate": (sub.get("name") if isinstance(sub.get("name"), str)
                                                else json.dumps(sub.get("name"), ensure_ascii=False)),
                                "old_flagged": sorted(old),
                                "new_flagged": sorted(new),
                                "false_positive_removed": sorted(old - new),
                            })

            (OUT / "hku_slot_analysis.json").write_text(
                json.dumps(rows, indent=2, ensure_ascii=False))

            only_old = [r for r in rows if r["old_flagged"] and not r["new_flagged"]]
            both = [r for r in rows if r["new_flagged"]]
            print()
            print("sub-templates flagged by OLD logic only (false error pre-fix):", len(only_old))
            for r in only_old[:15]:
                print("  ", r["costUnit"], "|", r["template"], "|", r["subTemplate"],
                      "->", r["old_flagged"])
            print()
            print("sub-templates STILL flagged by NEW logic (genuine half-config):", len(both))
            for r in both[:15]:
                print("  ", r["costUnit"], "|", r["template"], "|", r["subTemplate"],
                      "-> new:", r["new_flagged"], " old:", r["old_flagged"])
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
