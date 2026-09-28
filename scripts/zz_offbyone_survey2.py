"""Scan SET active projects for equipment invoicing lines (delivered devices)."""
import sys, json
sys.path.insert(0, '/Users/romanklym/Code/Work/suter')
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

BASE = "https://st.sutertechnologies.com"
OUT = "/private/tmp/claude-501/-Users-romanklym-Code-Work-suter/1b95e965-cca2-4c52-88cf-9b251f105ee6/scratchpad"

JS_FETCH = """
async ([url]) => {
  const keys = Object.keys(localStorage);
  let tok = null;
  for (const k of keys) {
    const v = localStorage.getItem(k);
    if (v && /^[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+$/.test(v.replace(/^"|"$/g,''))) { tok = v.replace(/^"|"$/g,''); break; }
    try { const o = JSON.parse(v); if (o && typeof o.token === 'string') { tok = o.token; break; } } catch(e) {}
  }
  const r = await fetch(url, { headers: tok ? { Authorization: 'Bearer ' + tok } : {}, credentials: 'include' });
  const t = await r.text();
  return { status: r.status, body: t.slice(0, 900000) };
}
"""

def api(page, path):
    res = page.evaluate(JS_FETCH, [BASE + path])
    if res["status"] != 200:
        return {"__error": res["status"], "__body": res["body"][:200]}
    try:
        return json.loads(res["body"])
    except Exception as e:
        return {"__error": "parse " + str(e)}

def txt(d):
    if isinstance(d, dict):
        return (d.get("en") or d.get("de") or d.get("fr") or "")
    return str(d or "")

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    ctx = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = ctx.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    print("tenant:", H.select_tenant(pg, 'SET'))
    pg.wait_for_timeout(1500)

    projs = json.load(open(OUT + "/active_projects.json"))
    hits = []
    for pr in projs:
        r = api(pg, f"/api/billingEquipment?id={pr['id']}&date={'2026-08-04T12:00:00.000Z'}")
        if "__error" in r:
            print("ERR", pr["name"][:50], r["__error"])
            continue
        eq = r.get("equipmentForInvoice") or []
        il = r.get("invoicingList") or []
        tmpl = ((r.get("billingTemplate") or {}).get("equipments") or [])
        lines = []
        for e in eq:
            lines.append({
                "desc": txt((e.get("equipment") or {}).get("priceList", {}).get("invoiceText") if isinstance((e.get("equipment") or {}).get("priceList"), dict) else None) or txt(((e.get("equipment") or {}).get("group") or {}).get("invoiceText")),
                "unit": (e.get("equipment") or {}).get("unit"),
                "days": e.get("days"), "qty": e.get("qty"),
                "price": (e.get("equipment") or {}).get("price"),
                "total": e.get("total"),
                "second": bool(e.get("equipmentSecond")),
                "devices": [{"serial": d.get("serial"), "days": d.get("days")} for d in (e.get("devices") or [])],
            })
        if lines or il:
            hits.append({"name": pr["name"], "id": pr["id"], "startDate": pr["startDate"],
                         "engine": "NEW" if pr["startDate"] >= "2026-07-27" else "OLD",
                         "invoicingList": len(il), "tmplLines": len(tmpl), "lines": lines,
                         "equipTotal": r.get("totalPriceEquipment")})
    json.dump(hits, open(OUT + "/equipment_hits.json", "w"), indent=1)
    for h in hits:
        print(f"\n== {h['engine']} {h['startDate'][:10]} {h['name'][-40:]} il={h['invoicingList']} tmpl={h['tmplLines']} total={h['equipTotal']}")
        for l in h["lines"]:
            print("   ", l)
    b.close()
