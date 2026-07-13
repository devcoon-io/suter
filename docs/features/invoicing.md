# Invoicing

Bills a customer for an active project. The flow spans energy meter
readings, timesheet entries, material consumption, and the final
invoice document — then advances the project to the Invoicing kanban
column.

## Purpose

Convert work performed on an Active project into a sent invoice with
correct line items, taxes, and accounting metadata, and reflect that
status everywhere downstream.

## Pre-conditions

- A project in **Active** stage with at least one assigned physical
  device (see [project-lifecycle.md](project-lifecycle.md)).
- Role with invoicing write access: super_user, head_of_operations,
  accounting.
- Tenant selected (these examples use **SET**).
- Customer record has a valid email and billing address — see
  [crm.md](crm.md).

## Sub-flows

The Invoicing module is the sum of five sub-flows. Each has its own
Playwright test.

| Sub-flow | Test | Artifacts |
| --- | --- | --- |
| Final energy confirmation | [test_final_energy_confirmation_set.py](../../tests/invoicing/test_final_energy_confirmation_set.py) | [final_energy_confirmation_set](../artifacts/final_energy_confirmation_set/) |
| Energy entries | [test_invoice_energy_set.py](../../tests/invoicing/test_invoice_energy_set.py) | [invoice_energy_set](../artifacts/invoice_energy_set/) |
| Timesheet | [test_invoice_timesheet_set.py](../../tests/invoicing/test_invoice_timesheet_set.py) | [invoice_timesheet_set](../artifacts/invoice_timesheet_set/) |
| Material list | [test_invoice_material_list_set.py](../../tests/invoicing/test_invoice_material_list_set.py) | [invoice_material_list_set](../artifacts/invoice_material_list_set/) |
| Invoice status / lifecycle | [test_invoice_status_set.py](../../tests/invoicing/test_invoice_status_set.py), [test_invoice_lifecycle_set.py](../../tests/invoicing/test_invoice_lifecycle_set.py) | [invoice_status_set](../artifacts/invoice_status_set/), [invoice_lifecycle_set](../artifacts/invoice_lifecycle_set/) |

## End-to-end steps

The canonical end-to-end run is
[test_invoice_lifecycle_set.py](../../tests/invoicing/test_invoice_lifecycle_set.py).
It starts from a fresh Warm Air project with one **S 150** device and
walks it to Invoicing. The artifact JSON
([docs/artifacts/invoice_lifecycle_set/invoice_lifecycle_set.json](../artifacts/invoice_lifecycle_set/invoice_lifecycle_set.json))
is the source of truth for step ordering.

1. **Log in** ([login.md](login.md)) and select **SET**.
2. **Create a Warm Air project** with one **S 150** device — see
   [project-lifecycle.md](project-lifecycle.md) "Create".
3. **Move project Offered → Ordered.** Complete the Ordered checklist.
4. **Assign a physical device** via drag-and-drop on the Devices tab.
   Reference: [project_lifecycle_assign_physical_device_set](../artifacts/project_lifecycle_assign_physical_device_set/).
5. **Move Ordered → Ready.** Complete the Ready checklist.
6. **Move Ready → Active.** The project is now billable.

### Record energy consumption

7. **Open Project > Energy tab.**
8. **Click "Add energy entry".** Required:
   - Reading date.
   - Counter value (kWh).
   - Tariff (auto-populated from the device's pricelist — see
     [pricelist.md](pricelist.md)).
9. **Submit.** The new entry appears in the energy ledger; the
   running consumption updates.
10. **Repeat** for every reading you need to invoice.

### Confirm final energy

11. **Click "Confirm final reading"** on the Energy tab. A modal asks
    for the closing counter value and date.
12. **Submit.** The project's energy is now locked for invoicing —
    the same flow captured in
    [final_energy_confirmation_set](../artifacts/final_energy_confirmation_set/).

### Add timesheet entries

13. **Open the Timesheet tab.**
14. **Click "Add entry"** per worker-day. Required: technician, date,
    hours, work type (regular / overtime / travel).
15. **Save.** Hours roll up to the invoice draft.

### Add material consumption

16. **Open the Material list tab.**
17. **Add line items.** Pick from the marketplace catalogue (see
    [marketplace.md](marketplace.md)) — quantity, unit price, and tax
    code are pre-filled.
18. **Save.** Material totals roll up to the invoice draft.

### Generate the invoice

19. **Open Project > Invoice tab.**
20. **Click "Generate invoice".** The PDF preview opens in a modal:
    - Header: invoice number, issue date, due date, customer block.
    - Line items: energy + timesheet + materials.
    - Footer: subtotal, VAT, total, payment instructions.
21. **Click "Confirm & send".** The invoice is finalised, assigned a
    sequential invoice number (`SET-INV-<yyyy>-<n>`), emailed to the
    customer address from CRM, and stored in the project's documents.
    The invoice status moves Draft → Sent.

### Advance the project

22. **From the project Overview, drag the card** from the Active
    kanban column to **Invoicing**. The transition checklist confirms
    that the invoice has been sent.
23. **Verify** the project now appears in the Invoicing column —
    asserted at the end of `test_invoice_lifecycle_set.py`.

## Expected result

- Invoice exists with status `Sent`, visible under
  Project > Invoice and under Accounting > Invoices.
- Customer received the PDF by email.
- Energy ledger for the project is locked.
- Project sits in the **Invoicing** kanban column.

## Invoice status transitions

`Draft → Sent → Paid` (operator marks Paid after reconciliation) or
`Draft → Sent → Cancelled` (creates a credit note).
Each transition is asserted by [test_invoice_status_set.py](../../tests/invoicing/test_invoice_status_set.py).

## Failure modes

| Symptom | Likely cause |
| --- | --- |
| "Generate invoice" disabled | Final energy reading not confirmed, or no billable lines. |
| Invoice number not allocated | Tenant sequence misconfigured — escalate. |
| Email not delivered | Customer email missing or invalid in CRM (see [crm.md](crm.md)). |
| Wrong tariff | Pricelist for the device is stale — refresh via [pricelist.md](pricelist.md). |
| Project will not move to Invoicing | Invoice not in `Sent` state. |

## Related features

- Energy values come from the device assignments set up in
  [project-lifecycle.md](project-lifecycle.md).
- Material lines reference catalogue items from [marketplace.md](marketplace.md).
- Unit prices come from [pricelist.md](pricelist.md).
- Recipient email comes from [crm.md](crm.md).
