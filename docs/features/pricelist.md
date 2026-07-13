# Price List

The pricelist defines the rental and energy tariffs that drive
offers, orders, and invoices for each device model. The validation
workflow walks a tenant admin through every device and asserts that
the configured prices match the published catalogue.

## Purpose

Keep per-device, per-tenant pricing accurate so that offers
([project-lifecycle.md](project-lifecycle.md)) and invoices
([invoicing.md](invoicing.md)) compute correctly without manual
overrides.

## Pre-conditions

- Role with pricelist access: super_user, head_of_operations, key_user.
- Tenant selected (canonical tests run on **SET**).
- The pricelist module is divided into three sub-modules — one per
  device family:
  - **Dehumidification** (`AD` / `EN` series)
  - **Warm air heaters** (`G`, `HZ`, `S` series)
  - **Warm water heaters** (`HW`, `SKV`, `V` series)

## Catalogue of validated devices

The current suite asserts the published prices for the following
models. Each has a dedicated `test_pricing_<model>_set.py` and an
artifact bundle under `docs/artifacts/pricing_<model>_set/`.

### Dehumidification

- `AD10`, `AD15`, `AD22`, `AD55`
- `EN280`, `EN400`, `EN900`
- `HW420`, `HW600`, `HW800`
- `SKV500`, `SKV800`, `SKV1100`, `SKV2200`
- `V40`, `V100`, `V300`, `V500`

Tests live under
[tests/pricelist_validation/dehumidification/](../../tests/pricelist_validation/dehumidification/).

### Warm air heaters

- `G200`, `HZ105`, `S50`, `S100`

Tests live under
[tests/pricelist_validation/warm_air_heaters/](../../tests/pricelist_validation/warm_air_heaters/).

### Warm water heaters

See [tests/pricelist_validation/warm_water_heaters/](../../tests/pricelist_validation/warm_water_heaters/).

## Steps (per device)

1. **Log in** ([login.md](login.md)).
2. **Select SET tenant.**
3. **Open Superadmin > Config.** The general settings page loads.
4. **Open Pricelist.** A category picker lists Dehumidification,
   Warm Air, and Warm Water.
5. **Pick the category** for the device under test (e.g. Dehumidification
   for AD10).
6. **Locate the device row.** Models are sorted alphanumerically; use
   the search input if the list is long.
7. **Inspect the configured prices.** Each row exposes:
   - Daily rental rate.
   - Weekly rate.
   - Monthly rate.
   - Energy tariff (`CHF/kWh`).
   - Setup fee (if applicable).
8. **Cross-check against the published catalogue** for the tenant.
   The Playwright tests embed the expected values inline and assert
   equality with the rendered cells.
9. **Edit if a mismatch is found.**
   - Click the row → "Edit".
   - Update the affected fields.
   - Save. A toast confirms.
10. **Re-run the validation test** for that model to confirm the
    correction.

## Expected result

- Every configured rate matches the published catalogue for the
  tenant.
- Downstream offers and invoices compute the expected totals — the
  end-to-end runs in [invoicing.md](invoicing.md) and
  [project-lifecycle.md](project-lifecycle.md) reuse these rates and
  would diverge from the embedded test expectations if pricing was
  off.

## Localisation

Pricelist labels are localised. Cross-locale rendering is exercised by
the language tests:
[docs/artifacts/language_english/](../artifacts/language_english/),
[docs/artifacts/language_german/](../artifacts/language_german/),
[docs/artifacts/language_french/](../artifacts/language_french/).
Currency formatting (`CHF`) is locale-aware (`1'234.56` in `de-CH`,
`1 234,56` in `fr-CH`).

## Failure modes

| Symptom | Likely cause |
| --- | --- |
| Test asserts mismatch on a single rate | Catalogue was updated but pricelist row was not — repeat step 9. |
| All rates for a category off by a multiplier | Tenant currency / VAT setting changed. Inspect Superadmin > Config > General. |
| Rate appears blank | A new field was added to the schema but not back-filled. Re-save the row. |
| New device missing from list | Add it via Pricelist > Add product; coordinate with engineering on the catalogue ID. |

## Running the validation tests

```bash
# Validate a single model
python3 tests/pricelist_validation/dehumidification/test_pricing_ad10_set.py --headless

# Validate the whole suite
python3 run_suite.py pricelist_validation
```

See [testing.md](testing.md) for the full runner.
