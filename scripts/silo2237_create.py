"""SILO-2237 part 6: actually CREATE an offer with WZ 2000 on HKU.

This is the ticket's headline claim: "as soon as we go higher (WZ 1000 / WZ 1300
/ WZ 2000) we cannot create the offer".

The static-configuration scan refuted my first reading. WZ 2000 has no energy
entry AT ALL (like WZ 40, which the ticket says works), rather than an energy
entry with missing references, so the offer builder drops nothing and the
"missing/archived group or price list" warning never fires. The only way to
settle it is to create the offer.

Creates a real project on staging, named QA2237_<device>_<timestamp>.
"""
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "docs" / "artifacts"
                      / "silo2046_retest"))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2237"
OUT.mkdir(parents=True, exist_ok=True)

DEVICES = ["WZ 2000", "WZ 1000"]


def main():
    from _new_lib import create_project

    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        errors = []
        page.on("console", lambda m: errors.append(m.text[:200])
                if m.type in ("error", "warning") else None)

        login(page)
        switch_tenant(page, "HKU")

        for dev in DEVICES:
            errors.clear()
            before = {x["_id"] for x in (api(page, "/api/projects")["json"] or [])}
            ts = datetime.now(UTC).strftime("%d%m_%H%M%S")
            label = f"QA2237_{dev.replace(' ', '')}_{ts}"
            print(f"\n================ {dev} ================")
            try:
                name = create_project(page, label, application="Hot Water",
                                      device_name=dev)
                print("  create_project returned:", name)
            except Exception as exc:  # noqa: BLE001
                print(f"  FAILED: {type(exc).__name__}: {str(exc)[:220]}")
                page.screenshot(path=str(OUT / f"fail_{dev.replace(' ','_')}.jpeg"),
                                quality=65, type="jpeg")
                warn = [e for e in errors if "missing" in e.lower()
                        or "templateEquipments" in e]
                print("  relevant console:", warn[:3])
                continue

            after = api(page, "/api/projects")["json"] or []
            new = [x for x in after if x["_id"] not in before]
            if new:
                proj = new[0]
                print(f"  OFFER CREATED: {proj.get('number')} "
                      f"state={proj.get('state')} id={proj['_id']}")
                props = api(page, f"/api/proposalsByProject?id={proj['_id']}")["json"]
                if isinstance(props, list) and props:
                    objs = props[0].get("objects") or []
                    eq = objs[0].get("equipments") if objs else []
                    print(f"  proposal {props[0].get('number')} with "
                          f"{len(eq or [])} equipment position(s)")
                    for e in (eq or [])[:6]:
                        print(f"     {str(e.get('static')):22s} "
                              f"price={e.get('price')} qty={e.get('qty')}")
            else:
                print("  no new project detected")

            warn = [e for e in errors if "missing" in e.lower()
                    or "templateEquipments" in e]
            print("  relevant console:", warn[:3] if warn else "none")
            page.screenshot(path=str(OUT / f"ok_{dev.replace(' ','_')}.jpeg"),
                            quality=65, type="jpeg")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
