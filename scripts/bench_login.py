#!/usr/bin/env python3
"""Measure what a cached-auth fixture would actually save.

Times three things against staging, so the storage_state decision is made on
numbers rather than intuition:

  1. cold  - goto /login, fill, submit, wait for authenticated chrome
  2. tenant- select a tenant from the toolbar dropdown (token grows here)
  3. warm  - new context seeded with a saved storage_state, straight to /dashboard

Also dumps the JWT `exp` claim, because a cached token that expires mid-suite
turns a green suite red in a way that looks like a product bug.
"""
import sys
sys.dont_write_bytecode = True

import base64
import json
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright

from config.credentials import load_role_credentials, LOGIN_URL
import utils.auth_helper as ah

BASE_URL = LOGIN_URL.rsplit("/login", 1)[0]

STATE = Path("/tmp/suterrun/state_super_user.json")


def decode_exp(token):
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload))
        return claims.get("exp"), claims.get("iat")
    except Exception as exc:  # noqa: BLE001
        return None, f"decode failed: {exc}"


def main():
    creds = load_role_credentials("super_user")
    email, password = creds if isinstance(creds, tuple) else (creds["email"], creds["password"])

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # ---------- cold login ----------
        ctx = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = ctx.new_page()
        t0 = time.time()
        ah.goto_login(page, LOGIN_URL)
        ah.assert_login_form(page)
        ah.fill_credentials(page, email, password)
        ah.click_login(page)
        ah.assert_url_left_login(page)
        ah.assert_logout_visible(page)
        cold = time.time() - t0

        tok_before = page.evaluate("() => localStorage.getItem('token-staging')") or ""

        # ---------- tenant selection ----------
        t0 = time.time()
        picked = ah.select_tenant_if_needed(page, label="SET", timeout=8000)
        tenant_s = time.time() - t0
        page.wait_for_timeout(1500)

        tok_after = page.evaluate("() => localStorage.getItem('token-staging')") or ""

        STATE.parent.mkdir(parents=True, exist_ok=True)
        ctx.storage_state(path=str(STATE))
        ctx.close()

        # ---------- warm restore ----------
        ctx2 = browser.new_context(
            viewport={"width": 1920, "height": 1080}, storage_state=str(STATE)
        )
        page2 = ctx2.new_page()
        t0 = time.time()
        page2.goto(f"{BASE_URL}/dashboard", wait_until="domcontentloaded", timeout=20000)
        try:
            page2.locator(ah.LOGOUT_ICON).first.wait_for(state="visible", timeout=15000)
            warm_ok = True
        except Exception:
            warm_ok = False
        warm = time.time() - t0
        landed = page2.url
        tenant_lbl = ah.selected_tenant_label(page2)
        ctx2.close()
        browser.close()

    exp, iat = decode_exp(tok_after or tok_before)
    now = int(time.time())

    print("=" * 62)
    print(f"cold login (goto+fill+submit+verify) : {cold:6.2f} s")
    print(f"tenant select (picked={picked})        : {tenant_s:6.2f} s")
    print(f"warm restore (storage_state -> dash) : {warm:6.2f} s   authed={warm_ok}")
    print(f"  landed: {landed}")
    print(f"  tenant after restore: {tenant_lbl!r}")
    print("-" * 62)
    print(f"token len before tenant : {len(tok_before)}")
    print(f"token len after tenant  : {len(tok_after)}  (grew={len(tok_after) > len(tok_before)})")
    if isinstance(exp, int):
        print(f"JWT exp in {(exp - now) / 3600:.1f} h  (iat {(now - iat) / 60:.1f} min ago)"
              if isinstance(iat, int) else f"JWT exp in {(exp - now) / 3600:.1f} h")
    else:
        print(f"JWT exp unreadable: {iat}")
    saved = cold + tenant_s - warm
    print("-" * 62)
    print(f"saving per test ~ {saved:5.2f} s   -> over 324 tests ~ {saved * 324 / 60:.1f} min")
    print("=" * 62)


if __name__ == "__main__":
    main()
