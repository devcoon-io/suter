# Tenant project-creation findings

Last verified: 15 July 2026 (staging)

The project-creation matrix covers Dehumidification, Hot Water, Sales, and
Warm Air for HAG, E4R, HKU, and EBR. Each test verifies the complete path from
tenant selection to a visible offer number.

| Tenant | Dehumidification | Hot Water | Sales | Warm Air |
| --- | --- | --- | --- | --- |
| HAG | Pass | Pass | Pass | Pass |
| E4R | Pass | Pass | Pass | Pass |
| HKU | Blocked: no equipment | Pass | Pass | Pass |
| EBR | Blocked: no customers | Blocked: no customers | Blocked: no customers | Blocked: no customers |

## Staging defects found

1. **HKU / Dehumidification — missing equipment.** The proposal reaches the
   Create action after a customer is selected, but the application displays
   `The project doesn't contain any equipment. Please add equipment first to
   continue.` There is no equipment automatically attached by the configured
   Dehumidification proposal path. See the final screenshot and result report
   in `docs/artifacts/create_offer_dehum_hku/`.
2. **EBR / Dehumidification, Hot Water, Warm Air — no project customers.** The
   customer control opens but exposes no selectable `mat-option`, leaving Create
   disabled. This is tenant data/configuration, not a selector failure. See
   `docs/artifacts/create_offer_dehum_ebr/`,
   `docs/artifacts/create_offer_hotwat_ebr/`, and
   `docs/artifacts/create_offer_warmair_ebr/`.
3. **EBR / Sales — no project customers.** After completing the Sales wizard,
   the project customer control opens with no selectable option, matching the
   other EBR applications. See `docs/artifacts/create_offer_sales_ebr/`.

The tests intentionally remain failing for these defects, so a configuration
fix will be visible as a real regression-test recovery rather than being masked
as a skipped check.
