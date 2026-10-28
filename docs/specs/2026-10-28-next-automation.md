# Automation specs, 2026-10-28 (Largo to Nacho)

Nine specs in three areas. Each was read from Jira (ticket and comments), checked against `origin/staging`
(fetched as romanastarios on 2026-10-28), and walked on staging where a live step was needed.
Walkthrough video and screenshots: `docs/artifacts/specs-2026-10-28/`.

## Rules for every spec

- Staging only (`https://st.sutertechnologies.com`). `utils/prod_guard` blocks prod once any utils module is imported.
- Never DIV. Never production. No Jira writes. No git commits.
- Test data names start with `QA_<ticket>_` and stay at 35 characters or fewer (the project name is cut silently).
- Every run lists what it created (project id, Abacus project number, billings with abacusIds) in its result JSON, or deletes it.
- No runs between 01:45 and 05:59 Kyiv time.
- Customers: always via `utils/customer_helper` (the first SET customer is credit check RED).
- Time sheets that get invoiced: book on Reto Kaeser (see staging-data-gaps).
- Open projects by id (`utils/project_nav`), never by hunting cards on the board.

## Shared read-back endpoints (all GET with the logged-in token, `Authorization: Bearer <localStorage token-staging>`)

| What | Endpoint | What it proves |
|---|---|---|
| Lines actually booked in Abacus | `/api/billings?id=<projectId>` | One doc per invoice: `records[]` (text, service, quantity, count, price, discount, startDate, endDate, date, costCenter, costElement, section, article, priceList) and `abacusIds[]`. These are exactly the lines sent to Abacus ProjectBooking. One booking per record, so `len(abacusIds) == len(records)` on a clean invoice. |
| One invoice | `/api/billing?id=<billingId>` | Same, one doc. |
| Abacus project address fields | `/api/projectAbacusFindOne?id=<abacusProjectNumber>` | Reads the project back from staging Abacus. Returns only `ownerAddress, insuranceAddress, billingAddress, customerAddress, billingContact, customerContact` (strings). No payment term, no start date. |
| Project | `/api/project?id=<projectId>` | `abacusId`, `dontUseAbacus`, `startDate`, `customer.abacusId`, `billingAddress.abacusId`. |
| Offer versions | `/api/proposalsByProject?id=<projectId>` | `paymentTerm {_id, name, abacusId}`, `offerLanguage`, `objects[].equipments[]`. |
| Deliveries and returns | `/api/materialListLogs?id=<projectId>&date=` | `state` deliveries/returns, `approval`, `isInvoiced`, `abacusId`, `abacusIdTax`, `abacusIdSpareParts`, `billable`, `countToPay`, `services[]`, `recordServices[]`. |
| Delivery-note services in tenant | `/api/priceListsDeliveryNoteServices` | Price lists with "Lieferschein Relevant" ticked. |
| Rental stop | `/api/rentalSchedule/<projectId>`, `/api/rentalStopStatus/<projectId>` | Rows per delivered device, pauses, `billedUntil` per device, `pricing[device][0].basis.dayPrice`, `isEditable`. |
| Company | `/api/company` | `alias` (check after every tenant switch), `paymentTerms[]`. |

Capture a POST body or response with `page.expect_response` on the URL (pattern used in `qa_runs/silo2324_r2_invoice.py`).

---

## Area 1: Abacus invoice transfer fields

### SILO-2313 Invoice address sent to Abacus (Done)

**What was asked:** the invoice must go to the billing address, not the customer. Ivan kept the mapping
(`CustomerAddressNumber` = project billing address, `InvoiceAddress` = project customer) and said the rest is
Abacus form configuration. So the app side to guard is: both address numbers reach the Abacus project, and stay in step
with the project.

**Automatable: yes**, through `projectAbacusFindOne`. What the Abacus invoice form prints is not readable (Abacus UI only).

- Role: `super_user`. Tenant: SET. Control: SUR (same mandant 8879). HAG (8890) as optional third.
- Data:
  - A QA project with an Abacus project number. Build one with `build_active_project_with_timesheet` (cut after Ordered is enough; the Abacus project is created on Ordered when the profit centre uses Abacus).
  - Customer `'Abacus Test Person'` (abacusId 15237). Second address `'Abacus Test Company'` (abacusId 15238). Both exist in SET staging Abacus. 15238 is credit check RED, which does not matter for a billing address.
- Steps (walked 2026-10-28 on QA2156R3O, 6ae17878c213d19779c20262, Abacus 11302593):
  1. Open `/projects/kanbanBoard/<pid>?navItem=overview`. Refresh button = `button:has(mat-icon:text-is("autorenew"))` (only when the project has an abacusId). In sync = disabled.
  2. Edit = `button:has(mat-icon:text-is("edit"))`. The form is inline (`app-project-edit`), not a dialog.
  3. Fill `input[formcontrolname=billingAddress]` with `Abacus Test Company`, click `mat-option:has-text("Abacus Test Company")`.
  4. `app-project-edit button:has-text("Save")`. A confirm can appear: "Are you sure? Device ... has already been scheduled in ..." (double-booking warning). Click `mat-dialog-container button:has-text("Ok")`.
  5. Expect PUT `/api/project` 200, then an error snackbar "ABACUS data is outdated" and the refresh button enabled. (Saving does not push addresses to Abacus; the overview compares and tells you.)
  6. Click refresh. Expect POST `/api/projectAbacusSynchronizeOne` 200 with body `"updateProject done"`, then the button disabled again.
- Expected read-back after step 6: `GET /api/projectAbacusFindOne?id=<abacusId>` returns `billingAddress == "15238"` and `customerAddress == "15237"` (strings). Seen on staging: exactly that.
- Also assert the app side: `GET /api/project` has `billingAddress.abacusId == 15238`, `customer.abacusId == 15237`.
- Negative that can fail: before step 6, `projectAbacusFindOne` still returns `billingAddress == "15237"` (proves the read-back is live and not echoing the app).
- Cleanup: set the billing address back to `Abacus Test Person`, Save, Ok, refresh, assert both "15237". (Done this way on 2026-10-28.)
- Gaps: E4R has no staging Abacus mandant (99200), so no Abacus project there. HKU/EBR share 99100; EBR customers are all RED (no project past Offered).

### SILO-2311 Payment term sent to Abacus (Done)

**What was asked:** the offer's payment term ("Zahlungskondition") must reach the Abacus project, also after it changes.

Code on staging (`fabb7ef83`): `PaymentTermNumber = proposal.paymentTerm.abacusId` is sent
(a) on Ordered (`createProject`), (b) on the Overview refresh button (`updateProject`, latest offer version),
(c) fire-and-forget when a new offer version is saved, but only if the project has an abacusId and `dontUseAbacus` is false.
Errors in (c) are only logged on the server.

**Automatable: partly.** The payment term cannot be read back: `projectAbacusFindOne` has no payment term field and the
app stores nothing about the send. What can be proved:

- Role: `super_user`. Tenant: SET.
- Data: QA project at Ordered or later with an Abacus project number. SET payment terms (`/api/company` `paymentTerms`): "30 Tage netto" abacusId 1, "10 Tage netto" 2, "60 Tage netto" 3, "15 Tage 2%, 30 Tage netto" 11, and others.
- Steps:
  1. Wizard step 2 (`app-payment-term` panel on the offer): expansion panel "Payment term: <name>", `mat-select` inside it. Pick "10 Tage netto". Create, go to Ordered.
  2. Assert `GET /api/proposalsByProject?id=<pid>` latest version `paymentTerm.abacusId == 2`, and Ordered gave the project an `abacusId` (createProject succeeded with that term).
  3. Proposal tab: change the term on a new version to "60 Tage netto" and save. Assert the new version stores abacusId 3.
  4. Overview refresh button. Assert POST `/api/projectAbacusSynchronizeOne` 200 `"updateProject done"` (that request carries `PaymentTermNumber: 3`; an unknown number would make Abacus reject the whole update).
- Expected: stored term = picked term at every step; Ordered and refresh succeed.
- Not provable here: that Abacus shows the new term. Final check needs the Abacus UI (Roman has a user; see the ticket comments 13.10 to 21.10). Say so in the test report, do not claim it.
- Trap: projects built with "Use Abacus" unticked at Ready get `dontUseAbacus: true` (both QA2156R3 projects have it), so step 3 never sends anything by itself. Only the refresh button (step 4) sends then. Keep step 4 in the test.
- Cleanup: none needed beyond listing the project.
- Prior manual evidence: `docs/artifacts/silo2311_r2/`.

### SILO-2371 EBR article name on Abacus lines (Acceptance, no code change)

**What was asked:** EBR invoices in Abacus should show the article (EBR article numbers). Ivan: the app already sends it in the
line text; the rest is the Abacus invoice form.

What the app sends per line (`createBillingReport`): `ServiceCode` = service (Leistungsart), `Text` = first 80 characters
(77 + "..." when 80 or longer), full text in `TextPlain.TextExternal`, `FreeNumber1` price, `FreeNumber2` discount,
`_USERFIELD1` count, `_USERFIELD2/3` start and end date. The article number is not a separate field: it is the first word of
the text (`priceStructure.withArticleNumber`), and also stored as `record.article`.

**Automatable: partly (read-only on existing EBR data).** A fresh EBR invoice cannot be made on staging: every EBR customer is
credit check RED, so the project is a prepayment project and stays before Active (prepayment lines carry no article).

- Role: `super_user`. Tenant: EBR (switch to "Energie Bringer GmbH", assert `/api/company` alias EBR).
- Data: existing EBR project "Test Rechnungswesen Abrechnung", id `6a9e5d508d6fa9935b2333b8` (not QA data: read only, never invoice it).
- Steps: `GET /api/billings?id=6a9e5d508d6fa9935b2333b8`.
- Expected, for every record with a non-empty `article`:
  - `text` starts with `article + " "`, e.g. article `EBHZ0150MW`, text `EBHZ0150MW Monthly rent HZ 150 Extension per week` (newest invoice, 4 lines, 4 abacusIds).
  - `len(abacusIds) == len(records)` for every invoice that has records.
  - Text rule: a record text of 80+ characters would reach Abacus as `text[:77] + "..."`; compute and report the Abacus `Text` per line so a human can compare with the Abacus invoice.
  - Older invoices (Sept) have German texts with the same article prefix; there is also one empty invoice (no records, no abacusIds), not an error.
- Optional live part when a non-RED EBR customer exists one day: build an EBR project, deliver, invoice, and assert the same rule on the new billing. Until then raise `TenantDataGap` via `utils/data_gaps.all_customers_red`.
- Not provable: what the Abacus invoice form prints.

### SILO-2327 Failed Abacus transfer books part of the lines, retry books them twice (Done)

Fix on staging (`ba01f3558`):
1. Changing the project start date pushes it to Abacus (`Status2`, the Abacus "Rapportieren" date). If Abacus refuses, the PUT `/api/project` response carries `abacusStartDateSyncError` and the UI shows "The project was saved, but Abacus did not accept the new start date: ...".
2. Before anything is sent, lines dated before the project start are refused: HTTP 400, `code: "billingBeforeProjectStart"`, text "The invoice was not created: these lines are dated before the project start date (<date>). Abacus would reject them, so nothing was sent." plus one line per position (max 10, then "... and N more") and the hint "Set the project start date to <date> or earlier ...".
3. If Abacus rejects a line mid-way, all lines already booked are deleted again (`code: "abacusBookingFailed"`, status 500, "Abacus rejected line X of Y ...", `leftInAbacusIds`).

Record `date`: equipment and energy lines = invoice "until" date; work lines = time sheet date; additional services = service date.

**Automatable: partly.** (1) and (2) yes. (3) needs a forced Abacus failure in the middle of a booking batch; that is not safe
or repeatable on staging, and it is covered by the API unit tests in the app repo (`api/test/abacusBookingRollback.test.js`,
`projectStartDate.test.js`). Do not try to provoke it.

- Role: `super_user`. Tenant: SET. Control: SUR.
- Data: fresh Active QA project with a time sheet line (builder `build_active_project_with_timesheet`), no invoice yet.
- Steps for (1), walked 2026-10-28 on QA2156R3O:
  1. Overview, edit, fill `input[formcontrolname=startMomentDate]` with a new date (DD.MM.YYYY), Tab, Save, Ok on the double-booking confirm if it shows.
  2. Expect PUT `/api/project` 200 and no `abacusStartDateSyncError` in the response body; `GET /api/project` returns the new `startDate`. Seen: 03.08 to 04.08 and back, no error.
- Steps for (2):
  1. Note `n0 = len(GET /api/billings)`.
  2. Set the project start date to the day after the time sheet date (and after today's invoice-until date), save.
  3. Invoicing tab, Preparation (first invoice), set the billing Date to today, Invoice, Ok.
  4. Expect POST `/api/billing` 400 with `code == "billingBeforeProjectStart"`; message lists the time sheet line with its date. UI shows the error snackbar.
  5. Expect `len(GET /api/billings) == n0` (nothing booked, nothing saved).
  6. Set the start date back to the real start, save, assert no `abacusStartDateSyncError`.
  7. Invoice again. Expect 200; new billing has `len(abacusIds) == len(records)`, and no record `date` before the project start.
- Safe check for the duplicate symptom (the customer's real complaint): after step 7, every `(section, priceList, startDate, endDate)` appears once across all billings of the project.
- Not walked live: steps (2).3 to (2).7. First run must confirm that the invoice date picker accepts a date before the project start; if it does not, keep the billing date and move the start date after it instead.
- Gap: a time sheet must be on Reto Kaeser or staging Abacus refuses the work line for a different reason ("not employed"), which is a data gap, not this bug.
- Cleanup: the project stays as QA data; list project id, Abacus number, billings and abacusIds.

---

## Area 2: Rental stop ("Mietstopp")

### SILO-2156 Rental stop (Acceptance)

On `origin/staging` (merge `461385e20`, contained; estimate fixes deployed 27.10). Manual round 3 PASS on 28.10.

**Automatable: yes.** Everything is in the app and its API; Abacus only receives the resulting lines, read back via `/api/billings`.

- Roles: `super_user` builds; `key_user` and `accounting` can edit; `sales`, `project_lead` (not the project's lead) and `head_of_operations` are read only (403 on write, `.read-only-hint` in the tab).
- Tenants: SET (new invoicing engine). Control: SUD (prices in EUR, other day price).
- Data: fresh Active project with a heater (S 150) and a silo, plus one peripheral with stock (SET `QA-PERI-1..3`, `utils/delivery_helper`). Delivery dated 01.10 (or any past date ≥ 20 days ago), billing date = delivery date, transport not billable. Builder used in r3: `qa_runs/silo2156_r3_build.py` (cuts `build_active_project_with_timesheet` before the time sheet). Then on Rental Equipment (`sideBar=equipment`) press Auto create and Ok, or Rental Equipment bills 0.00.
- UI:
  - Overview toggle `.rental-stop-management mat-slide-toggle` (click its `label`), only for Active projects. On: tab `a[mat-tab-link]:has-text("Rental stop")`, right after Overview, URL `?navItem=rentalSchedule`.
  - Tab: row checkboxes `.label-row:has-text("<serial>") mat-checkbox label`, `mat-checkbox.select-all`, `button.add-pause`, table rows with `button.edit-pause` / `button.delete-pause` (disabled with a lock icon once invoiced).
  - Dialog: `input[formcontrolname=startDate]`, `input[formcontrolname=endDate]` (DD.MM.YYYY then Tab), `input[formcontrolname=chargePercent]`, `mat-checkbox[formcontrolname=isBillable] label`, `textarea[formcontrolname=comment]`. It shows an estimate.
  - Marks: overview `mat-icon.rental-stop-mark` (+ `.fully-paused`), board card `mat-icon.icon-rental-stop`, card class `rental-stop-frozen` when every device is stopped. Board filter "Rental stop": All / Paused / Not paused.
- API: `POST /api/rentalPause {project, materials:[{heater:<id>}|{peripheral:<id>}], startDate, endDate, chargePercent, comment}` (stored as one pause per material, `material: {heater|peripheral: id}`), `PUT|DELETE /api/rentalPause/<id>`, `PUT /api/rentalSchedule/<pid>/enabled {enabled}`.
- Validation to assert (API):
  - 400: end before start; `errorChargePercent` for 101 and -5; `errorNotOnSite` (pause outside the device's time on site); `errorNoEquipment`.
  - 409: `errorOverlap` (same device, overlapping); `errorInvoiced` (start inside the invoiced period); `errorSwitchOffWithPauses` (toggle off while pauses exist).
  - 200: extending the end of an open stop that started before the invoice date.
  - 403 for `sales`, `head_of_operations`, `project_lead` (not lead).
- Arithmetic (P = `pricing[<deviceId>][0].basis.dayPrice` from `/api/rentalSchedule`; read it, do not hard-code; SET S 150 at 31+ days = 58.00, silo connection 14.00):
  - Stop 50 % from 11.10 to 20.10 on the heater, invoice until 20.10, delivered 01.10:
    - normal line: days = 20 − 10 = 10, `10 × P` (10 × 58.00 = 580.00)
    - stop line: `10 × P × 50 %` (10 × 29.00 = 290.00), text contains "Rental stop 11.10.–20.10.26 (10 d.)" and "Rental stop discount 50 %: 29.00 instead of 58.00 per day"
    - silo connection follows the heater: `10 × 14.00 + 10 × 7.00 = 210.00`
  - A 0 % stop gives a stop line at 0.00 (or no charge), a 100 % stop costs the full price.
  - Peripheral stops are per item row (one row per item, label "· N×"): price × qty × days per segment.
  - Dialog estimate (what the stopped days still cost, after the 27.10 fix) = `days × (P_heater + P_connection) × percent / 100`, using the same day prices as the invoice:
    - SET S 150, 50 %, 11.10 to 20.10: "Estimate for 10 days 360.00" = 10 × (58.00 + 14.00) × 50 %. Same in Add and Edit.
    - SUD control: 10 × (75.00 + 12.00) × 50 % = 435,00 (German number format).
    - Peripheral 3 pcs, 3 days at 10.00 per day for all pieces: 90.00.
    - Open-ended stop (no end date): no estimate shown (r3 note, not asserted).
  - Read back after Invoice: `GET /api/billings?id=<pid>` records: normal line `quantity 10, price 58, startDate 2026-10-01, endDate 2026-10-20`, stop line `quantity 10, price 29, startDate 2026-10-11`. Sum of `quantity × count × price` equals the Billed amount in the Rental Equipment row. r3 reference: project total with stops 2780.00 vs 3596.00 without; invoice until 20.10 = 1940.00; open 840.00.
- After invoicing: `billedUntil[<deviceId>]` = invoice date; `button.edit-pause` / `button.delete-pause` disabled for stops fully inside the invoiced period.
- Cleanup: delete open pauses (`DELETE /api/rentalPause/<id>`) or leave the project listed. Invoices cannot be undone; list amount and abacusIds.
- Gaps: none in SET/SUD. HAG/HKU time sheet bookings fail for missing Abacus persons, so keep the stop test free of time sheets.

---

## Area 3: Delivery notes

Common data recipe (all four specs): fresh Active QA project in SET with a heater and a silo assigned, delivered via
Material List (`?navItem=materialList`, header icon `local_shipping`). Dialog fields: Responsible
`mat-select[formcontrolname=employee]` (search inside the select, do not press Escape, it closes the dialog),
`input[formcontrolname=date|movedDate|billingDate]`, peripherals add_circle then per row
`mat-form-field.storage-form-field mat-select`, `mat-form-field.query-form-field input`, `mat-form-field.number-form-field input`.
Save, then row Confirm, "Select vehicle" Save (approval done), row Approve (approval approved). Delivery dates before the
project start grey out Save.

Row buttons: `button[aria-label="delete delivery or return"]` (`mat-icon` delete), `button[mattooltip=pdf]` (delivery note PDF),
edit (signature). Open a saved delivery: `td a[mat-button]` in the row (view), then `edit_calendar` switches to edit.

### SILO-2355 HKU delivery note page (Acceptance)

**Automatable: yes.** Manual r1 PASS 27.10 (`docs/artifacts/silo2355_r1/`, scripts `qa_runs/silo2355_sh/`).

- Role: `super_user`. Tenants: HKU (DE, EN, FR offer language), control HAG (DE page), control SUD (no extra page).
- Data: Warm Air project, Use Abacus unticked, one peripheral delivered (HKU has peripheral "QA2355 HKU Kabel"; HAG stock from the 27.10 data fill). Existing r1 projects: HKU 6ae071b235d5e90e73741f05, HAG 6ae075ced27ac10e7fc2f4e6, SUD 6ae076fe35d5e90e7374a737 (reuse read-only for the PDF part).
- Steps: row `button[mattooltip=pdf]`, catch the download.
- Expected: HKU PDF has 2 pages; page 2 text equals `/assets/images/pdf_delivery/Lieferschein_HKU_<LANG>.pdf` for the offer language (`GET /api/proposalsByProject` `offerLanguage`, not the UI language). HAG: page 2 = `Lieferschein_HAG_DE.pdf`. SUD: 1 page. Compare with pypdf text (`qa_runs/silo2355_sh/pdf_compare.py`). Change language via Overview edit `mat-select[formcontrolname=offerLanguage]`, confirm Ok, Save.
- Not part of it: the header "Common_Delivery_All" PDF never appends the page (old behaviour). HKU page 1 shows the Swiss VAT number (config, separate).

### SILO-2318 Deleting a delivery note fails with "no recorded storage" (Done)

Fix (Andrii, `1b11d705f`): a delivery approved before the app started recording each device's storage now answers 409
`code: "STORAGE_REQUIRED"` with `devices[]`; the client opens a storage chooser and retries
`DELETE /api/materialList/<id>/log?storage=<storageId>`. Deliveries approved since then carry the storage and delete straight away,
putting each device back into its recorded storage (unless the device is still on another open project).

**Automatable: partly.**
- Automatable with fresh data:
  1. Delete a fresh approved delivery (SET, super_user): DELETE 200; the delivery is gone from `/api/materialListLogs`; each delivered device's `storage` is the storage it was delivered from (read the device before and after); a delivered peripheral's free stock is back.
  2. `DELETE /api/materialList/<id>/log?storage=000000000000000000000000` and `?storage=<a storage id of another tenant>` both answer 400 "Unknown storage." and delete nothing (checked before any change).
  3. Delete an invoiced delivery (transport billable and invoiced): 409 "Cannot delete a delivery or return that has already been invoiced."
- Not automatable with fresh data: the storage chooser itself. `STORAGE_REQUIRED` only happens for deliveries approved before storage capture existed, and fresh deliveries always have it. To cover it once, find an old approved, not invoiced delivery on a QA-named project and ask Roman before deleting it. Dialog component: `material-list-delete-storage`.
- Open point to raise with Roman (not a test step): approved returns without a storage still get the old 400 text "Some equipment on this record has no recorded storage, so it cannot be safely restored. Deletion was cancelled." with no chooser. The customer's screenshot showed a delivery (Lieferdatum 31.10.2025), so the reported case is covered; the return case is not.
- Tenants: SET only (others share the code path; no stock elsewhere except the 27.10 fills).

### SILO-2332 Key User and BL Betrieb can correct or delete delivery notes until invoiced (Done)

Code: client shows delete for roles 1, 2, 3 (Key User), 7 (Head of Operations / BL Betrieb) (`d668ec87e`); API allows the same
roles (`37e7f266e`, 22.10), others get 403 "Your role is not allowed to delete a delivery or return." Correction = after
approval, edit mode allows billingDate, price list (`staticWork`), transport count (`countToPay`) and Billable while the transport is
not invoiced; afterwards only billingDate. Invoiced lock = `isInvoiced || abacusId || abacusIdTax || abacusIdSpareParts`.

**Automatable: yes.** Manual run with all three roles: `docs/artifacts/silo2332/` (screenshots 21 to 72), scripts `qa_runs/silo2332_*.py`.

- Roles: `key_user`, `head_of_operations`, control `super_user`; negative `sales` or `project_lead` (no delete button; API 403).
- Tenant: SET.
- Data: one QA project, Active, three approved deliveries with **Billable transport ticked** (price list "Transport costs for heating, silo", count 2) plus one spare part (`QA-SP-1`, Lager Niederhasli). One more delivery to invoice.
- Steps per role (log in with that role, switch to SET, assert alias):
  1. Material List, open delivery via `td a[mat-button]`, `edit_calendar`, change "Transport costs for heating, silo" from 2 to 1, Save. Expect POST `/api/materialListUpdate` 200; read back `countToPay == 1` in `/api/materialListLogs`.
  2. Delete another delivery: delete button, confirm Ok. Expect DELETE 200 and the log gone.
  3. Invoice the project (super_user) including transport. Then per role: delete button `disabled`; `DELETE` via API answers 409; edit mode shows count, price list and Billable disabled (only Billing date editable); POST `/api/materialListUpdate` with a changed `countToPay` returns 200 but the stored value stays unchanged.
  4. `sales`: no delete button; API DELETE 403.
- Gap / question for Roman (seen 2026-10-28, not a test step yet): "until invoiced" means the **transport** of that delivery is invoiced. A delivery whose transport is not billable never gets `isInvoiced`, so it stays deletable after the rental it started was invoiced. Example: QA2156R3S (6ae1785f070e1c976dd3c483) is invoiced until 20.10 (abacusIds 65933 to 65941) and both its delivery rows still show an enabled delete button (`docs/artifacts/specs-2026-10-28/screenshots/09_09_2332_invoiced_rental_delete_enabled.png`). I did not delete it. Until Roman says which rule is wanted, keep billable transport in the data so the test asserts the agreed rule.

### SILO-2192 "Lieferschein Relevant" price lists and the Services chapter (Done)

Price list checkbox `mat-checkbox[formcontrolname=deliveryNoteRelevant]` (Admin > Price list dialog; label "Lieferschein Relevant" /
"Delivery Note Relevant"). Do not tick or untick it in tests: it is tenant setup. Use the price lists that already have it.

Ticked in SET and SUR (shared lists, `/api/priceListsDeliveryNoteServices`, 2026-10-28): "Kernbohrung UB" (pieces), "Kernbohrung Wand"
(pieces), "Lieferung und Rücktransport ab Niederhasli ZH, HT Region 1 (Box)" (pieces), "QA Online-Überwachung 2192" (onetime),
"QA Online-Monitoring pro Tag 2192" (unit day). HAG and SUD: none (control: no prefill, no chapter).

**Automatable: yes**, except the PDF layout judgement.

- Role: `super_user`. Tenants: SET; control HAG or SUD (empty list, so no Services chapter).
- Data: wizard offer with heater + silo and two services: "Kernbohrung Wand" Amount 3 (or qty 2 × amount 1, which was the 21.10 bug) and "QA Online-Monitoring pro Tag 2192". Assign devices, Ordered, Ready, Active.
- Steps:
  1. New delivery. Services block (`strong` "Services"/"Dienstleistungen", add icon `add_circle`) is prefilled: Kernbohrung Wand quantity = offered `qty × amount` minus already delivered (3); per-day service quantity column empty, "Main equipment" select (`mat-form-field.storage-form-field mat-select`) to pick the heater.
  2. Change Kernbohrung Wand to 2, Save, Confirm, Approve. Expect the log `services[]` to hold it with quantity 2.
  3. Second delivery: prefill Kernbohrung Wand = 3 − 2 = 1. (21.10 bug: the remainder was lost.) A third delivery after delivering the rest shows no Kernbohrung Wand at all.
  4. Delivery note PDF (`button[mattooltip=pdf]`): has chapter "Dienstleistungen" with "Kernbohrung Wand 2" and the per-day line "QA Online-Monitoring pro Tag 2192 – Warmluft <heater serial>"; has **no** "Startwert Energie" table (Simon's 16.10 request; gone in r3 21.10).
  5. Invoicing > Service (`sideBar=work`): per-piece service = quantity × price; per-day service = rented days of its main equipment × day price, text `<name> <serial> dd.mm.yyyy – dd.mm.yyyy`. Example from 07.10: heater 06.10 to 07.10 = 2 days × 5.00 = 10.00.
  6. Invoice. `GET /api/billings` has one record per service line with the same quantity × price as the Service tab (per-day lines carry the start and end dates; check the `section` value on the first run, I did not read it live). After invoicing, the per-day line must still be shown as billed in Invoicing > Service (08.10 bug: it disappeared).
- Cleanup: list the project; invoices stay.
- Prior manual evidence: `docs/artifacts/silo2192_r3/` (PDF text dumps `delivery1_pdf.txt`, `delivery2_pdf.txt`).

---

## Summary

| Ticket | Automatable | Why |
|---|---|---|
| SILO-2313 | Yes | Address numbers read back from Abacus via `projectAbacusFindOne`; walked on staging. |
| SILO-2311 | Partly | Term stored and sent without error is provable; the value in Abacus is not readable from the app. |
| SILO-2371 | Partly | Line text and article read back from `/api/billings` on existing EBR invoices; no fresh EBR invoice possible (all customers RED). |
| SILO-2327 | Partly | Start-date sync and the "before project start" refusal are automatable; the mid-batch Abacus rollback needs a forced failure (unit tests cover it). |
| SILO-2156 | Yes | All app-side; arithmetic read back from `/api/billings` and `/api/rentalSchedule`. |
| SILO-2355 | Yes | PDF page count and page-2 text per tenant and language. |
| SILO-2318 | Partly | Fresh deliveries delete and restore storage; the storage chooser needs pre-capture data. |
| SILO-2332 | Yes | Role logins exist; edit, delete, and invoiced lock all readable via API. |
| SILO-2192 | Yes | Prefill, quantities, PDF chapter and billing all readable; price-list checkbox is setup, not touched. |
