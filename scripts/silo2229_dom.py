"""Inspect the OwnCloud folder list DOM so a reliable selector can be written."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, BASE

PID = "6a96bd9ffcacf6b443f04825"


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")
        page.goto(f"{BASE}/projects/kanbanBoard/{PID}?navItem=ownCloud",
                  wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(10000)

        info = page.evaluate(
            """() => {
              const all = [...document.querySelectorAll('*')];
              const hit = all.find(e => (e.textContent||'').includes('Deregistration'));
              const chain = [];
              let n = hit;
              for (let i = 0; i < 6 && n; i++) {
                chain.push({tag: n.tagName, cls: (n.className||'').toString().slice(0,70),
                            kids: n.children.length,
                            txt: (n.innerText||'').trim().slice(0,60)});
                n = n.parentElement;
              }
              return {found: !!hit, chain};
            }"""
        )
        print("found Deregistration:", info["found"])
        for lvl in info["chain"]:
            print("   ", lvl)

        # whatever holds many folder names
        print("\n--- candidate list containers ---")
        cands = page.evaluate(
            """() => {
              const names = ['Acquisition','Deregistration','Invoices','Orders','Photo'];
              return [...document.querySelectorAll('*')]
                .filter(e => {
                  const t = e.innerText || '';
                  return names.filter(n => t.includes(n)).length >= 4 && t.length < 400;
                })
                .slice(-3)
                .map(e => ({tag: e.tagName, cls: (e.className||'').toString().slice(0,60),
                            kids: e.children.length, txt: (e.innerText||'').trim()}));
            }"""
        )
        for c in cands:
            print(f"  {c['tag']} .{c['cls']} kids={c['kids']}")
            print("     text:", repr(c["txt"][:300]))

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
