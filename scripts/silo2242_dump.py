"""SILO-2242 step 1: dump the Energy manual-change dialog structure in full, and
record the billing state BEFORE any change.

Fixture: SET project 6a779cfa1d83bfb565d5c0b9 (QA2046B), state postProcessing,
invoicingList 2 records totalling 15'999.84, billingTemplate.energy 1 record.
Its Energy manual-change dialog reported 4 inputs and 2 delete buttons, so it
has real content to manipulate.

READ ONLY: opens and closes the dialog without approving.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api, BASE

OUT = Path(__file__).parent.parent / "docs" / "artifacts" / "silo2242"
OUT.mkdir(parents=True, exist_ok=True)

PID = "6a779cfa1d83bfb565d5c0b9"
DATE = "2026-09-01"

DUMP_JS = """() => {
  const vis = el => {const r = el.getBoundingClientRect(); return r.width>0 && r.height>0;};
  const d = [...document.querySelectorAll('mat-dialog-container')].filter(vis).pop();
  if (!d) return {open:false};
  return {
    open: true,
    component: d.firstElementChild ? d.firstElementChild.tagName : '',
    inputs: [...d.querySelectorAll('input')].map((i, idx) => ({
      idx, fc: i.getAttribute('formcontrolname')||'',
      ph: i.getAttribute('placeholder')||'',
      aria: i.getAttribute('aria-label')||'',
      type: i.type, value: i.value})),
    selects: [...d.querySelectorAll('mat-select')].map(s => ({
      fc: s.getAttribute('formcontrolname')||'',
      val: (s.innerText||'').trim().slice(0,30)})),
    buttons: [...d.querySelectorAll('button')].map((b, idx) => ({
      idx, txt: (b.innerText||'').trim().slice(0,20),
      icon: ((b.querySelector('mat-icon')||{}).textContent||'').trim()})),
    matRows: d.querySelectorAll('mat-row').length,
    trRows: d.querySelectorAll('tr').length,
    text: (d.innerText||'').slice(0,900)
  };
}"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        before = api(page, f"/api/billingByProject?id={PID}&date={DATE}")
        b = before["json"]
        print("=== BILLING BEFORE ===")
        for k in ("total", "totalBilling", "accumulated"):
            if k in b:
                print(f"   {k}: {b[k]}")
        il = b.get("invoicingList") or {}
        print("   invoicingList.total:", il.get("total"),
              "records:", len(il.get("records") or []))
        bt = b.get("billingTemplate") or {}
        print("   billingTemplate.energy:", len(bt.get("energy") or []))
        print("   billingCopy:", json.dumps(bt.get("billingCopy"))[:200])

        page.goto(f"{BASE}/projects/kanbanBoard/{PID}", wait_until="domcontentloaded",
                  timeout=40000)
        page.wait_for_timeout(6000)
        page.locator("a[mat-tab-link]:has-text('Invoicing')").first.click(force=True)
        page.wait_for_timeout(6000)
        page.locator("*:text-is('Energy')").first.click(force=True)
        page.wait_for_timeout(5000)
        page.locator("button:has(mat-icon:text-is('pan_tool'))").first.click(force=True)
        page.wait_for_timeout(5000)

        d = page.evaluate(DUMP_JS)
        print("\n=== ENERGY MANUAL CHANGE DIALOG ===")
        print("component:", d.get("component"))
        print("matRows:", d.get("matRows"), "trRows:", d.get("trRows"))
        print("inputs:")
        for i in d.get("inputs") or []:
            print("   ", i)
        print("selects:", d.get("selects"))
        print("buttons:")
        for bt2 in d.get("buttons") or []:
            print("   ", bt2)
        print("\ntext:\n", (d.get("text") or "")[:800])

        page.screenshot(path=str(OUT / "energy_dialog_full.jpeg"), quality=72,
                        type="jpeg")

        for _ in range(2):
            page.keyboard.press("Escape")
            page.wait_for_timeout(1200)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
