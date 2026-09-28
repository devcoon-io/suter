"""SILO-2082 checks 1 and 2: has the supplier migration run, and is the
Manufacturer -> Supplier rename complete?

Comment 48275 adds four undocumented changes plus a migration script
(db/scripts/2082-supplier-to-suppliers.js) that converts `manufacturer` from a
single ObjectId to an ARRAY on spareparts, equipmenttools and peripherals.

The models on staging-new now declare `manufacturer: [{...}]`. If the migration
has NOT run, existing documents still hold a scalar while the schema expects an
array, which is the silent-data-loss class: the UI reads nothing and the old
value looks deleted.

Read-only.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api


def shape(v):
    if v is None:
        return "null"
    if isinstance(v, list):
        return f"array[{len(v)}]"
    return f"SCALAR({type(v).__name__})"


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        for route, label in (("/api/spareParts", "spareParts"),
                             ("/api/equipmentTools", "equipmentTools"),
                             ("/api/peripherals", "peripherals")):
            r = api(page, route)
            items = r["json"] if isinstance(r["json"], list) else []
            print(f"\n=== {label}: status={r['status']} count={len(items)}")
            if not items:
                print("   (no data or wrong route)")
                continue
            counts = {}
            for it in items:
                counts[shape(it.get("manufacturer"))] = \
                    counts.get(shape(it.get("manufacturer")), 0) + 1
            print("   manufacturer field shapes:", counts)
            sample = items[0]
            print("   sample keys:", sorted(sample.keys())[:14])
            print("   sample manufacturer:",
                  json.dumps(sample.get("manufacturer"))[:200])
            scalars = [i for i in items
                       if i.get("manufacturer") is not None
                       and not isinstance(i.get("manufacturer"), list)]
            if scalars:
                print(f"   *** {len(scalars)} document(s) still hold a SCALAR "
                      f"manufacturer -> migration NOT run ***")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
