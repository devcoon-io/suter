# Feature Walkthroughs

Step-by-step documentation for crucial workflows in the Suter Technologies
web application (`st.sutertechnologies.com`). Each file documents one
end-to-end feature: pre-conditions, the exact UI steps a user follows, the
expected outcome, and the automated test (under [tests/](../../tests/)) and
artifact directory (under [docs/artifacts/](../artifacts/)) that cover it.

## Index

| Feature | File |
| --- | --- |
| Login | [login.md](login.md) |
| Reset password | [reset-password.md](reset-password.md) |
| Contact customer support | [contact-customer-support.md](contact-customer-support.md) |
| CRM | [crm.md](crm.md) |
| Invoicing | [invoicing.md](invoicing.md) |
| Marketplace | [marketplace.md](marketplace.md) |
| Orders | [orders.md](orders.md) |
| Price list | [pricelist.md](pricelist.md) |
| Project lifecycle | [project-lifecycle.md](project-lifecycle.md) |
| Testing | [testing.md](testing.md) |

## Conventions

Each walkthrough follows the same template:

1. **Purpose** — what the user is trying to accomplish.
2. **Pre-conditions** — required role, tenant, and data fixtures.
3. **Steps** — numbered UI actions, including selectors when they are
   load-bearing (e.g. `input[formcontrolname="username"]`). Step numbers
   match the screenshots written to `docs/artifacts/<slug>/screenshots/`.
4. **Expected result** — visible state at the end of the flow.
5. **Automated coverage** — links to the Playwright test(s) and artifact
   bundle (`<slug>.json` + screenshots + optional video).

Tenants referenced throughout: **SET** (Suter Energietechnik), **E4R**,
**SUD**, **SUR**, **HAG**, **HKU**. Role accounts (super_user,
project_lead, sales, mechanic, key_user, etc.) are loaded from `.env` via
[config/credentials.py](../../config/credentials.py).
