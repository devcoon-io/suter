# Tenant invoicing findings

Last verified: 15 July 2026 (staging)

The tenant invoice tests are self-contained. Each one creates a uniquely named
Warm Air project, supplies its own invoice issuer and device, advances that
same project through Ordered, Ready, and Active, adds approved billable time,
and generates a real invoice. They never select an existing project.

## Current result

The verified HAG self-contained run created project
`TenantInvoice_HAG_15_07_2026_00_38_49`, set its invoice issuer, and completed
the Ordered checklist. The project nevertheless remained Offered, so the test
correctly stopped before it could attach billable time or generate an invoice.
See `docs/artifacts/invoicing_e2e_hag/`.

The HAG defect is now a direct tenant-workflow failure: the project created by
the test does not transition to Ordered. The E4R, HKU, and EBR variants use the
same owned-project flow and will record their own configuration failures rather
than depend on existing data.
