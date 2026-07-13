# Orders — Silo / Tank Refilling

Refilling orders are placed against silos and tanks at customer sites
and move through `Open → Confirmed → Delivered`. Each delivery records
the actual tonnage and locks the order.

## Purpose

Schedule, confirm, and complete fuel / material deliveries to customer
silos, keeping the inventory and billing systems consistent.

## Pre-conditions

- Role with order write access: super_user, head_of_operations,
  project_lead.
- Tenant selected (canonical test uses **SET**).
- At least one silo / tank exists for the tenant. The autocomplete on
  the order form lists existing silos.
- Pagination defaults must be initialised; the test seeds these in
  `localStorage` (`opportunitiesLimit`, `ordersLimit`, `projectsLimit`,
  `proposalsLimit`, `pageSize`, `rowsPerPage` = `"10"`). Without these,
  the orders grid throws "limit must be positive".

## Steps

The canonical end-to-end test is
[tests/orders/test_orders_lifecycle.py](../../tests/orders/test_orders_lifecycle.py).
Artifacts: [docs/artifacts/orders_lifecycle/](../artifacts/orders_lifecycle/).

### Create the order

1. **Log in** ([login.md](login.md)).
2. **Select SET tenant** from the side-nav dropdown.
3. **Open Projects > Silo/Tank Refilling.** The Open orders grid
   loads.
4. **Click the floating "+" button**
   (`button[routerlink="/projects/orders/order/create/new"]`).
5. **Open the Silo/Tank autocomplete** (`input[formcontrolname="silo"]`)
   and pick the first available option.
6. **Enter the planned delivery date** in `dd.mm.yyyy` format. The
   test uses *today + 7 days*; choose a future date that the
   delivery team can hit.
7. **Enter the amount of tons** ordered (`input[formcontrolname="amountOfTons"]`).
   Integer or decimal — pricelist applies.
8. **Click "Create".** Toast confirms. The new order appears at the
   top of the Open list with status `Open`.

### Confirm the order

9. **Click the top order row** (`td.mat-column-number a`). The detail
   view opens.
10. **Click "Confirm".** A confirm dialog opens with an "Ordered (t)"
    field pre-filled with the requested tonnage.
11. **Adjust the tonnage if needed** (triple-click the input to select
    all, then type the corrected value).
12. **Click "Confirm" again** in the dialog. Status moves
    `Open → Confirmed`. The order leaves the Open list.

### Deliver the order

13. **Open the Confirmed sub-tab.**
14. **Open the order row** to enter delivery data.
15. **Click "Deliver".** Enter:
    - Actual delivery date (`dd.mm.yyyy`).
    - Actual tonnage delivered.
16. **Submit.** Status moves `Confirmed → Delivered` and the row
    shows a `check_circle` icon.
17. **Verify** the order no longer appears in the Open or Confirmed
    sub-tabs and is listed under Delivered.

## Expected result

- Order ends in `Delivered` with the actual delivery date and tonnage
  recorded.
- The order's row in the All orders view shows the `check_circle`
  icon.
- Inventory for the silo is decremented by the delivered tonnage.
- Billing line is created for the delivery (consumed downstream by
  [invoicing.md](invoicing.md)).

## Status transitions

```
Open ──Confirm──▶ Confirmed ──Deliver──▶ Delivered
   └─Cancel──────────────────────────────▶ Cancelled
```

`Cancelled` removes the order from the Open / Confirmed lists. It
does not generate a billing line.

## Failure modes

| Symptom | Likely cause |
| --- | --- |
| Grid throws "limit must be positive" | `localStorage` pagination keys missing. Run the seeding snippet from the test, or reload after the side nav has fully hydrated. |
| Silo autocomplete is empty | No silos for this tenant. Create one under Customers > Silos. |
| "Create" disabled | Required fields missing or date is in the past. |
| Order stuck in Open after Confirm | The Confirm dialog was dismissed without submitting. Re-open the order and confirm. |
| Delivered tonnage > Ordered tonnage | Allowed but logs a warning; double-check with the driver before saving. |

## Related features

- Order status surfaces on the customer's CRM record — see [crm.md](crm.md).
- Delivery generates an invoice line item — see [invoicing.md](invoicing.md).
- Per-ton price comes from the silo's contract pricing — see [pricelist.md](pricelist.md).
