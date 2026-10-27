"""Staging tenant data gaps a test can prove from the app, and the exception tests raise for them.

A test raises TenantDataGap only after it has SEEN the gap (an app message or an API answer),
never on a guess, and records "<TENANT>: SKIP - <reason>" so run_suite.py reports it as skipped.
Anything not proven stays a failure.
"""

from utils.silo_qa import api

NO_EQUIPMENT_TEXT = "contain any equipment"  # "The project doesn't contain any equipment. ..."
ABACUS_ERROR_TEXT = "An Abacus error has occurred"

# Tenants whose Offered -> Ordered move fails on staging with "An Abacus error has occurred", and
# why. E4R: staging Abacus has no mandant 99200; POST /api/projectChangeStateNext answers 500 with
# AbaConnect fault 8020 "Could not retrieve the Scope information for mandant : 99200" (Largo,
# 2026-10-27, docs/artifacts/data-fill-2026-10-27/e4r_ordered_abacus_error.json).
ABACUS_ORDER_GAP_TENANTS = {
    "E4R": "staging Abacus has no mandant 99200 (AbaConnect error 8020: 'Could not retrieve the "
           "Scope information for mandant : 99200')",
}


def abacus_order_gap_reason(tenant):
    return (f"Offered -> Ordered shows '{ABACUS_ERROR_TEXT}': "
            f"{ABACUS_ORDER_GAP_TENANTS.get(tenant, 'staging Abacus rejects this tenant')}, "
            f"so no {tenant} project can be ordered")


class TenantDataGap(RuntimeError):
    """The tenant lacks data the flow needs (not a UI defect)."""


_VISIBLE_TEXT_JS = """t => [...document.querySelectorAll('body *')].some(
    e => e.getClientRects().length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.includes(t)))"""


def visible_text(page, text, timeout=1500):
    """True when some rendered element's own text contains `text` within `timeout` ms.
    (get_by_text(...).first can resolve to a hidden copy and never become visible.)"""
    try:
        page.wait_for_function(_VISIBLE_TEXT_JS, arg=text, timeout=timeout)
        return True
    except Exception:
        return False


def no_equipment_warning(page, timeout=1500):
    """True when the proposal wizard refused to create because there is no equipment."""
    return visible_text(page, NO_EQUIPMENT_TEXT, timeout)


def abacus_error_shown(page, timeout=1500):
    return visible_text(page, ABACUS_ERROR_TEXT, timeout)


def raise_if_abacus_order_gap(page, tenant, timeout=4000):
    """After confirming Ordered: raise TenantDataGap when the tenant is a known Abacus gap AND
    the app showed the Abacus error. Other tenants fall through and fail normally."""
    if tenant in ABACUS_ORDER_GAP_TENANTS and abacus_error_shown(page, timeout):
        raise TenantDataGap(abacus_order_gap_reason(tenant))


def customers(page):
    res = api(page, "/api/customersByQuery?page=1&limit=1000")
    return (res.get("json") or {}).get("customers") or []


def all_customers_red(page):
    """True when the signed-in tenant has customers and every one of them is credit-check RED
    (a project for a RED customer becomes a prepayment project, which locks Ordered -> Ready)."""
    cs = customers(page)
    return bool(cs) and all(c.get("creditCheckStatus") == "RED" for c in cs)
