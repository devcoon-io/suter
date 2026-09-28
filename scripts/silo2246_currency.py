"""SILO-2246 RETEST under the NEW scope from Simon (SUP-516 comments 48289/48290).

Scope changed after the first verdict:
  · 48283/48284  bind to CURRENCY: if EUR -> 1.000,00                  (was: by country)
  · 48289        "Money only"      -> non-money numbers must NOT change
  · 48290        "If possible everywhere not just in PDF."             (was: PDF only)

So the previous PASS is void. It was built on proving the change was PDF-ONLY,
using the SUD screen still showing Swiss 2'768.30 as evidence of correct scope.
Under the new scope that exact observation is a FAIL.

New deployed pipe (main.c646493bfb30b8b9.js), screen side:

    transform(e,n,...i){ if("-"===e) return "-";
      if(null!==e && typeof e<"u"){ let c=Ox(e,"en-US","1."+d+"-"+d);
        return "EUR"===this.currencyService?.value
          ? c.replace(/[,.]/g, m => ","===m ? "." : ",")
          : c.replace(/,/g,"'") }
      return null }

CRITICAL RISK: that is a strict `"EUR"===` string compare. Earlier recon found
tenants store currency INCONSISTENTLY, some as the literal `EUR`, some as the
glyph `€`. `currencyService.value` is also printed straight into the PDF as the
currency label. If a tenant holds `€`, the compare fails and it silently stays
Swiss with no error, which is exactly the silent-wrong-number class.

This checks the stored currency for every tenant first, because that single
value decides the whole feature.

Read-only.
"""
import json
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

TENANTS = ["SET", "SUR", "SUD", "HAG", "HKU", "E4R", "EBR"]


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)

        print(f"{'tenant':8s} {'stored currency':18s} {'repr':12s} "
              f"{'== EUR?':9s} verdict")
        print("-" * 70)
        rows = []
        for t in TENANTS:
            try:
                switch_tenant(page, t)
                comp = api(page, "/api/company")["json"]
                if isinstance(comp, list):
                    comp = comp[0] if comp else {}
                cur = (comp or {}).get("currency")
                strict = (cur == "EUR")
                # what the pipe will do
                if strict:
                    verdict = "German 1.000,00"
                else:
                    verdict = "Swiss 1'000.00"
                rows.append((t, cur, strict))
                print(f"{t:8s} {str(cur):18s} {repr(cur):12s} "
                      f"{str(strict):9s} {verdict}")
            except Exception as exc:
                print(f"{t:8s} ERROR {exc}")

        print("\n--- tenants whose currency is NOT the exact string 'EUR' ---")
        odd = [(t, c) for t, c, s in rows if not s]
        for t, c in odd:
            print(f"   {t}: {repr(c)}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
