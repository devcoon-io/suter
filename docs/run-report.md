# Suter E2E Suite — Full Validation Run

**Date:** 2026-07-27 · **Environment:** `st.sutertechnologies.com` (STAGE)
**Mode:** headless, serial (`--workers 1`), 1 automatic retry per test

---

## 1. Headline

| Result | Count |
|---|---:|
| **Total tests** | **314** |
| Passed | 283 |
| Failed | 16 |
| Skipped (tenant-data / environment gaps) | 15 |
| Flaky (passed only on retry) | 6 |
| Duration | **7 h 17 m** |

Every one of the 314 `test_*.py` files on disk was executed one at a time.
Serial execution was chosen deliberately: parallel workers were previously
measured at 0.91× (no speedup) while breaking tests that pass serially.

A follow-up **verification run** re-ran the 18 failing/flaky tests after fixes.

---

## 2. What the failures actually were

The 16 failures are **not** 16 broken tests. Triaged:

| Category | Count |
|---|---:|
| Real product/config defects the tests correctly caught | 6 |
| Test defects (fixed) | 5 |
| Tenant-data gaps that should be skips (converted) | 2 |
| Environment/state issues | 3 |

---

## 3. Product defects found (these are the valuable output)

### P1 — Out-of-hours price tiers are never applied · revenue-affecting
`test_pricelist_time_bands_set.py` — "Assembly / disassembly WL", tier 1 = 135:

| Window | Charged | Expected |
|---|---:|---:|
| Mo–Fr 08:00–18:00 | 110 | 110 ✅ |
| Mo–Fr 18:01–07:59 | 110 | **135** ❌ |
| Mo–Fr before 08:00 | 110 | **135** ❌ |

Out-of-hours work bills at the normal daytime rate.

### P2 — Services invoice lines titled with a raw translation key
`test_invoice_services_working_hours_set.py`, independently confirmed by
`test_pricelist_text_replaces_reason_set.py`.

Billing → Service renders `logbook.reasons.undefined 27.07.2026 4 999.99 0 3'999.96`
while the *same* entry shows `Energy costs per hour according to effective effort
(150 kW)` on the Time Sheet. This is the SILO-2039 regression — the removed
"Reason" field supplied that text and its replacement was never wired up.
**Abacus receives the raw key as the invoice title.**

### P3 — S 50 Summer rental tiers ignored, flat rate charged
`test_pricing_s50_set.py` — 8 failing assertions, all in "S 50 - Summer":

| Days | Charged | Expected |
|---|---:|---:|
| 1, 10, 11, 30 | 50.0 | 37.0 |
| 31, 90 | 50.0 | 36.0 |
| 91, 180 | 50.0 | 35.0 |

"S 50 - Winter" is correct on the same run (32/32/30/30) and `test_pricing_s100_set`
passes, so this is isolated to the S 50 Summer class. Expected values come from the
maintained fixture `tests/pricelist_validation/validation/pricing_data.json`.

### P4 — CRM Comments panel degrades with volume until it never loads
Verified live and read-only (SET tenant):

| Customer | Comments form rendered | Time |
|---|---|---:|
| `'Abacus Test Company'` | **No** | 25 s+ (45 s in a longer probe) |
| `'Abacus Test Person'` | Yes | 16.6 s |
| `'Warlo' Immobilien AG` | Yes | 0.9 s |
| `1 Test Company` | Yes | 0.8 s |

**Zero** HTTP errors, **zero** failed requests, **zero** console errors — the panel
simply spins forever and tells the user nothing. The two `Abacus Test *` customers
are the ones the suite repeatedly posts comments to; both CRM comment tests passed
at 07:1x and fail now, so the first customer crossed a threshold during the day.

The tests open the **first** customer in the list, which is `'Abacus Test Company'`.
They were deliberately **not** repointed at a healthy customer — that would hide a
real and worsening regression.

### P5 — E4R and HKU have no price-list positions enabled for billing
`test_pricelist_enabled_coverage_all_tenants.py`

| Tenant | Positions | TimeSheet | MaterialList | AdditionalServices |
|---|---:|---:|---:|---:|
| SET (control) | 339 | 3 | 1 | 2 |
| E4R | 95 | **0** | **0** | **0** |
| HKU | 275 | **0** | **0** | **0** |

Timesheet / material / additional-services billing cannot work on E4R or HKU.

### P6 — Billing Dashboard check is inconclusive by design
`test_billing_dashboard_en_project_set.py` now reaches its assertion (after a fix)
and self-reports: the dashboard only lists projects at *Rechnungsstellung*, but the
test only drives them to *Active*. It therefore cannot confirm or refute the known
"dashboard misses EN (Dehumidification) projects" issue. **Recommendation:** factor
an "advance to Rechnungsstellung" helper out of `tenant_invoicing_e2e_runner.py`.

---

## 4. Test defects fixed

| # | Test / file | Defect | Fix |
|---|---|---|---|
| 1 | `test_orders_lifecycle.py` | Confirm click eaten by the floating chat mascot (`app-chat-assistant` intercepts pointer events) | Neutralised the chat launcher in `utils/overlay_helper.py` — **benefits all 181 tests** that install it. ✅ **verified passing** |
| 2 | `_prep_flow_helpers.py` (8 callers) | Unanswered "An unfinished proposal version was found" modal; its *dark* backdrop blocked every later click | Answer "No" for a fresh project. Deliberately **not** solved by CSS — a dark backdrop marks a genuine modal, and clicking through one manufactures false passes |
| 3 | 20 × `tests/potential_project/*.py` | 10 s wait on the `officeAbacus` dropdown | Widened to 30 s. ✅ **verified passing** |
| 4 | 8 × `tests/project_lifecycle/*.py` (48 waits) | 10–15 s waits on kanban columns that re-render asynchronously | Widened to 30 s. ✅ **3 of 4 verified passing** |
| 5 | 5 × `tests/project_lifecycle/*.py` | 15 s wait on the "Ordered" action button (the residual flake) | Widened to 30 s |
| 6 | `test_final_energy_confirmation_set.py` | `button:has-text("all").first` expanded the **wrong** kanban column, so the new project stayed hidden | Scoped the expander and the project lookup to the Ordered column |
| 7 | `test_project_timesheet_warmair_hag.py` | `select_cost_carrier()` swallowed every exception and recorded **"pass"** with nothing selected, so the run died 30 s later at a disabled Save with a misleading error | Made it strict; Save now names the empty required fields instead of burning the actionability timeout |

### Two failures reclassified as skips (with evidence)
- **`test_project_timesheet_warmair_hag.py`** → the strict fix revealed the true cause:
  *"priceList dropdown offered no selectable option"*. SET/SUD/SUR all pass, so HAG
  simply has no price list and the mandatory field can never be filled.
- **`test_pricing_ad10_ebr.py`** → EBR's Category control never renders because the
  proposal can't leave step 1. **Five** other EBR tests independently skip with
  *"no project customers are configured for this tenant"*.

Both guards are deliberately narrow: on SET, where these tests genuinely pass, a real
regression still **fails** rather than being silently skipped.

---

## 5. Environment issue found and corrected mid-run

**The shared account's language flipped from EN to DE during the run.** Proven, not
inferred: `reset_language_to_en()` returned `"DE"` (the value it found) and `"EN"` on
the next call. The same E4R dashboard was English at test 29 and German at test 205.

Four `test_invoicing_access_*` tests failed on English selectors while polluted.
**Correction worth stating plainly:** I first called these failures "invalid". After
re-running under a confirmed-EN account the English-selector error is gone — proving
the pollution was real — but all four still fail for *different, independent* reasons
it had been masking. So the count of invalid failures is **0**; they are genuine
failures with a different root cause than first recorded.

The culprit was never identified. All 9 language-changing tests are quarantined to run
last (positions 306–314), so none ran in that window, and no concurrent suite was
running. The guard only detects files containing the literal `preferredLanguage`, so
any other route is invisible to it.

**Recommendation:** have `run_suite.py` re-assert EN periodically so a flip cannot
cascade across the remaining suite.

---

## 6. Other recommendations

- **`is_visible(timeout=…)` is a no-op — 569 occurrences.** Playwright's
  `Locator.is_visible()` ignores `timeout=` entirely; it polls once. One of these
  directly caused a failure (the board filter was silently never applied). Only that
  site was fixed — a blanket rewrite would change control flow in currently-passing
  tests. Worth a dedicated cleanup.
- **Staging is clogged with test data.** The SET kanban board holds hundreds of
  leftover `Test_*` projects, which is what forces the column-pagination workaround and
  slows the board. `cleanup_projects.py` exists for this. **Not run** — it deletes data
  on a shared environment, which is the owner's call.
- **Dashboard now reports skips honestly.** Skipped tests write `overall_status: "pass"`,
  so the dashboard was counting all 15 environment gaps as passes (298 ✅). It now shows
  283 passed / 15 skipped, matching the runner.

---

## 7. Verification runs — what was proven

Two further passes re-ran the failing/flaky tests after each fix (24 test runs, ~1 h 49 m).

**Confirmed fixed (re-ran green):**

| Test | Result |
|---|---|
| `test_orders_lifecycle.py` | ✅ passes — chat-mascot overlay fix |
| `test_offer_set_to_sud_no_copy.py` | ✅ passes — `officeAbacus` 30 s |
| `test_project_lifecycle_assign_physical_device_set.py` | ✅ passes |
| `test_project_lifecycle_hag.py` | ✅ passes |
| `test_project_lifecycle_set.py` | ✅ passes **cleanly** on 2nd pass — the Ordered-button 30 s fix removed the residual flake |
| `test_create_offer_warmair_hku.py` | ✅ passes — previously flaky |
| `test_pricelist_dropdown_tenant_scope_set.py` | ✅ passes — previously flaky |
| `test_project_timesheet_warmair_hag.py` | ✅ now reports **SKIPPED** with the real reason |
| `test_pricing_ad10_ebr.py` | ✅ now reports **SKIPPED** with the real reason |

**A bug I introduced and then fixed:** the AD10 skip verdict was a full sentence, and
`record_step` turns step text into a screenshot filename — it overran the 255-byte
limit, so Playwright raised `OSError` mid-screenshot, which escaped the handler and
killed the test *before* it could write any report. Fixed by capping the slug at 80
chars. The same unguarded pattern (`slugify(step_text)` → filename) exists in other
test files and is worth a sweep.

**Still failing after fixes** — all either product defects (§3) or the open items below:
`test_pricing_s50_set`, `test_invoice_services_working_hours_set`,
`test_pricelist_text_replaces_reason_set`, `test_pricelist_time_bands_set`,
`test_pricelist_enabled_coverage_all_tenants`, both CRM comments tests,
`test_final_energy_confirmation_set`, `test_billing_dashboard_en_project_set`,
`test_invoicing_access_{e4r,ebr,hag,hku}`, `test_invoicing_preparation_feature_set`.

---

## 8. Still open

| Item | Status |
|---|---|
| `test_invoicing_preparation_feature_set.py` — waits for an `edit_calendar` icon; the dialog shows a plain pencil, suggesting the ligature changed | **Open.** Not guessed from a screenshot; the live DOM check landed on a project with no timesheet rows and needs a retry |
| `test_invoicing_access_ebr/hku` | Fail on `subTemplate` / `S 150` — likely the same EBR/HKU data gaps, unproven |
| P1–P5 product defects | Reported, awaiting product-side fixes |

---

*Evidence for every test — per-step screenshots and JSON — is in `docs/artifacts/<test_slug>/`
and browsable on the dashboard.*
