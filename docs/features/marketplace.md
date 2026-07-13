# Marketplace

The Marketplace tracks the physical equipment available across all
tenants. Equipment can be **browsed** within a tenant or **transferred**
between tenants when one site needs a device that is sitting idle at
another.

## Purpose

Maintain accurate, cross-tenant visibility into the physical fleet
(warm air heaters, warm water heaters, dehumidifiers, etc.) so
operations can rebalance gear without leaving the web app.

## Pre-conditions

- Role with marketplace access:
  - **Read** (browse): any role with a sidebar entry for Marketplace
    (super_user, head_of_sales, head_of_operations, sales,
    project_lead, key_user, supplier_user). Confirmed by
    [test_supplier_user_market_place_access.py](../../tests/auth_and_login/supplier_user/test_supplier_user_market_place_access.py).
  - **Transfer** (write): super_user, head_of_operations.
- Source and destination tenants are both active.
- At least one piece of equipment exists in the source tenant.

## Browse equipment

1. **Log in** ([login.md](login.md)).
2. **Select a tenant.** Marketplace listings are scoped per tenant.
3. **Open Marketplace** from the side nav. It is divided into
   sub-pages by category:
   - Warm air heaters
   - Warm water heaters
   - Dehumidifiers
   - Silos / tanks
4. **Pick a category.** The grid lists products with current
   stock-on-hand, assignee, and last movement.
5. **Open a row** to see device-level detail: serial numbers, location,
   maintenance history.

## Transfer equipment between tenants

This is the load-bearing flow. There are six end-to-end tests, one per
destination tenant — all originate from **SET**:

| Destination | Test | Artifacts |
| --- | --- | --- |
| DIV | [test_marketplace_transfer_set_to_div.py](../../tests/marketplace/test_marketplace_transfer_set_to_div.py) | [marketplace_transfer_set_to_div](../artifacts/marketplace_transfer_set_to_div/) |
| E4R | [test_marketplace_transfer_set_to_e4r.py](../../tests/marketplace/test_marketplace_transfer_set_to_e4r.py) | [marketplace_transfer_set_to_e4r](../artifacts/marketplace_transfer_set_to_e4r/) |
| HAG | [test_marketplace_transfer_set_to_hag.py](../../tests/marketplace/test_marketplace_transfer_set_to_hag.py) | [marketplace_transfer_set_to_hag](../artifacts/marketplace_transfer_set_to_hag/) |
| HKU | [test_marketplace_transfer_set_to_hku.py](../../tests/marketplace/test_marketplace_transfer_set_to_hku.py) | [marketplace_transfer_set_to_hku](../artifacts/marketplace_transfer_set_to_hku/) |
| SUD | [test_marketplace_transfer_set_to_sud.py](../../tests/marketplace/test_marketplace_transfer_set_to_sud.py) | [marketplace_transfer_set_to_sud](../artifacts/marketplace_transfer_set_to_sud/) |
| SUR | [test_marketplace_transfer_set_to_sur.py](../../tests/marketplace/test_marketplace_transfer_set_to_sur.py) | [marketplace_transfer_set_to_sur](../artifacts/marketplace_transfer_set_to_sur/) |

### Steps

1. **Log in** as super_user (or any role with transfer permission).
2. **Select SET tenant** from the side-nav dropdown.
3. **Open Marketplace > Warm air heaters.** Any product category
   with available inventory works; the canonical tests use warm air
   heaters.
4. **Open the first product row.** The detail page lists individual
   physical devices.
5. **Clear existing assignees.** For each device row, open the row
   action menu and remove the current assignment. Without this step
   the destination tenant cannot receive a fresh assignment.
6. **Assign to the destination tenant's user.** In the
   "Assign to" picker, search for the destination tenant's
   representative (e.g. `EFR` user for E4R, `HAG` user for HAG).
   Pick the user.
7. **Click "Save".** A toast confirms the transfer. The product
   disappears from SET's Warm air heaters listing (or its quantity
   decrements).
8. **Switch tenant** to the destination (e.g. **E4R**) via the
   side-nav dropdown.
9. **Open Marketplace > Warm air heaters** on the destination
   tenant. The transferred item is now visible in the listing.

## Expected result

- Source tenant: product no longer assigned / quantity decremented.
- Destination tenant: same product appears, assigned to the chosen
  user, with movement history showing the transfer.
- Marketplace stock counts in both tenants are consistent with the
  underlying device records.

## Failure modes

| Symptom | Likely cause |
| --- | --- |
| "Save" disabled | Existing assignee still attached. Repeat step 5. |
| Item missing on destination after save | The destination user is not in the destination tenant. Pick a user whose primary tenant matches the target. |
| Quantity mismatch | A concurrent transfer ran on a different device of the same product. Refresh and reconcile. |
| Supplier_user sees write controls | Permission regression — supplier_user must be read-only. Re-run [test_supplier_user_market_place_access.py](../../tests/auth_and_login/supplier_user/test_supplier_user_market_place_access.py). |

## Related features

- Devices transferred here are the same devices assigned to projects
  in [project-lifecycle.md](project-lifecycle.md)
  (`project_lifecycle_assign_physical_device_*`).
- Material lines in [invoicing.md](invoicing.md) reference catalogue
  items maintained on the marketplace.
- Stock movement uses unit prices from [pricelist.md](pricelist.md).
