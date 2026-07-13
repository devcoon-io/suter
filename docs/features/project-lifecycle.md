# Project Lifecycle

A project moves through five stages on the kanban board:

```
Potential ─▶ Offered ─▶ Ordered ─▶ Ready ─▶ Active ─▶ Invoicing
```

Each transition has a checklist that must be ticked before the card
can be dragged into the next column. This document covers the
canonical SET path; the same flow runs on E4R, SUD, SUR, HAG with
small tenant-specific variations.

## Purpose

Take an opportunity from initial lead through equipment delivery,
activation, and billing without losing track of state.

## Pre-conditions

- Role with project write access: super_user, head_of_sales,
  head_of_operations, sales, project_lead, key_user.
- A customer exists in CRM (see [crm.md](crm.md)).
- A tenant is selected (these examples use **SET**).
- Pagination defaults seeded in `localStorage` if you are starting a
  fresh session (see [orders.md](orders.md) for the snippet — the same
  keys are required).

## Stage map and tests

| Stage | What happens | Reference test |
| --- | --- | --- |
| Potential | Opportunity tracked but no offer issued. | [docs/artifacts/potential_project_warmair_set/](../artifacts/potential_project_warmair_set/) (plus `dehum`, `hotwat`, `sales`) |
| Offered | Offer document generated and sent. | [docs/artifacts/create_offer_warmair_set/](../artifacts/create_offer_warmair_set/), [docs/artifacts/create_offer_sales_set/](../artifacts/create_offer_sales_set/), etc. |
| Ordered | Customer accepted, equipment reserved. | [test_project_lifecycle_assign_equipment_set.py](../../tests/project_lifecycle/test_project_lifecycle_assign_equipment_set.py) |
| Ready | Physical device assigned and ready to deploy. | [test_project_lifecycle_assign_physical_device_set.py](../../tests/project_lifecycle/test_project_lifecycle_assign_physical_device_set.py) |
| Active | Device on site, generating energy data. | covered as a step in the end-to-end runs |
| Invoicing | Invoice issued; see [invoicing.md](invoicing.md). | [test_invoice_lifecycle_set.py](../../tests/invoicing/test_invoice_lifecycle_set.py) |

The full transition (Offered → Invoicing) is covered by
[test_project_lifecycle_set.py](../../tests/project_lifecycle/test_project_lifecycle_set.py)
(and the per-tenant variants `_e4r`, `_sud`, `_sur`, `_hag`).

## Steps

### Create a Potential project

1. **Log in** ([login.md](login.md)) and select **SET**.
2. **Open Projects > Potentials.**
3. **Click "+ New potential".**
4. **Fill the form.** Required:
   - Customer (autocomplete from CRM).
   - Category (Dehumidification / Warm Air / Warm Water / Sales).
   - Estimated start date.
   - Notes / problem statement.
5. **Save.** A new card appears in the **Potential** kanban column.

### Create an Offer (Potential → Offered)

The Create Offer flow is replicated per category and per tenant.
Representative tests:
[docs/artifacts/create_offer_warmair_set/](../artifacts/create_offer_warmair_set/),
[docs/artifacts/create_offer_dehum_set/](../artifacts/create_offer_dehum_set/),
[docs/artifacts/create_offer_hotwat_set/](../artifacts/create_offer_hotwat_set/),
[docs/artifacts/create_offer_sales_set/](../artifacts/create_offer_sales_set/).

1. **Open the Potential card** in the kanban board.
2. **Click "Create offer".** The offer composer opens.
3. **Add line items.** Devices, accessories, services. Prices come
   from [pricelist.md](pricelist.md).
4. **Set the offer validity period** (default 30 days).
5. **(Optional) Add weather assumptions** — the canonical tests pull
   weather context, see
   [docs/artifacts/weather_check_set/](../artifacts/weather_check_set/).
6. **Generate the PDF preview.**
7. **Click "Send".** The PDF is emailed to the customer's CRM email
   address. The card moves to **Offered**.

### Move Offered → Ordered

1. **Open the Offered card.**
2. **Set the invoice issuer** if it has not been set yet — this is
   verified at the top of `test_project_lifecycle_set.py`.
3. **Click "Move to Ordered"** (or drag the card).
4. **Complete the Ordered checklist:**
   - Customer confirmation received.
   - Equipment reserved.
   - Delivery date set.
5. **Assign equipment** to the project. Reference:
   [docs/artifacts/project_lifecycle_assign_equipment_set/](../artifacts/project_lifecycle_assign_equipment_set/).
6. **Confirm.** Card moves to **Ordered**.

### Move Ordered → Ready

1. **Open the Devices tab** of the project.
2. **Drag a physical device** from the available pool onto the
   project. Reference:
   [docs/artifacts/project_lifecycle_assign_physical_device_set/](../artifacts/project_lifecycle_assign_physical_device_set/).
3. **Run a self-check** on the device (technician signs off).
4. **Complete the Ready checklist** (transport scheduled, contact
   confirmed).
5. **Move to Ready.**

### Move Ready → Active

1. **Confirm on-site installation.** Once the technician marks the
   device deployed, the card becomes draggable to Active.
2. **Complete the Active checklist:**
   - Device powered on.
   - Initial counter reading entered.
   - Customer contact for on-site issues.
3. **Move to Active.** Energy readings can now be recorded — see
   [invoicing.md](invoicing.md).

### Move Active → Invoicing

Follow the entire end-to-end in [invoicing.md](invoicing.md). The
final step there drags the card into the Invoicing column and asserts
its presence.

## Expected result

- Project sits in the **Invoicing** column with all checklists
  completed.
- Devices originally pulled from the marketplace
  ([marketplace.md](marketplace.md)) are now tagged to the project
  and unavailable for other tenants.
- The kanban view stays in sync with the project detail page.
- The "ongoing projects" widget on the dashboard counts the project —
  see [docs/artifacts/ongoing_projects_set/](../artifacts/ongoing_projects_set/).

## Tenant-specific variations

Identical flow, different test files and assertions per tenant:

- E4R: [test_project_lifecycle_e4r.py](../../tests/project_lifecycle/test_project_lifecycle_e4r.py)
- SUD: [test_project_lifecycle_sud.py](../../tests/project_lifecycle/test_project_lifecycle_sud.py)
- SUR: [test_project_lifecycle_sur.py](../../tests/project_lifecycle/test_project_lifecycle_sur.py)
- HAG: [test_project_lifecycle_hag.py](../../tests/project_lifecycle/test_project_lifecycle_hag.py)

Cross-tenant offer copying (e.g. SET → E4R "keep copy" vs "no copy")
is covered by the `offer_*_keep_copy` / `offer_*_to_*_no_copy`
artifact bundles.

## Failure modes

| Symptom | Likely cause |
| --- | --- |
| Cannot drag card to next column | A checklist item is unchecked. Open the card and complete the list. |
| Equipment picker is empty | No equipment reserved for the tenant — see [marketplace.md](marketplace.md). |
| Offer PDF generation hangs | Pricelist row missing for one of the line items. Cross-check via [pricelist.md](pricelist.md). |
| Active stage rejects energy reading | Initial counter reading not entered. Re-open the Active checklist. |
| Project missing from ongoing-projects widget | Tenant filter or stage filter applied. Reset filters on the dashboard. |

## Related features

- Customer: [crm.md](crm.md)
- Equipment source: [marketplace.md](marketplace.md)
- Rates and tariffs: [pricelist.md](pricelist.md)
- Billing: [invoicing.md](invoicing.md)
- Refilling orders attached to active projects: [orders.md](orders.md)
