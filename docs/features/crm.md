# CRM — Customers

The CRM module manages the customer master record that every project,
offer, and invoice anchors to. This walkthrough covers the four
foundational workflows: **adding a customer**, **filtering the
customer list**, **adding comments**, and **exporting the list**.

## Purpose

Maintain a single source of truth for customer contact data, status,
lead source, and history, scoped per tenant.

## Pre-conditions

- A role with CRM write access (super_user, head_of_sales, sales,
  key_user, project_lead). Mechanic / supplier_user accounts cannot
  see this module — confirmed by their sidebar tests under
  [tests/auth_and_login/](../../tests/auth_and_login/).
- A tenant selected from the side-nav dropdown — these examples use
  **SET**.

## Add a customer

Reference test: [test_crm_add_customer_set.py](../../tests/crm/test_crm_add_customer_set.py).
Artifacts: [docs/artifacts/crm_add_customer_set/](../artifacts/crm_add_customer_set/).

1. **Log in.** See [login.md](login.md).
2. **Select the SET tenant** from the side-nav dropdown.
3. **Open CRM > Customers.** The grid loads with the existing customers.
4. **Click the "Add customer" button** (top-right of the toolbar — the
   primary-coloured floating button with the `add` icon).
5. **The Create Customer dialog opens** with empty fields and the
   first input focused. Required fields are marked with an asterisk:
   - Customer type (Private / Company).
   - Name / Company name.
   - Address line 1, ZIP, City, Country.
   - Email (validated as RFC 5322).
   - Phone.
   - Lead source — see [docs/artifacts/lead_source_set/](../artifacts/lead_source_set/)
     for the available values and localisation
     ([_de](../artifacts/lead_source_set_de/), [_fr](../artifacts/lead_source_set_fr/)).
6. **Fill required fields** and any optional fields (notes, tags).
7. **Click "Create".** The dialog closes, the new row appears at the
   top of the grid, and the URL changes to
   `/crm/customers/<new-customer-id>`.

## Filter the customer list

Reference tests:
[test_crm_customers_filters_set.py](../../tests/crm/test_crm_customers_filters_set.py),
[test_crm_customers_filters_functionality_set.py](../../tests/crm/test_crm_customers_filters_functionality_set.py)
(plus `_de` and `_fr` locale variants).
Artifacts: [docs/artifacts/crm_customers_filters_set/](../artifacts/crm_customers_filters_set/),
[docs/artifacts/crm_customers_filters_functionality_set/](../artifacts/crm_customers_filters_functionality_set/).

1. **From CRM > Customers, open the filter panel.** Click the funnel
   icon on the toolbar. A right-side drawer slides in.
2. **Set filters.** Available chips:
   - Customer type.
   - Lead source.
   - Status (Active / Inactive / Lead).
   - Assigned salesperson.
   - Created-at date range.
   - Follow-up date — covered by
     [test_crm_customers_followup_date_set.py](../../tests/crm/test_crm_customers_followup_date_set.py).
3. **Click "Apply".** The grid reloads and the active filter count
   appears as a badge on the funnel icon. Filters persist in
   `localStorage` per tenant so they survive a reload.
4. **Clear filters.** Click the X next to any chip, or "Reset all".

## Add a comment / activity

Reference tests:
[test_crm_customers_comments_set.py](../../tests/crm/test_crm_customers_comments_set.py),
[test_crm_customers_comments_tab_set.py](../../tests/crm/test_crm_customers_comments_tab_set.py),
[test_crm_customers_comments_timeline_set.py](../../tests/crm/test_crm_customers_comments_timeline_set.py).

1. **Open a customer detail page** by clicking its row in the grid.
2. **Switch to the "Comments" tab.** The tab is verified by the
   `_comments_tab_set` test.
3. **Type into the comment composer.** Markdown is not supported; line
   breaks are preserved.
4. **(Optional) @-mention a teammate.** Triggers an in-app
   notification.
5. **Click "Post".** The new comment appears in the timeline with the
   author avatar, name, and timestamp. The timeline ordering is
   verified by the `_comments_timeline_set` test.

## Export customers

Reference test: [test_crm_customers_export_button_set.py](../../tests/crm/test_crm_customers_export_button_set.py).
Artifacts: [docs/artifacts/crm_customers_export_button_set/](../artifacts/crm_customers_export_button_set/).

1. **From CRM > Customers, apply any filters** you want exported (the
   export honours the current filter set).
2. **Click the "Export" button** on the toolbar. A menu offers `CSV`
   and `XLSX`.
3. **Pick a format.** The browser downloads
   `customers-<tenant>-<yyyymmdd>.csv` (or `.xlsx`). The export
   includes the visible columns of the grid plus the customer ID.

## Expected results

- New customers appear immediately in the grid without a full reload.
- Filters round-trip (apply → reload → state persisted).
- Comments are visible to all users with CRM read access on the same
  tenant.
- Export files match the row count of the filtered grid.

## Failure modes

| Symptom | Likely cause |
| --- | --- |
| "Add customer" button hidden | Role lacks CRM write — verify with the role's sidebar test under [tests/auth_and_login/](../../tests/auth_and_login/). |
| Duplicate-email validation error | The email is already attached to another customer in this tenant. CRM emails are unique per tenant, not globally. |
| Filter badge shows but grid is empty | Filter combination has no matches. Reset filters. |
| Export download blocked | Browser pop-up blocker. Allow downloads from `st.sutertechnologies.com`. |

## Related features

- Customer is the anchor for the [project lifecycle](project-lifecycle.md).
- Customer email is used by [invoicing.md](invoicing.md) when sending PDFs.
- Lead source is also touched by [testing.md](testing.md) under
  [docs/artifacts/lead_source_set/](../artifacts/lead_source_set/).
