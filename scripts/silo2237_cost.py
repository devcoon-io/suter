"""SILO-2237 follow-up: what do the silently dropped statics COST?

The offer builder omits a static whose group or price list is missing/archived,
with no user-visible error. On HKU that is 90 statics. This prices the worst
cases so the finding is arithmetic rather than adjective: for each dropped
montage/transport/heater entry, read the price list that WOULD have been used.

Read-only.
"""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

WATCH = ("montage", "transport", "heater", "siloConnect")


def nm(v):
    if isinstance(v, dict):
        n = v.get("name")
        if isinstance(n, dict):
            return n.get("en") or n.get("de")
        return n
    return v


def price_of(pl):
    if not isinstance(pl, dict):
        return None
    ppt = pl.get("pricePerTimes") or []
    if ppt and isinstance(ppt[0], dict):
        return ppt[0].get("price")
    return None


def desc_of(pl):
    if not isinstance(pl, dict):
        return None
    d = pl.get("description") or {}
    return d.get("en") or d.get("de")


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
                    dev = str(nm((s.get("heater") or {}).get("group")) or "?")
                    for f in WATCH:
                        e = s.get(f)
                        if not isinstance(e, dict):
                            continue
                        g, pl = e.get("group"), e.get("priceList")
                        if not g and not pl:
                            continue
                        g_arch = isinstance(g, dict) and g.get("archived")
                        p_arch = isinstance(pl, dict) and pl.get("archived")
                        ok = bool(g) and bool(pl)
                        if ok and not g_arch and not p_arch:
                            continue
                        rows.append((cn, tn, dev, f,
                                     "ARCHIVED" if g_arch else ("missing" if not g else "ok"),
                                     "ARCHIVED" if p_arch else ("missing" if not pl else "ok"),
                                     price_of(pl), desc_of(pl)))

        print(f"{'template':22s} {'device':10s} {'field':11s} "
              f"{'grp':9s} {'pl':9s} {'price':>9s}  would-have-billed")
        total = 0.0
        for cn, tn, dev, f, gs, ps, pr, dsc in rows:
            if pr:
                total += float(pr)
            print(f"{tn[:22]:22s} {dev[:10]:10s} {f:11s} {gs:9s} {ps:9s} "
                  f"{str(pr) if pr is not None else '-':>9s}  {str(dsc)[:38]}")

        print(f"\n{len(rows)} priced-relevant statics dropped")
        print(f"sum of their unit prices: {total:.2f} EUR")
        print("\nEach of these is a position that should appear on an offer and "
              "silently does not.")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
