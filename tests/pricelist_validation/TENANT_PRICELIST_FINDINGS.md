# Tenant price-list findings

Last verified: 15 July 2026 (staging)

## HAG AD10 price-tier flow — missing proposal template

The HAG variant of the AD10 price-tier test created a Sales proposal and then
could not select the `Dehumidifier` template required to add an Adsorption
dryer 1.0 and validate its 76-day rental tiers. This is a tenant template
configuration gap, not a comparison mismatch. Evidence is under
`docs/artifacts/pricing_ad10_hag/`.
