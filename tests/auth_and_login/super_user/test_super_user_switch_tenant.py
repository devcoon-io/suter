"""
Test case 1.02.005: Super User can switch to every tenant from the sidebar switcher

Covers the tenant switcher introduced by the SILO-2339 sidebar rework (the old
toolbar dropdown is gone on desktop).

Steps:
  1. Log in as Super User. No tenant is picked yet: the switcher reads "Company".
  2. Open the switcher. The list shows all 8 tenants as name + alias cards,
     in this order: SET, SUR, SUD, HAG, HKU, E4R, EBR, DIV.
  3. For each of SET, SUR, SUD, HAG, HKU, E4R, EBR (one step per tenant):
       - pick it by its alias inside `.tenant-option`
       - the switcher button shows that tenant's name, alias and logo
       - the token's companyId, localStorage lastUserCompanyLoggedInId and
         GET /api/company all say that tenant
       - the dashboard reloads with that tenant's data: every
         /api/dashboardCurrentProjects response after the switch holds only
         projects of that tenant, the "Ongoing projects" count equals the API
         count, and no project from the previous tenant is still listed
       - reopening the list marks exactly that tenant as selected
  4. Reload the page: the last tenant is still selected.

DIV is listed but never selected (hard rule). No data is changed: switching
only issues a new token through POST /api/reLogin.
"""

import base64
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from config.credentials import LOGIN_URL, load_role_credentials
from utils.auth_helper import (
    TENANT_LIST,
    TENANT_OPTION,
    TENANT_SWITCHER_MAIN,
    assert_login_form,
    assert_logout_visible,
    assert_url_left_login,
    click_login,
    close_tenant_dropdown,
    fill_credentials,
    goto_login,
    list_tenant_option_details,
    open_tenant_dropdown,
    select_tenant,
    selected_tenant,
    tenant_dropdown_visible,
)
from utils.helpers import TestSession, parse_test_args

ROLE = "super_user"
test_name = "Verify Super User Switch Tenants"
test_description = (
    "Super User switches to each tenant from the sidebar switcher; label, "
    "token, /api/company and dashboard data follow the selected tenant"
)
test_group = "Auth and Login - Super User"
test_slug = "test_super_user_switch_tenant"

TOKEN_KEY = "token-staging"
# Name and alias pairs in display order, as confirmed by Roman (2026-10-24).
EXPECTED_LIST = [
    ("Suter Gruppe AG", "SET"),
    ("Suter Groupe SA", "SUR"),
    ("Suter Deutschland GmbH", "SUD"),
    ("Holag AG", "HAG"),
    ("Heizkurier GmbH", "HKU"),
    ("Energy4Rent GmbH", "E4R"),
    ("Energie Bringer GmbH", "EBR"),
    ("Divers", "DIV"),
]
# DIV must never be selected.
TENANTS_TO_SWITCH = ["SET", "SUR", "SUD", "HAG", "HKU", "E4R", "EBR"]
PROD_HOST = "bt.sutertechnologies.com"
ONGOING_COUNT = 'a[routerlink="/projects/kanbanBoard"]'

API_JS = """async ({path, tokenKey}) => {
    const token = (localStorage.getItem(tokenKey) || '').replace(/^"|"$/g, '');
    const r = await fetch(path, {headers: {'Authorization': 'Bearer ' + token}});
    const text = await r.text();
    let json = null;
    try { json = JSON.parse(text); } catch (e) {}
    return {status: r.status, json};
}"""


def api(page, path):
    return page.evaluate(API_JS, {"path": path, "tokenKey": TOKEN_KEY})


def token_company_id(page):
    raw = (page.evaluate(f"localStorage.getItem('{TOKEN_KEY}')") or "").strip('"')
    payload = raw.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload)).get("companyId")


def run_test(headless=True, record_video=False):
    email, password = load_role_credentials(ROLE)
    with TestSession(
        test_slug, test_name, test_description, test_group, __file__,
        headless=headless, record_video=record_video,
    ) as s:
        page = s.page

        # Every API response in arrival order, so each tenant step can look at
        # only what the app loaded after its own POST /api/reLogin.
        events = []

        def on_response(resp):
            url = resp.url.split("?")[0]
            if url.endswith("/api/reLogin") or url.endswith("/api/dashboardCurrentProjects"):
                events.append((url.rsplit("/", 1)[-1], resp))

        page.on("response", on_response)

        try:
            goto_login(page, LOGIN_URL)
            assert_login_form(page)
            fill_credentials(page, email, password)
            click_login(page)
            assert_url_left_login(page)
            assert_logout_visible(page)
            s.step("Logged in as Super User", "pass")
        except Exception as exc:
            s.fail_step("Logged in as Super User", exc, page=page)
            return

        try:
            assert tenant_dropdown_visible(page, timeout=15000), "No tenant switcher in the sidebar"
            shown = selected_tenant(page)
            assert shown["alias"] == "" and shown["name"] == "Company", (
                f"Expected no tenant picked yet ('Company'), switcher shows {shown}"
            )
            s.step("Sidebar tenant switcher visible, no tenant picked yet ('Company')", "pass")
        except Exception as exc:
            s.fail_step("Sidebar tenant switcher visible, no tenant picked yet", exc, page=page)
            return

        try:
            res = api(page, "/api/companies")
            assert res["status"] == 200, f"GET /api/companies returned {res['status']}"
            companies = {c.get("alias"): c for c in (res["json"] or [])}
            missing = [a for _, a in EXPECTED_LIST if a not in companies]
            assert not missing, f"/api/companies lacks {missing}"
            s.step("Read tenant ids and logos from /api/companies", "pass")
        except Exception as exc:
            s.fail_step("Read tenant ids and logos from /api/companies", exc, page=page)
            return

        try:
            open_tenant_dropdown(page)
            s.step("Tenant list opened from the switcher", "pass")
            listed = [(d["name"], d["alias"]) for d in list_tenant_option_details(page)]
            assert listed == EXPECTED_LIST, f"Tenant list is {listed}, expected {EXPECTED_LIST}"
            s.step(f"Tenant list shows all {len(EXPECTED_LIST)} tenants in order (DIV listed only)", "pass")
        except Exception as exc:
            s.fail_step("Tenant list shows all tenants in order", exc, page=page)
            return

        prod_logo_tenants = []
        previous_ids = set()
        previous_alias = None
        for alias in TENANTS_TO_SWITCH:
            step = f"Switch to {alias}"
            company = companies[alias]
            cid = company["_id"]
            try:
                mark = len(events)
                select_tenant(page, alias)

                # Switcher button shows the tenant.
                shown = selected_tenant(page)
                assert shown["alias"] == alias, f"switcher alias '{shown['alias']}'"
                assert shown["name"] == company["name"], f"switcher name '{shown['name']}'"
                logo = company.get("logo") or ""
                if logo and PROD_HOST not in logo:
                    assert shown["logo"] == logo, f"switcher logo '{shown['logo']}', expected '{logo}'"
                else:
                    # No logo, or (staging data gap) a logo URL on production,
                    # which this test blocks: the app must fall back to the
                    # default building icon.
                    page.locator(f"{TENANT_SWITCHER_MAIN} .tenant-logo-default").first.wait_for(
                        state="visible", timeout=10000
                    )
                    if logo:
                        prod_logo_tenants.append(alias)

                # App and backend state.
                page.wait_for_url("**/dashboard", timeout=15000)
                assert token_company_id(page) == cid, f"token companyId {token_company_id(page)} != {cid}"
                last = page.evaluate("localStorage.getItem('lastUserCompanyLoggedInId')")
                assert last == cid, f"lastUserCompanyLoggedInId {last} != {cid}"
                cur = api(page, "/api/company")
                assert cur["status"] == 200, f"GET /api/company returned {cur['status']}"
                assert (cur["json"] or {}).get("_id") == cid and cur["json"].get("alias") == alias, (
                    f"/api/company says {(cur['json'] or {}).get('alias')}"
                )

                # Dashboard reloaded with this tenant's data.
                fresh = api(page, "/api/dashboardCurrentProjects")
                assert fresh["status"] == 200, f"dashboardCurrentProjects returned {fresh['status']}"
                expected_count = len(fresh["json"] or [])
                page.wait_for_function(
                    """([sel, n]) => {
                        const a = document.querySelector(sel);
                        return !!a && a.textContent.trim() === String(n);
                    }""",
                    arg=[ONGOING_COUNT, expected_count],
                    timeout=15000,
                )
                try:
                    page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    pass
                after = events[mark:]
                relogins = [i for i, (kind, _) in enumerate(after) if kind == "reLogin"]
                assert relogins, "no POST /api/reLogin seen for this switch"
                loads = [r for kind, r in after[relogins[-1] + 1:] if kind == "dashboardCurrentProjects"]
                assert loads, "dashboard did not reload its projects after the switch"
                for r in loads:
                    body = r.json() or []
                    foreign = sorted({p.get("companyId") for p in body} - {cid})
                    assert not foreign, f"dashboard loaded projects of other tenants {foreign}"
                ids = {p["_id"] for p in (fresh["json"] or [])}
                leaked = ids & previous_ids
                assert not leaked, f"{len(leaked)} project(s) of {previous_alias} still on the dashboard"

                # Reopened list marks exactly this tenant as selected.
                open_tenant_dropdown(page)
                selected = page.locator(f"{TENANT_OPTION}.selected")
                assert selected.count() == 1, f"{selected.count()} options marked selected"
                sel_alias = (selected.first.locator(".tenant-alias").text_content() or "").strip()
                assert sel_alias == alias, f"list marks '{sel_alias}' as selected"
                close_tenant_dropdown(page)
                page.locator(TENANT_LIST).first.wait_for(state="detached", timeout=5000)

                s.step(
                    f"{step}: switcher, token, /api/company and dashboard say {alias} "
                    f"({expected_count} ongoing projects)",
                    "pass",
                )
                previous_ids, previous_alias = ids, alias
            except Exception as exc:
                s.fail_step(step, exc, page=page)
                return

        if prod_logo_tenants:
            s.step(
                "Staging data gap: logo URL points at production for "
                + ", ".join(prod_logo_tenants) + " (blocked, default icon shown)",
                "pass",
            )

        last_alias = TENANTS_TO_SWITCH[-1]
        try:
            page.reload(wait_until="domcontentloaded")
            page.wait_for_function(
                """([sel, alias]) => {
                    const b = document.querySelector(sel);
                    const a = b && b.querySelector('.tenant-alias');
                    return !!a && a.textContent.trim() === alias;
                }""",
                arg=[TENANT_SWITCHER_MAIN, last_alias],
                timeout=15000,
            )
            cur = api(page, "/api/company")
            assert (cur["json"] or {}).get("alias") == last_alias, (
                f"after reload /api/company says {(cur['json'] or {}).get('alias')}"
            )
            assert page.locator(TENANT_OPTION).count() == 0, "tenant list left open"
            s.step(f"After reload {last_alias} is still the selected tenant", "pass")
        except Exception as exc:
            s.fail_step(f"After reload {last_alias} is still the selected tenant", exc, page=page)
            return


if __name__ == "__main__":
    args = parse_test_args(test_name)
    run_test(headless=args.headless, record_video=args.record_video)
