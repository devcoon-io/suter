# Tenant Marketplace findings

Last verified: 15 July 2026 (staging)

## EBR Marketplace — no Warm Air catalogue inventory

The EBR Marketplace opens successfully and exposes the Warm air heaters
category, but the catalogue table reports `0 of 0`: no product rows are
available. The non-destructive catalogue test intentionally fails so inventory
provisioning is visible as a test recovery. Evidence is under
`docs/artifacts/marketplace_catalog_ebr/`.

The established SET-to-HAG, SET-to-E4R, and SET-to-HKU Marketplace transfer
templates are registered in the tenant expansion suite for their respective
target tenants.
