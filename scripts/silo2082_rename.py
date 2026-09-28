"""SILO-2082 check: is the Manufacturer -> Supplier rename complete in en, de, fr?

Comment 48275 item 1: "I changed translation from Manufacturer to Supplier
across the app. Same for de, fr translations."

Translation KEYS can legitimately keep the old name; what the user sees is the
VALUE. This pulls the live locale files from staging and reports any value that
still reads Manufacturer / Hersteller / Fabricant, plus what the corresponding
supplier keys now say.

Read-only.
"""
import json
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright
from utils.silo_qa import new_page, login, switch_tenant, api

OLD = {"en": re.compile(r"manufacturer", re.I),
       "de": re.compile(r"hersteller", re.I),
       "fr": re.compile(r"fabricant", re.I)}
NEW = {"en": re.compile(r"supplier", re.I),
       "de": re.compile(r"lieferant", re.I),
       "fr": re.compile(r"fournisseur", re.I)}


def walk(obj, prefix=""):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += walk(v, f"{prefix}.{k}" if prefix else k)
    elif isinstance(obj, str):
        out.append((prefix, obj))
    return out


def main():
    with sync_playwright() as p:
        browser, ctx, page = new_page(p)
        login(page)
        switch_tenant(page, "SET")

        for lang in ("en", "de", "fr"):
            r = api(page, f"/api/lang?lang={lang}.json")
            data = r["json"]
            if not isinstance(data, dict):
                print(f"{lang}: could not load ({r['status']})")
                continue
            pairs = walk(data)
            old_hits = [(k, v) for k, v in pairs if OLD[lang].search(v)]
            new_hits = [(k, v) for k, v in pairs if NEW[lang].search(v)]
            print(f"\n=== {lang}: {len(pairs)} strings ===")
            print(f"   still OLD wording: {len(old_hits)}")
            for k, v in old_hits[:12]:
                print(f"      {k:46s} = {v[:50]}")
            print(f"   NEW wording      : {len(new_hits)}")
            for k, v in new_hits[:6]:
                print(f"      {k:46s} = {v[:50]}")

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
