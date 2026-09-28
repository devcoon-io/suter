"""ZZ TEST OFFBYONE — second-condition "Days" repro on the Invoicing > Rental Equipment screen.

usage: zz_offbyone_experiment.py <projectId> <tag> <asOfDate dd.mm.yyyy> <asOfIso> [autocreate] [days,days,...]

For each entered day count N it:
  opens "Equipment zuordnen" (Associating equipments), picks the delivered device, sets both
  the Condition and the Second Condition to "Warmluftschlauch, Stk. à 10 Meter" (2.00/day, 10%
  discount), types N into "Tage", saves, then reads the resulting Rental Equipment row from the
  UI table AND from GET /api/billingEquipment.
The line is removed again at the end.
"""
import sys, json, re
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from tests.pricelist_selection import _pricelist_helpers as H

BASE = "https://st.sutertechnologies.com"
ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/rental_offbyone")
ART.mkdir(parents=True, exist_ok=True)

PID = sys.argv[1]
TAG = sys.argv[2]
ASOF_UI = sys.argv[3]
ASOF_ISO = sys.argv[4]
AUTOCREATE = len(sys.argv) > 5 and sys.argv[5] == "autocreate"
DAY_LIST = [int(x) for x in (sys.argv[6].split(",") if len(sys.argv) > 6 else ["1", "10", "100"])]
COND = "Warmluftschlauch"

API = """async ([path])=>{
  const tok=localStorage.getItem('token-staging');
  const h=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
  const r=await fetch('/api'+path,{credentials:'include',headers:h});
  const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,300)};}
}"""

READ_TABLE = r"""()=>{
  const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
  const tables=[...document.querySelectorAll('table[mat-table]')].filter(vis);
  const out=[];
  for(const t of tables){
    const heads=[...t.querySelectorAll('th')].map(h=>(h.innerText||'').trim());
    const rows=[...t.querySelectorAll('tbody tr')].map(r=>
      [...r.querySelectorAll('td')].map(c=>(c.innerText||'').replace(/\s+/g,' ').trim()));
    out.push({heads,rows});
  }
  return out;}"""

RESULTS = []


def shot(pg, name):
    pg.screenshot(path=str(ART / f"{name}.jpeg"), type="jpeg", quality=65)
    return f"{name}.jpeg"


def open_equipment_screen(pg):
    pg.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded", timeout=40000)
    pg.wait_for_timeout(6000)
    tab = pg.locator('a[mat-tab-link]:has-text("Fakturierung")').first
    tab.wait_for(state="visible", timeout=20000)
    tab.click()
    pg.wait_for_timeout(4500)
    side = pg.locator('button[mat-list-item]:has-text("Mietequipment")').first
    side.wait_for(state="visible", timeout=15000)
    side.click()
    pg.wait_for_timeout(4500)


def set_asof(pg):
    inp = pg.locator('mat-toolbar input[matinput]').first
    inp.wait_for(state="visible", timeout=15000)
    inp.click(click_count=3)
    pg.wait_for_timeout(300)
    inp.fill(ASOF_UI)
    pg.wait_for_timeout(500)
    pg.keyboard.press("Tab")
    pg.wait_for_timeout(5000)


def confirm_dialog(pg):
    for t in ("Ok", "ok", "OK", "Ja", "Yes", "Bestätigen"):
        btn = pg.locator(f'mat-dialog-container button:has-text("{t}")').first
        if btn.count() and btn.is_visible():
            btn.click()
            pg.wait_for_timeout(3500)
            return True
    return False


def open_add_dialog(pg):
    btn = pg.locator('mat-toolbar button[color="primary"]:has(mat-icon:text-is("add"))').first
    if not btn.count():
        btn = pg.locator('mat-toolbar button:has(mat-icon:text-is("add"))').first
    btn.wait_for(state="visible", timeout=15000)
    btn.click()
    pg.wait_for_timeout(3500)
    return pg.locator('mat-dialog-container:has-text("Equipment zuordnen")').count() > 0


def open_edit_dialog(pg):
    """Re-open the line that carries a second condition (its description cell is clickable)."""
    cell = pg.locator('td.cursor-pointer:has-text("Warmluftschlauch")').last
    cell.wait_for(state="visible", timeout=15000)
    cell.click()
    pg.wait_for_timeout(3500)
    return pg.locator('mat-dialog-container:has-text("Equipment zuordnen")').count() > 0


def pick_select(pg, fc, want=None, index=0, multiple=False):
    sel = pg.locator(f'mat-select[formcontrolname="{fc}"]').first
    sel.wait_for(state="visible", timeout=10000)
    sel.click()
    pg.wait_for_timeout(1500)
    opts = pg.locator('mat-option')
    texts = opts.all_inner_texts()
    target = index
    if want:
        for i, t in enumerate(texts):
            if want.lower() in t.lower():
                target = i
                break
    opts.nth(target).click()
    pg.wait_for_timeout(1200)
    if multiple:
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(1000)
    return texts


def fill_dialog(pg, n, first_time):
    if first_time:
        dev_texts = pick_select(pg, "devices", index=0, multiple=True)
        print("   device options:", [t.strip() for t in dev_texts])
        cond_texts = pick_select(pg, "equipment", want=COND)
        print("   condition options:", [t.strip()[:45] for t in cond_texts])
        cb = pg.locator('mat-checkbox:has-text("Zweiter Zustand") input[type="checkbox"]').first
        cb.wait_for(state="visible", timeout=8000)
        if cb.get_attribute("aria-checked") != "true":
            cb.click(force=True)
            pg.wait_for_timeout(1500)
        pick_select(pg, "equipmentSecond", want=COND)
    days = pg.locator('input[formcontrolname="days"]').first
    days.wait_for(state="visible", timeout=8000)
    days.click(click_count=3)
    pg.wait_for_timeout(300)
    days.fill(str(n))
    pg.wait_for_timeout(800)


def save_dialog(pg):
    sv = pg.locator('mat-dialog-container button:has-text("Sichern")').first
    sv.wait_for(state="visible", timeout=8000)
    sv.click()
    pg.wait_for_timeout(6000)


def read_api(pg):
    r = pg.evaluate(API, [f"/billingEquipment?id={PID}&date={ASOF_ISO}"])
    j = r.get("json") or {}
    lines = []
    for e in j.get("equipmentForInvoice") or []:
        eq = e.get("equipment") or {}
        es = e.get("equipmentSecond")
        lines.append({
            "unit": eq.get("unit"), "price": eq.get("price"), "discount": eq.get("discount"),
            "qty": e.get("qty"), "days": e.get("days"), "total": e.get("total"),
            "second": ({"days": es.get("days"), "price": es.get("price"),
                        "discount": es.get("discount")} if es else None),
            "devices": [{"serial": d.get("serial"), "days": d.get("days"),
                         "start": str(d.get("startDate"))[:10], "end": str(d.get("endDate"))[:10]}
                        for d in e.get("devices") or []],
        })
    return {"status": r.get("status"), "lines": lines}


with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--window-size=1920,1080"])
    c = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = c.new_page()
    H.login(pg, EMAIL, PASSWORD, LOGIN_URL)
    H.select_tenant(pg, "SET")
    open_equipment_screen(pg)
    set_asof(pg)
    shot(pg, f"{TAG}-10-equipment-screen")

    if AUTOCREATE:
        ac = pg.locator('button.auto-create').first
        ac.click()
        pg.wait_for_timeout(2000)
        confirm_dialog(pg)
        pg.wait_for_timeout(4000)
        set_asof(pg)
        shot(pg, f"{TAG}-11-after-autocreate")

    first = True
    for n in DAY_LIST:
        print(f"-- entered days = {n}")
        ok = open_add_dialog(pg) if first else open_edit_dialog(pg)
        print("   dialog open:", ok)
        fill_dialog(pg, n, first)
        shot(pg, f"{TAG}-20-dialog-days-{n}")
        save_dialog(pg)
        pg.wait_for_timeout(2000)
        shot(pg, f"{TAG}-21-table-days-{n}")
        tbl = pg.evaluate(READ_TABLE)
        api = read_api(pg)
        mine = [l for l in api["lines"] if l["second"]]
        print("   api line:", json.dumps(mine, default=str))
        RESULTS.append({"entered": n, "api": mine, "apiStatus": api["status"], "table": tbl})
        first = False

    # cleanup: remove the line again
    try:
        if open_edit_dialog(pg):
            rm = pg.locator('mat-dialog-container button:has-text("Löschen")').first
            if rm.count():
                rm.click()
                pg.wait_for_timeout(1500)
                confirm_dialog(pg)
                pg.wait_for_timeout(4000)
                shot(pg, f"{TAG}-30-after-remove")
                print("removed test line")
    except Exception as exc:
        print("cleanup failed:", exc)

    (ART / f"{TAG}-results.json").write_text(json.dumps(RESULTS, indent=1, default=str))
    print("\n=== SUMMARY", TAG, "===")
    for r in RESULTS:
        for l in r["api"]:
            eff = (l["price"] or 0) * (100 - (l["discount"] or 0)) / 100
            implied = (l["total"] / eff) if eff else None
            print(f" entered={r['entered']:>4}  lineDays={l['days']:>6}  secondDays={l['second']['days']!r:>6} "
                  f" price={l['price']} disc={l['discount']}  total={l['total']}  impliedUnits={implied}")
    b.close()
