"""SILO-2237 part 1: does archiving a price list / product group that is still
used in a cost-unit sub-template get BLOCKED with 409 + a usages list?

Supposed to be (Roman comment 48234): a Price List or Product Group cannot be
archived while any sub-template still references it, and the system must show
where it is still used.

Deployed guard:
  POST /api/priceListArchiving      -> 409 {usages:[...]} when referenced
  POST /api/equipmentGroupArchiving -> 409 {usages:[...]} when referenced
  CostUnit.findTemplateUsages(refType, id) scans 14 single fields
  (heater, montage, transport, energy, ...) plus 3 array fields
  (peripherals, workList, energyList).

This probes on HKU, the tenant from the ticket. It only ever attempts to archive
a price list that IS in use, so the expected outcome is a refusal and nothing
changes. If a 200 comes back the item WAS archived, and the script immediately
un-archives it.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "HKU")

        cu = api(page, "/api/costUnits")
        units = cu["json"] or []
        print(f"costUnits: {len(units)}")

        # collect referenced priceList / group ids from sub-templates
        SINGLE = ["heater", "heaterDiscount", "siloConnect", "silo", "tube",
                  "montage", "transport", "transportTax", "energy",
                  "montageSale", "montageSale2", "transportSale",
                  "installationPermit", "fillLevelMonitoring"]
        ARRAY = ["peripherals", "workList", "energyList"]

        # Sub-templates store the price list / group as either a raw ObjectId
        # string or a fully populated object, depending on the endpoint. Take
        # the _id when it is populated, or the value itself when it is an id.
        def ref_id(value):
            if isinstance(value, dict):
                return str(value.get("_id")) if value.get("_id") else None
            return str(value) if value else None

        used_pl, used_grp, where = set(), set(), {}
        for unit in units:
            for tpl in unit.get("templates") or []:
                for sub in tpl.get("subTemplates") or []:
                    for f in SINGLE:
                        e = sub.get(f)
                        if isinstance(e, dict):
                            pid = ref_id(e.get("priceList"))
                            if pid:
                                used_pl.add(pid)
                                where.setdefault(pid, []).append(f)
                            gid = ref_id(e.get("group"))
                            if gid:
                                used_grp.add(gid)
                    for af in ARRAY:
                        for e in (sub.get(af) or []):
                            if isinstance(e, dict):
                                pid = ref_id(e.get("priceList"))
                                if pid:
                                    used_pl.add(pid)
                                    where.setdefault(pid, []).append(af)
                                gid = ref_id(e.get("group"))
                                if gid:
                                    used_grp.add(gid)

        print(f"referenced priceLists: {len(used_pl)}, groups: {len(used_grp)}")
        if not used_pl:
            print("no referenced price list found on this tenant")
            ctx.close(); browser.close(); return

        target = sorted(used_pl)[0]
        pl = api(page, f"/api/priceList?id={target}")
        pj = pl["json"]
        pj = pj[0] if isinstance(pj, list) else pj
        desc = (pj or {}).get("description") or {}
        print(f"\ntarget priceList {target}")
        print(f"   name    : {desc.get('en') or desc.get('de')}")
        print(f"   archived: {(pj or {}).get('archived')}")
        print(f"   used in fields: {sorted(set(where.get(target, [])))}")

        print("\n--- attempting to archive an IN-USE price list ---")
        res = api(page, "/api/priceListArchiving", "POST", {"id": target})
        print("status:", res["status"])
        body = res["json"] if res["json"] is not None else res["text"]
        print("body  :", json.dumps(body)[:600] if body else body)

        if res["status"] == 409:
            usages = (res["json"] or {}).get("usages") or []
            print(f"\nBLOCKED as required. {len(usages)} usage(s) reported:")
            for u in usages[:6]:
                print(f"   {u.get('costUnitName')} / {u.get('templateName')} / "
                      f"{u.get('deviceName')} ({u.get('field')})")
        elif res["status"] == 200:
            print("\n*** NOT BLOCKED: it archived. Reverting now. ***")
            rev = api(page, "/api/priceList", "PUT",
                      {**(pj or {}), "archived": False})
            print("revert status:", rev["status"])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
