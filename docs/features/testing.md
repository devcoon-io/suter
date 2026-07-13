# Testing

How the Playwright suite is structured, how to run it, and how its
artifacts feed the docs dashboard.

## Purpose

Run reliable, role-aware end-to-end checks against
`st.sutertechnologies.com`, produce reviewable artifacts (JSON +
screenshots + optional video), and surface the results on the
self-hosted dashboard at `docs/index.html`.

## Layout

```
suter/
├── config/credentials.py        URL + role-based credential loading
├── fixtures/                    Static test data (JSON)
├── utils/
│   ├── helpers.py               TestSession + step recorder + video pipeline
│   ├── auth_helper.py           Login selectors and primitives
│   └── test_case_id.py          Filename → test_case_ids.json lookup
├── scripts/serve_dashboard.py   Local server for the docs dashboard
├── docs/                        Dashboard (index.html + css + js + artifacts/)
│   ├── artifacts/               One folder per test (json + screenshots + video)
│   └── features/                This walkthrough docs set
├── tests/                       Test files organised by feature
├── test_case_ids.json           Hierarchical ID map (1.01.001 format)
├── test_suite.json              Named test collections for run_suite.py
└── run_suite.py                 Suite runner with retries + summary
```

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium

cp .env.example .env   # then fill in credentials per role
```

`config/credentials.py` reads role-specific email/password pairs from
`.env` (e.g. `SUPER_USER_EMAIL`, `SALES_PASSWORD`, ...) plus the base
`EMAIL` / `PASSWORD` defaults.

## Running a single test

Every test file is executable directly. The default is headed.

```bash
python3 tests/auth_and_login/login_page/test_login_page_loads.py             # headed
python3 tests/auth_and_login/login_page/test_login_page_loads.py --headless
python3 tests/orders/test_orders_lifecycle.py --record-video                 # headed + video
python3 tests/orders/test_orders_lifecycle.py --record-video --keep-video    # keep video even on pass
```

Common flags (parsed by `utils.helpers.parse_test_args`):

| Flag | Effect |
| --- | --- |
| `--headless` | Run Chromium without a window. Video recording is ignored in this mode. |
| `--record-video` | Save WebM, then convert to MP4. Discarded automatically on a passing run unless `--keep-video` is set. |
| `--keep-video` | Keep the video file even if the run passed. |

Environment knobs:

| Variable | Effect |
| --- | --- |
| `PLAYWRIGHT_ZOOM` | Sets `document.body.style.zoom` on every page load (e.g. `"0.8"`). |

## Running a suite

Suites are named collections of test files defined in
[test_suite.json](../../test_suite.json). The runner lives at
[run_suite.py](../../run_suite.py).

```bash
python3 run_suite.py --list                              # show available suites
python3 run_suite.py auth_and_login                      # run the auth_and_login suite
python3 run_suite.py auth_and_login --record-video       # ... with video
python3 run_suite.py invoicing
python3 run_suite.py marketplace
python3 run_suite.py crm
python3 run_suite.py project_lifecycle
python3 run_suite.py pricelist_validation
python3 run_suite.py orders
python3 run_suite.py all                                 # everything (slow)
```

The runner adds retries with configurable wait between attempts and
writes a summary at the end. Per-test artifacts are still written
under `docs/artifacts/<slug>/`.

## Anatomy of a test

Every test follows the same pattern (see
[utils/helpers.py](../../utils/helpers.py)):

1. Resolve `test_slug` → artifact directory under
   `docs/artifacts/<slug>/`.
2. Open a `TestSession` (or, for older tests, a raw `sync_playwright`
   context). The session:
   - launches Chromium with `--start-maximized`,
   - opens a context with `no_viewport=True` (so the OS window drives
     the page size),
   - optionally records video,
   - exposes `s.step(name, status)` and `s.fail_step(name, exc)`.
3. Walk the UI step by step. After each step, write a screenshot to
   `docs/artifacts/<slug>/screenshots/<NN>-<slug>.jpeg` (50% quality
   JPEG) and append an entry to `results`.
4. On completion, write
   `docs/artifacts/<slug>/<slug>.json` with:
   - `test_name`, `test_description`, `test_group`.
   - `started_at`, `duration`.
   - `test_case_number` (looked up from
     [test_case_ids.json](../../test_case_ids.json) via
     [utils/test_case_id.py](../../utils/test_case_id.py)).
   - `overall_status` (`pass` / `fail`).
   - `steps[]` (`step`, `status`, `screenshot`, optional `details`).
   - `video_file` (only if recorded and the run failed or
     `--keep-video`).

See [docs/artifacts/login/login.json](../artifacts/login/login.json)
for a canonical example.

## Selectors and reliability

- Forms use Angular's `formcontrolname`. Always select with
  `input[formcontrolname="username"]` rather than CSS classes.
- Buttons are matched by visible text:
  `button[type="submit"]:has-text("login")`.
- Tenant switching opens an Angular Material dropdown — the
  `mat-option` selector is the stable handle:
  `mat-option:has-text("SET")`.
- The orders grid needs pagination defaults in `localStorage`
  (see [orders.md](orders.md)) — replicate the snippet from
  [test_orders_lifecycle.py](../../tests/orders/test_orders_lifecycle.py)
  when starting a fresh context.
- For flaky network steps, wrap the step in `retry_step(func,
  max_attempts=3, wait_seconds=10)` from `utils.helpers`.

## Test case IDs

[test_case_ids.json](../../test_case_ids.json) maps every test file to a
hierarchical ID (`<group>.<subgroup>.<test>`, e.g. `1.01.001`). The ID is
written into the artifact JSON so the dashboard can deep-link to
the matching row in test management tooling.

If you add a new test, run
[update_all_tests_with_ids.py](../../update_all_tests_with_ids.py) (or
[add_test_ids.py](../../add_test_ids.py) for a single file) to assign a
fresh ID before committing.

## Dashboard

```bash
python3 scripts/serve_dashboard.py
# open http://localhost:8000
```

The dashboard reads
[docs/artifacts-index.json](../artifacts-index.json) (regenerated by
[docs/generate-artifacts-index.js](../generate-artifacts-index.js))
and renders one card per test with the step list, screenshots, and
video (if present).

## CI

Each suite is suitable for headless CI:

```bash
python3 run_suite.py auth_and_login --headless
```

Artifacts persist under `docs/artifacts/`. Upload that directory as
the CI job artifact so failures can be inspected screenshot by
screenshot.

## Locale coverage

Three locale runs verify that text and currency rendering remain
correct after content changes:

- [docs/artifacts/language_english/](../artifacts/language_english/)
- [docs/artifacts/language_german/](../artifacts/language_german/)
- [docs/artifacts/language_french/](../artifacts/language_french/)

The CRM filter and lead-source tests also have `_de` and `_fr`
variants — see [crm.md](crm.md).

## Adding a new test

1. Pick the feature folder under [tests/](../../tests/) (or create a
   new one to match a new `test_suite.json` group).
2. Copy the closest sibling test to keep the artifact layout
   identical.
3. Update `test_name`, `test_description`, `test_group`, `test_slug`.
4. Wire selectors with `formcontrolname` and visible text — avoid
   `nth-child` and generated class names.
5. Add a `test_case_id` (run `add_test_ids.py path/to/test.py` or hand
   edit [test_case_ids.json](../../test_case_ids.json)).
6. Add the path to the relevant suite in
   [test_suite.json](../../test_suite.json).
7. Run the test headed first (to eyeball the screenshots), then
   headless to confirm CI-cleanliness.
8. Commit the test file, the regenerated `test_case_ids.json`, and
   the new artifact folder (the dashboard uses them).

## Related features

Every walkthrough in this folder lists the tests that cover it:
[login.md](login.md), [reset-password.md](reset-password.md),
[contact-customer-support.md](contact-customer-support.md),
[crm.md](crm.md), [invoicing.md](invoicing.md),
[marketplace.md](marketplace.md), [orders.md](orders.md),
[pricelist.md](pricelist.md), [project-lifecycle.md](project-lifecycle.md).
