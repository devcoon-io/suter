# Price List Selection — SILO-2039 / SUP-342

Automation for *"Option to enable price list items for selection in the equipment list or working
hours"*: each price-list position carries three flags — **Time Sheet** (`timeSheetWork`),
**Material List** (`materialListWork`), **Additional Services** (`additionalServiceWork`) — that
decide whether it can be picked in the matching project screen. Positions default to **off**.

A position with `graduation: daytime` holds **four price tiers**:

| index | band |
|---|---|
| 0 | Mo-Fr 08:00–18:00 |
| 1 | Mo-Fr 18:01–07:59 |
| 2 | Saturdays |
| 3 | Su & Holidays |

## The tests

| File | Asserts | Status after the 23.07.2026 deploy |
|---|---|---|
| `test_pricelist_flags_gate_pickers_set.py` | A position is offered under Time Sheet **only** when its flag is on. Forces off → absent, on → present, restores. | ✅ **pass** |
| `test_pricelist_flags_gate_all_pickers_set.py` | The same, for **all three** pickers at once — Time Sheet, Material List delivery, Additional Services — in both directions. | ✅ **pass** |
| `test_pricelist_dropdown_tenant_scope_set.py` | Every option offered belongs to the current tenant. | ✅ **pass** — newly fixed |
| `test_pricelist_text_replaces_reason_set.py` | With Reason removed, the services-invoicing row is described by the price list's invoice text, is invoiceable, and the Price List field is mandatory. | ❌ **fail** — the row reads `logbook.reasons.undefined <date>` |
| `test_pricelist_time_bands_set.py` | A working-hours record charges the tier matching the booked date/time. | ❌ **fail 4/5** — always charges tier 0 |
| `test_pricelist_enabled_coverage_all_tenants.py` | Every tenant has at least one Time-Sheet-enabled position. | ❌ **fail** — E4R 0/95, HKU 0/275 |

The failing three are regression guards for open defects and should go green as fixes land.

## Running

```bash
python tests/pricelist_selection/test_pricelist_flags_gate_pickers_set.py --headless
```

Each test writes `docs/artifacts/<slug>/<slug>.json` plus step screenshots. All are **read-only on
projects** — the working-hours dialog is filled and read but never saved, so no timesheet records
are created. Only `test_pricelist_flags_gate_pickers_set.py` mutates configuration (one flag), and
it restores it in a `finally` block.

## Preconditions

`test_pricelist_time_bands_set.py` needs the target position (`Assembly / disassembly WL`, DE
`Montage / Demontage WL`) to be **daytime-graduated with 4 tiers and enabled for Time Sheet**. It
reads the tiers from the price list rather than hard-coding them, so re-pricing is fine, but it
reports a skip if the position is not daytime-graduated or not enabled. Giving each tier a
**distinct** value (e.g. 110 / 135 / 140 / 150) makes a wrong tier impossible to miss — with
duplicated tier values a wrong pick can look correct.

## Gotchas encoded in `_pricelist_helpers.py`

Every one of these produced a **false result** during the investigation. They are handled in the
helpers; don't work around them in new tests.

1. **Never replay `/api/priceLists` with a token captured before a tenant switch.** Switching
   tenant mints a new JWT via `reLogin`; a stale token silently returns the *previous* tenant's
   list. This once "proved" that price lists were shared across all tenants — they are not.
   Use `capture_price_lists()`, which reads the response the app itself receives.
2. **Clicking a `mat-checkbox` host does nothing.** Click the inner `input[type=checkbox]` and then
   assert the class flipped. A run that reported "0/4 tiers correct" had simply never ticked the
   box — a void run, not a finding. `set_flags()` raises rather than continue.
3. **Never judge tenant scoping by label.** The API stores `description` as `{de, en, fr}` and the
   UI falls back when a translation is missing, so a tenant's own position and a foreign one can
   render under the *same* text. Judge by `_id` / `companyId` from
   **`/api/priceListsTimeSheetWork`** — that endpoint feeds the dropdown.
4. **The edit dialog can reopen with Price blank**, which disables Save. `set_flags()` re-enters
   the tier prices before saving.
5. **A lingering `.cdk-overlay-backdrop` swallows clicks on the tenant selector** —
   `clear_overlays()` / `select_tenant()` retry past it.
6. **Route keys are case-sensitive and inconsistent**: projects use `?navItem=ownCloud`, equipment
   uses `owncloud`. Don't guess — verify the dialog actually opened. `invoicing` and `materialList`
   are not route keys at all: both land on Overview, so the screen reads as empty when it simply is
   not open. Use `open_project_tab()`, which clicks the tab and pages the tab strip.
7. **Never verify a deployed change on a project that predates the deploy.** Its rows were written
   by the old build, so a stale Reason string reads exactly like a correctly-wired invoice text.
   `build_fresh_project()` builds one in-test; every test here uses it.
8. **Only a signed and confirmed timesheet entry reaches Invoicing → Service.** An entry that is
   merely saved never appears there, which is indistinguishable from "the position does not reach
   invoicing" — an easy false bug report.
9. **The Material List picker is scoped to the project's offer, not only to the flag.** Positions
   the offer agreed are offered there without `materialListWork`, by design (SILO-2039 #47693). An
   "unflagged ⇒ absent" assertion must first read `condition_descriptions()`. Note those rows render
   `invoiceText` while the pickers render `description` — different fields.

## Background

- The reported *"working hours shows 110 EUR"* was **not** a calculation error: the dropdown listed
  another tenant's position under the same name, so the wrong entry was selected. Root cause is
  covered by `test_pricelist_dropdown_tenant_scope_set.py`.
- The time-band defect is independent and will still under-charge every evening, Saturday and
  Sunday hour once the dropdown is filtered. Covered by `test_pricelist_time_bands_set.py`.
- `SUP-433` ("Preisliste nicht anwählbar … bei allen Mandanten") is the missing back-fill after the
  opt-in default shipped. Covered by `test_pricelist_enabled_coverage_all_tenants.py`.
- The 23.07.2026 deploy **removed the mandatory Reason (`formcontrolname="reason"`) select** from the
  working-hours dialog without wiring up its replacement, so the services-invoicing description — and
  the Abacus invoice title — degraded to the raw i18n key `logbook.reasons.undefined`. Covered by
  `test_pricelist_text_replaces_reason_set.py`. That removal also broke several tests outside this
  folder, which waited on the control; they now skip it when absent.

## Picker routes

Neither of the non-Time-Sheet pickers is behind an add button or a `navItem` key, which is why they
went untested for so long:

| Screen | How to open | Control |
|---|---|---|
| Time Sheet | `?navItem=timeSheet` → add | `mat-select[formcontrolname="priceList"]` |
| Material List delivery | Material List tab → **`local_shipping`** action | `mat-select[formcontrolname="staticWork"]` |
| Additional Services | Invoicing tab → Additional Services → add | `mat-select[formcontrolname="priceList"]` |
