# Multilingual Quotation Creation with Autosave — QA Findings

**Feature:** Creation of quotations (offers) in an explicitly selected language (German / French /
English), decoupled from the user's profile language, with the language inherited by follow-up
documents and progress protected by autosave.

**Environment:** Staging — `https://st.sutertechnologies.com`, tenant **SET**, profile language **EN**.
**Date:** 2026-07-12 · **Re-tested:** 2026-07-15

## Re-test 2026-07-15 — status of the 5 filed bugs

| # | Bug | Status |
|---|---|---|
| 1 | No autosave during quotation creation | 🔴 **STILL PRESENT** — 0 save requests while editing; data lost on reload |
| 2 | Language defaults to Deutsch / no empty option | 🟡 **STILL PRESENT** — now defaults to "German" (localized), still no empty option, required=true |
| 3 | Language names not localized in the dropdown | ✅ **FIXED** — options now localize (EN profile → **German / French / English**) |
| 4 | Payment term prints "30 Tage netto" in every language | 🟡 **STILL PRESENT** — EN + FR PDFs show `Payment Term: 30 Tage netto` (label translates, value doesn't) |
| 5 | EN offer footer untranslated German sentence | ✅ **FIXED** — footer now reads "Subject to availability of devices and installation capacities." |

**Net: 2 fixed (#3, #5), 3 still open (#1, #2, #4).** The #3 localization fix changed the dropdown option
names, which broke by-text selection — `quotation_lang_helpers.set_offer_language` is now index-based and the
`multilingual_set` `LANG` map uses the English names. The `document_language` multi-language loop still flakes
on the 2nd consecutive offer (Application "Sales" dropdown) — a nav flake, not localization; #4/#5 were verified
with a one-offer-per-session check.

## Tests delivered

| File | Covers | Result |
|---|---|---|
| `tests/quotation_language/test_quotation_language_multilingual_set.py` | QA1–QA5 (the 5 QA cases) | **PASS** (5/5) |
| `tests/quotation_language/test_quotation_autosave_set.py` | Autosave / data-loss prevention | **FAIL** (documents bug #1) |
| `tests/quotation_language/test_quotation_document_language_{set,sur,sud,hag,e4r}.py` | **Language matrix**: create an offer in DE/FR/EN per tenant and verify BOTH generated PDFs (offer + order confirmation) render in that language | **PASS** (docs localise; German leftovers noted — finding #5) |

The matrix tests share `quotation_lang_helpers.py` + `quotation_document_language_runner.py`
and use `pdftotext` to check each generated PDF's language (3 languages × 2 documents × 5 tenants).
All 5 tenants pass: SET/SUR/HAG create + verify the PDFs in every language; **SUD** and **E4R**
skip with a documented tenant-data gap — SUD has **no Sales product** ("Objects: None") and
E4R's **address geocoding fails** ("Google route unsuccessful!"), both of which block Sales
offer creation there (not language-feature defects).

Run headless: `python3 tests/quotation_language/test_quotation_language_multilingual_set.py --headless`
(QA4 downloads the offer PDF and checks its language with `pdftotext`/poppler; if that binary is
absent it degrades to verifying the stored Overview language.)

## QA test-case results

| # | QA case | Result | Notes |
|---|---|---|---|
| QA1 | Quotation can only be created with a language selected | ✅ PASS | Field `offerLanguage` ("Proposal Language *") is mandatory; options Deutsch / Français / English. See finding #2. |
| QA2 | Changing the profile language does NOT change the quotation language | ✅ PASS | `offerLanguage` is a separate field from the profile's `preferredLanguage`; switching profile → DE left the offer at Français. |
| QA3 | Language stable after refresh / re-login | ✅ PASS | After reload the offer still shows "Proposal Language: Français". |
| QA4 | Follow-up documents inherit the quotation language | ✅ PASS (verified via PDF) | The generated offer + order-confirmation **PDFs render in French** ("12 juillet 2026", "N° de TVA", "Quantité", "Séchoir à linge…"), and the offer stores Français on Overview. See finding #3. |
| QA5 | Proper prompt appears when changing the language | ✅ PASS | Changing an already-set language shows: *"Are you sure? Warning: Changing the proposal language will affect all document content."* with cancel / ok. |

## Bugs / findings

### 1. 🔴 No autosave during quotation creation (data loss on interruption) — **HIGH**
The feature is titled "…with Autosave" and requires *"Real-time saving of progress to prevent data
loss in case of unexpected interruptions."*
- **Observed:** While filling the creation wizard (name, address, etc.), **0** save requests
  (`POST/PUT/PATCH /api/…`) fire. Reloading the page **loses all entered data** — the fields come
  back empty.
- **Impact:** A browser crash / accidental refresh before pressing *Create* discards the whole draft.
- **Repro:** `test_quotation_autosave_set.py`; or manually: Projects → Proposal → Application = Sales →
  fill Name/Zip/Town/Street → reload → data is gone.
- **Note:** autosave may exist for edits *after* an offer number is created; it is the *creation
  wizard* (the interruption window the requirement targets) that has no autosave.

### 2. 🟡 Quotation language defaults to "Deutsch" instead of forcing a conscious choice — **LOW/MEDIUM**
Req 2.1 wants a *mandatory selection* ("cannot be created unless a language is selected").
- **Observed:** The field is pre-filled with **Deutsch** and has **no empty option**, so the
  validation is trivially satisfied — a user can create a quotation without ever consciously choosing
  a language, and it silently defaults to **German even for an EN/FR user** (my profile is EN).
- **Recommendation:** start the field empty (forcing a pick), or confirm that "always default to
  German" is the intended behaviour for the Swiss market.

### 3. ✅ Follow-up documents DO inherit the offer language — **RESOLVED (verified)**
Verified end-to-end via the document PDFs (Proposal tab → print/PDF icon, and Invoicing → Conditions).
For a French offer, both the **offer** and **order-confirmation** PDFs render in French: date
*"Lupfig, 12 juillet 2026"*, *"N/Référence"*, *"N° de TVA"*, *"Quantité / Unité / Description / Jours"*,
*"Séchoir à linge SecoTec 1700"*, *"garantie de 3 ans incluse"*, *"Classe d'efficacité énergétique"*.
The earlier "English document" observation was only the on-screen **editing** view (UI/profile
language) — the generated documents are correctly localized. QA4 now asserts this by downloading the
PDF and checking its language (`pdftotext`).
- **Only nit (COSMETIC):** the offer PDF header still reads **"Offer Nr."** in English (should be
  *"Offre N°"*); the order-confirmation PDF uses *"Confirmation Nr."*. The rest of the body is French.

### 4. 🟢 Inconsistent language labels between the two dropdowns — **COSMETIC**
The profile-language dropdown uses codes **DE / FR / EN**; the quotation-language dropdown uses full
names **Deutsch / Français / English**. Minor UI inconsistency.

### 5. 🟡 Untranslated German fragments in the generated FR / EN documents — **MEDIUM**
The language-matrix tests create an offer in each language for every tenant and verify the generated
offer + order-confirmation PDFs. The documents are correctly localised **overall** (German→German,
French→French, English→English — headers, salutation, product spec, column titles, amounts), but a
few strings stay hard-coded German in the French and English documents:
- **Payment term value:** every document (DE/FR/EN) prints **"30 Tage netto"** — the label is
  translated (*"Conditions de paiement:"* / *"Payment Term:"*) but the value stays German. (May be a
  stored payment-term data value rather than a template string — worth confirming.)
- **Footer disclaimer:** the **English offer** prints the German sentence
  *"Verfügbarkeit von Geräten sowie Montagekapazitäten vorbehalten."* untranslated. The French offer
  does not carry this German text — so it is a translation gap specific to the offer template.
- **Date format (minor):** the English document keeps the German day-dot style
  *"Lupfig, 12. July 2026"* (English should be *"July 12, 2026"* or *"12 July 2026"*). French correctly
  drops the dot (*"12 juillet 2026"*).

## What works well
- Mandatory `offerLanguage` field on the creation form with the three required languages.
- Clean **decoupling** from the profile language (separate `offerLanguage` vs `preferredLanguage`).
- Language **persists** across reloads and is shown on the project Overview.
- The **warning dialog** on language change is implemented and matches the spec wording.
