"""SILO-2082: exercise the Master Devices filter for real.

The filter control exists (formcontrolname=masterDevice, label "Master Devices")
but NO spare part group on SET declares sparePartMasterDevices, so the filter has
never been exercised. An empty dropdown is the classic false negative from
soul.md section 4: the tenant simply has no such records.

This configures one spare part group with a master equipment product group via
the API, then checks that the filter narrows the list, then restores the group.

Writes to staging and reverts.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2082"

ROWS_JS = """() => {
  const t = document.querySelector('table');
  if (!t) return {rows: []};
  return {rows: [...t.querySelectorAll('tbody tr')].map(
    tr => [...tr.querySelectorAll('td')].map(c => (c.innerText||'').trim()))};
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        groups = api(page, "/api/equipmentGroups")["json"] or []
        by_class = {}
        for g in groups:
            by_class.setdefault(g.get("class"), []).append(g)
        print("group classes:", {k: len(v) for k, v in by_class.items()})

        sp = api(page, "/api/spareParts")["json"] or []
        print(f"\nspare parts: {len(sp)}")
        for s in sp:
            eg = s.get("equipmentGroup") or {}
            print(f"   {str(s.get('description'))[:16]:16s} "
                  f"group={str((eg.get('name') or {}).get('en'))[:34]:34s} "
                  f"groupId={eg.get('_id')} "
                  f"masters={eg.get('sparePartMasterDevices')}")

        # pick the spare part group of the first spare part, and a master
        # equipment group to attach (a heater/water class group)
        target_group = (sp[0].get("equipmentGroup") or {}) if sp else {}
        gid = target_group.get("_id")
        masters = [g for g in groups
                   if g.get("class") in ("water", "air", "silo")
                   and not g.get("archived")]
        if not gid or not masters:
            print("cannot configure: missing group or master candidates")
            ctx.close(); browser.close(); return

        master = masters[0]
        mname = (master.get("name") or {}).get("en")
        print(f"\nattaching master '{mname}' ({master['_id']}) to spare part "
              f"group {(target_group.get('name') or {}).get('en')}")

        original = target_group.get("sparePartMasterDevices") or []
        body = {**target_group, "sparePartMasterDevices": [master["_id"]]}
        up = api(page, "/api/equipmentGroup", "PUT", body)
        print("PUT /api/equipmentGroup ->", up["status"])

        try:
            check = api(page, "/api/equipmentGroups")["json"] or []
            now = next((g for g in check if g.get("_id") == gid), {})
            print("stored sparePartMasterDevices:",
                  json.dumps(now.get("sparePartMasterDevices"))[:160])

            page.goto(f"{BASE}/devices/spareParts?searchInput=&pageSize=10&"
                      f"pageIndex=0&sortValue=-group&manufacturer=&"
                      f"sparePartGroup=&masterDevice={master['_id']}&"
                      f"storage=&minimumStock=",
                      wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(8000)
            filt = page.evaluate(ROWS_JS)
            print(f"\nfiltered by masterDevice={mname}: {len(filt['rows'])} row(s)")
            for r in filt["rows"][:5]:
                print("   ", r[:3])
            page.screenshot(path=str(OUT / "master_filter.jpeg"), quality=70,
                            type="jpeg", full_page=True)
        finally:
            rev = api(page, "/api/equipmentGroup", "PUT",
                      {**target_group, "sparePartMasterDevices": original})
            print("\nreverted sparePartMasterDevices ->", rev["status"])

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
