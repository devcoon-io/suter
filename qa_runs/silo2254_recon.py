"""SILO-2254 recon: learn the /projects/offerRequest step-one form controls.

Dumps every form control, mat-select and button on the Angebot screen so the
verification run can drive the real UI instead of guessing selectors.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/Users/romanklym/Code/Work/suter")

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant

OUT = Path("/Users/romanklym/Code/Work/suter/docs/artifacts/silo2254")
OUT.mkdir(parents=True, exist_ok=True)

JS = r"""
(() => {
  const out = {url: location.href, components: [], controls: [], buttons: [], steps: []};
  document.querySelectorAll('*').forEach(el => {
    const t = el.tagName.toLowerCase();
    if (t.startsWith('app-') && !out.components.includes(t)) out.components.push(t);
  });
  document.querySelectorAll('[formcontrolname]').forEach(el => {
    out.controls.push({
      name: el.getAttribute('formcontrolname'),
      tag: el.tagName.toLowerCase(),
      placeholder: el.getAttribute('placeholder') || '',
      label: (el.closest('mat-form-field')?.querySelector('mat-label')?.innerText || '').trim(),
      visible: !!(el.offsetParent || el.getClientRects().length),
    });
  });
  document.querySelectorAll('button').forEach(el => {
    const txt = (el.innerText || '').trim().slice(0, 40);
    if (txt || el.getAttribute('aria-label')) out.buttons.push({
      text: txt, aria: el.getAttribute('aria-label') || '',
      disabled: el.disabled,
      visible: !!(el.offsetParent || el.getClientRects().length),
    });
  });
  document.querySelectorAll('mat-step-header').forEach(el => {
    out.steps.push((el.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 60));
  });
  return out;
})()
"""


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p, headless=True)
        try:
            login(page, "super_user")
            switch_tenant(page, "HKU")
            page.goto("https://st.sutertechnologies.com/projects/offerRequest",
                      wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            info = page.evaluate(JS)
            print("URL:", info["url"])
            print("\nSTEPS:", info["steps"])
            print("\nCOMPONENTS:")
            for c in info["components"]:
                print("  ", c)
            print("\nCONTROLS (visible first):")
            for c in sorted(info["controls"], key=lambda x: not x["visible"]):
                print(f"  vis={c['visible']!s:<5} {c['tag']:<12} {c['name']:<28} {c['label']!r}")
            print("\nBUTTONS:")
            for b in info["buttons"]:
                if b["visible"]:
                    print(f"  disabled={b['disabled']!s:<5} {b['text']!r} aria={b['aria']!r}")
            page.screenshot(path=str(OUT / "recon_offerrequest.jpeg"),
                            type="jpeg", quality=70, full_page=True)
            (OUT / "recon_offerrequest.json").write_text(json.dumps(info, indent=2))
            print("\nscreenshot:", OUT / "recon_offerrequest.jpeg")
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    main()
