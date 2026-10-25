"""Pick a project customer that does not turn the project into a prepayment project.

Why: offer-request.component.ts sets `project.onAccount = 'prepayment'` when the customer's
`creditCheckStatus` is 'RED'. A prepayment project gets a locked "Prepayment received" guard
in the Ordered -> Ready checklist (guard-dialog.component.ts), so the Ready button stays
disabled until a prepayment invoice is approved. On SET the first customer in the
"Project customer" autocomplete, 'Abacus Test Company', has been RED since its 2026-08-23
credit check (seen 2026-10-24), which blocked every lifecycle test that takes the first option.

Tests that need a plain project (not the prepayment flow) pick the first autocomplete option
whose customer is not RED. Tests of the prepayment flow should choose their customer explicitly.
"""

from utils.silo_qa import api


def red_customer_names(page):
    """Names of the signed-in tenant's customers whose credit check is RED."""
    res = api(page, "/api/customersByQuery?page=1&limit=1000")
    customers = (res.get("json") or {}).get("customers") or []
    return {(c.get("name") or "").strip() for c in customers if c.get("creditCheckStatus") == "RED"}


def pick_first_non_red_customer_option(page, timeout=5000):
    """With the "Project customer" autocomplete open, click the first option whose customer
    is not RED. Option text is "<name>, <zip> <town>". Returns the picked option's text.
    Raises when every option is a RED customer (a staging data gap worth reporting)."""
    opts = page.locator(".mat-autocomplete-panel mat-option")
    opts.first.wait_for(state="visible", timeout=timeout)
    reds = red_customer_names(page)
    texts = [t.strip() for t in opts.all_inner_texts()]
    for i, text in enumerate(texts):
        name = text.rsplit(",", 1)[0].strip()
        if name not in reds:
            opts.nth(i).click()
            return text
    raise AssertionError(f"every customer option is credit-check RED (prepayment): {texts[:10]}")
