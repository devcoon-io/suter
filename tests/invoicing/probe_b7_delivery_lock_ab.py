"""B7 A/B probe: is a DELIVERY NOTE (Material List, state=deliveries) locked after invoicing?

Compares two FRESH post-deploy SET projects that already carry an APPROVED delivery note:
  A. unbilled  — project has NO billing, delivery isInvoiced=false
  B. invoiced  — project has one billing, delivery isInvoiced=true

For each it opens the delivery-note dialog on the Material List tab and records which
controls the UI offers (edit_calendar toggle / enabled form fields / Save).
Then it probes the server: POST /api/materialListUpdate on the INVOICED delivery note.
Read-only in the UI (dialogs are closed without saving).
"""

import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, load_role_credentials
from tests.pricelist_selection import _pricelist_helpers as H

# SUPER_USER's staging password has EXPIRED (login -> /expires), so use administrator.
EMAIL, PASSWORD = load_role_credentials("administrator")

ART = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2046")
ART.mkdir(parents=True, exist_ok=True)

CASES = [
    {"tag": "unbilled", "pid": "6a6c82271ffa1100633c3292",
     "name": "ZZ2109R11_31_07_2026_11_08_07", "ml": "6a6c88391ffa1100633d49d3"},
    {"tag": "invoiced", "pid": "6a7042da1ffa110063459b1a",
     "name": "Test_B7Del2_03_08_2026_07_27_06", "ml": "6a7043aa1ffa11006345ebad"},
]

JS_DIALOG = r"""()=>{
  const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
  const d=[...document.querySelectorAll('mat-dialog-container,.mat-mdc-dialog-container')].filter(vis).pop();
  if(!d) return {found:false};
  const title=(d.querySelector('.dialog-title,h1,h2,.mat-dialog-title')?.innerText||'').split('\n')[0].trim();
  const icons=[...d.querySelectorAll('mat-icon')].filter(vis).map(i=>(i.textContent||'').trim());
  const buttons=[...d.querySelectorAll('button')].filter(vis)
      .map(b=>({t:(b.textContent||'').replace(/\s+/g,' ').trim().slice(0,40),dis:!!b.disabled}));
  const els=[...d.querySelectorAll('input,textarea,mat-select')].filter(vis).map(el=>{
     const tag=el.tagName.toLowerCase();
     const n=el.getAttribute('formcontrolname')||el.getAttribute('name')||el.getAttribute('placeholder')||tag;
     const dis = tag==='mat-select'
        ? (el.classList.contains('mat-select-disabled')||el.classList.contains('mat-mdc-select-disabled'))
        : !!(el.disabled||el.readOnly);
     return {n,dis};});
  return {found:true,title,
          hasEditCalendar: icons.some(i=>/edit_calendar/i.test(i)),
          icons:[...new Set(icons)],
          enabledFields:els.filter(e=>!e.dis).map(e=>e.n),
          disabledFieldCount:els.filter(e=>e.dis).length,
          buttons};
}"""

API = """async ([path,method,body])=>{
  const tok=localStorage.getItem('token-staging');
  const opt={credentials:'include',method:method||'GET',
             headers:Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{})};
  if(body) opt.body=JSON.stringify(body);
  const r=await fetch('/api'+path,opt); const t=await r.text();
  try{return {status:r.status,json:JSON.parse(t)};}catch(e){return {status:r.status,text:t.slice(0,300)};}
}"""

OUT = {"cases": {}}


def shot(page, name):
    p = ART / f"b7-{name}.jpeg"
    page.screenshot(path=str(p), full_page=False, type="jpeg", quality=65)
    return str(p)


def close_dialog(page):
    try:
        page.evaluate("""()=>{const vis=el=>{const r=el.getBoundingClientRect();return r.width>0&&r.height>0;};
          const d=[...document.querySelectorAll('mat-dialog-container,.mat-mdc-dialog-container')].filter(vis).pop();
          if(!d)return;const b=[...d.querySelectorAll('button')]
            .find(b=>/close/i.test(b.getAttribute('aria-label')||'')||/^close$/i.test((b.textContent||'').trim()));
          if(b)b.click();}""")
        page.wait_for_timeout(800)
    except Exception:
        pass
    page.keyboard.press("Escape")
    page.wait_for_timeout(600)


def run():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=["--window-size=1920,1080"])
        c = b.new_context(viewport={"width": 1920, "height": 1080})
        page = c.new_page()
        try:
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            H.select_tenant(page, "SET")
            OUT["loggedInAs"] = EMAIL

            for case in CASES:
                tag = case["tag"]
                rec = {"project": case["name"], "projectId": case["pid"], "materialListId": case["ml"]}

                api_rec = page.evaluate(API, [f"/materialListLog?id={case['ml']}", "GET", None])
                mlj = api_rec.get("json") or {}
                rec["api_record"] = {k: mlj.get(k) for k in
                                     ("state", "approval", "isInvoiced", "billingDate", "date",
                                      "billable", "countToPay", "deliveryNoteNumber")}
                bills = page.evaluate(API, [f"/billings?id={case['pid']}", "GET", None]).get("json") or []
                rec["billings"] = [{"untilDate": x.get("untilDate"), "abacusIds": x.get("abacusIds")} for x in bills]

                page.goto(f"https://st.sutertechnologies.com/projects/kanbanBoard/{case['pid']}",
                          wait_until="domcontentloaded", timeout=40000)
                page.wait_for_timeout(5000)
                tab = page.locator('a[mat-tab-link]:has-text("Material List"), '
                                   'a[mat-tab-link]:has-text("Materialliste")').first
                tab.wait_for(state="visible", timeout=20000)
                tab.click()
                page.wait_for_timeout(3500)
                rec["screenshot_tab"] = shot(page, f"{tag}-material-list-tab")

                link = page.locator('table[mat-table] a[mat-button]').first
                link.wait_for(state="visible", timeout=20000)
                link.click()
                page.wait_for_timeout(3000)
                rec["dialog"] = page.evaluate(JS_DIALOG)
                rec["screenshot_dialog"] = shot(page, f"{tag}-delivery-note-dialog")
                close_dialog(page)

                OUT["cases"][tag] = rec
                print(f"--- {tag} ({case['name']}) ---")
                print(json.dumps(rec["api_record"], default=str))
                print(json.dumps(rec["dialog"], default=str)[:1200])

            # ── Server-side probe on the INVOICED delivery note ────────
            ml = CASES[1]["ml"]
            probe = page.evaluate(
                """async (id)=>{
                  const tok=localStorage.getItem('token-staging');
                  const H=Object.assign({'Content-Type':'application/json'},tok?{Authorization:'Bearer '+tok}:{});
                  const g=await fetch('/api/materialListLog?id='+id,{credentials:'include',headers:H});
                  const rec=await g.json();
                  const before={countToPay:rec.countToPay,billable:rec.billable,isInvoiced:rec.isInvoiced,
                                approval:rec.approval};
                  const payload=JSON.parse(JSON.stringify(rec));
                  payload.countToPay=(Number(rec.countToPay)||0)+7;
                  const r=await fetch('/api/materialListUpdate',{method:'POST',credentials:'include',
                      headers:H,body:JSON.stringify(payload)});
                  let after=null; try{after=await r.json();}catch(e){}
                  // restore
                  const back=JSON.parse(JSON.stringify(rec));
                  await fetch('/api/materialListUpdate',{method:'POST',credentials:'include',
                      headers:H,body:JSON.stringify(back)});
                  const v=await (await fetch('/api/materialListLog?id='+id,{credentials:'include',headers:H})).json();
                  return {status:r.status, before,
                          afterCountToPay: after && after.countToPay,
                          restoredCountToPay: v && v.countToPay};
                }""", ml)
            OUT["server_bypass_probe"] = probe
            print("SERVER BYPASS PROBE:", json.dumps(probe, default=str))
        except Exception as exc:  # noqa: BLE001
            OUT["fatal"] = str(exc)
            try:
                OUT["fatal_shot"] = shot(page, "ab-fatal")
            except Exception:
                pass
            print("FATAL", exc)
        finally:
            (ART / "b7_delivery_lock_ab.json").write_text(json.dumps(OUT, indent=2, default=str))
            c.close(); b.close()


if __name__ == "__main__":
    run()
