"""Guard against cross-test account-language pollution.

Several tests (``dashboard_functionality/test_language_{german,french}.py`` and the
CRM / lead-source ``*_de`` / ``*_fr`` variants) change the logged-in account's
**persisted** ``preferredLanguage`` via /myAccount. They reset it to EN in a
``finally`` block, but if the test times out and is killed (SIGKILL), ``finally``
never runs, leaving the shared account in German/French. Every test that then logs
in as the same account sees the wrong language and fails on English selectors
(e.g. ``mat-option:has-text("Hot Water")``, the option is "Heisswasser").

Use this module from a runner to make parallel runs deterministic:
  * ``reset_language_to_en()``, force the account back to EN (call before a run,
    and after any language-changing test).
  * ``is_language_changing(path)``, True if a test file mutates the account
    language, so the runner can schedule those SERIALLY / LAST and reset after.
"""

import re
import sys
from pathlib import Path

_MARKERS = (
    "set_language_to_de", "set_language_to_fr",
    'mat-option:has-text("DE")', 'mat-option:has-text("FR")',
)

# Any test that *writes* the account's persisted language must be quarantined,
# however it phrases the selection. Matching only the literal selectors above
# missed test_quotation_language_multilingual_set.py, which flips the profile to
# German via ``qa2_change_profile(PROFILE_LANG["de"])``, an f-string-built
# option label that no literal marker can catch. Under parallel workers that one
# test would flip the shared account to German mid-run and break every
# concurrent test's English selectors.
#
# We look for a mutation of preferredLanguage rather than a specific selector:
# reading the dropdown is harmless, clicking Update after changing it is not.
_LANGUAGE_FIELD = "preferredLanguage"
_MUTATION_HINTS = (
    "PROFILE_LANG",
    "open_select_and_pick",
    'mat-option:has-text(',
)


def _mutates_account_language(src: str) -> bool:
    """True when the source both touches preferredLanguage and selects a value.

    Tests that only *read* the dropdown, or that only ever set it back to EN
    (the baseline every other test expects), are safe to run in parallel.
    """
    if _LANGUAGE_FIELD not in src:
        return False
    if not any(hint in src for hint in _MUTATION_HINTS):
        return False
    # Selecting EN is the baseline restore, harmless concurrently. Only
    # quarantine when a non-EN target appears somewhere in the file.
    non_en = re.search(r'["\'](DE|FR|Deutsch|Fran[cç]ais|German|French)["\']', src)
    return bool(non_en)


def is_language_changing(test_path) -> bool:
    """True if the test file switches the account language away from EN."""
    p = Path(test_path)
    if p.name in ("test_language_german.py", "test_language_french.py"):
        return True
    try:
        src = p.read_text()
    except Exception:
        return False
    if any(m in src for m in _MARKERS):
        return True
    return _mutates_account_language(src)


def reset_language_to_en(headless: bool = True) -> str:
    """Log in and force the account's preferred language back to EN.

    Returns the language it found before resetting ('EN' if already correct).
    Safe to call anytime; swallows its own errors so it can be a best-effort guard.
    """
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from playwright.sync_api import sync_playwright
    from config.credentials import LOGIN_URL, EMAIL, PASSWORD

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized"])
        ctx = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = ctx.new_page()
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=15000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]:has-text("login")').first.click()
            page.wait_for_url(lambda u: "login" not in u.lower(), timeout=15000)
            page.wait_for_timeout(1500)
            # SILO-2339: the profile entry is a.user-account-link (user's name).
            page.locator('a.user-account-link:visible').first.click()
            page.wait_for_timeout(1200)
            dd = page.locator('mat-select[formcontrolname="preferredLanguage"]').first
            dd.wait_for(state="visible", timeout=8000)
            before = (dd.inner_text() or "").strip()
            if before != "EN":
                dd.click()
                page.wait_for_timeout(500)
                page.locator('mat-option:has-text("EN")').first.click()
                page.wait_for_timeout(500)
                btn = page.locator(
                    'button:has(span.mat-button-wrapper:has-text("update")), '
                    'button:has(span.mat-button-wrapper:has-text("Updaten")), '
                    'button:has(span.mat-button-wrapper:has-text("Mettre à jour"))'
                ).first
                if btn.count() and btn.is_enabled():
                    btn.click()
                    page.wait_for_timeout(1500)
            return before
        except Exception as exc:  # best-effort guard
            return f"error: {exc}"
        finally:
            ctx.close()
            browser.close()


if __name__ == "__main__":
    print("preferred language was:", reset_language_to_en())
