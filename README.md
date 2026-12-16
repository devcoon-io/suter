# Suter staging regression suite

Playwright Test + TypeScript in `suite/`. It checks that staging (https://st.sutertechnologies.com) still works after a deploy. Staging only: the suite refuses to run against production.

110 tests in 3 projects. A full run takes about 2 minutes with 6 workers.

| Project | Tests | What it checks |
|---|---|---|
| `health` | 16 | Every role can log in, main pages load, API is up |
| `api` | 50 | Role permissions, project states, devices and stock, factories, billing, rental stop, tenant matrix |
| `ui` | 44 | Project lifecycle, equipment assignment, delivery, invoicing, rental stop, time sheet, offers, CRM, orders, marketplace, statistics, page smokes, DE/FR |

65 tests are tagged `@smoke`. Every test creates its own `QA ...` data and deletes it afterwards.

## Setup

1. Copy `.env.example` to `.env` in this folder and fill in the staging logins (one pair per role, `<ROLE>_TOTP_SECRET` for roles with 2FA). Never commit `.env`.
2. `cd suite && npm ci && npx playwright install chromium`

## Run

From `suite/`:

```bash
npm run full                         # everything
npm run smoke                        # @smoke only
npm run health | api | ui            # one project
npx playwright test tests/ui/offers.spec.ts
WORKERS=3 npm run full               # fewer parallel workers
npm run report                       # open the last HTML report
npm run typecheck
```

Do not run between 01:45 and 06:00 Kyiv: a nightly staging cron runs 02:00–05:30 and makes results untrustworthy.

## Dashboard

https://devcoon-io.github.io/suter/ shows pass, fail, flaky and skipped for the last run, grouped by project and area.

- `npm run dashboard` turns `reports/results.json` into `docs/dashboard.json` for a local look (`python3 -m http.server -d ../docs`).
- `npm run dashboard:push` commits the same data to the `results` branch, which the page reads. It keeps the last 40 run summaries in `history.json`.
- Only test titles, statuses, durations and the first lines of each error go out, with emails and tokens masked. No screenshots or traces: the repo is public.

## Layout

```
suite/
  playwright.config.ts   projects, workers, retries
  global-setup.ts        logs every role in once, saves sessions to .auth/
  src/                   API client, auth, fixtures, test data builders, UI page helpers
  tests/health|api|ui    the specs
  tools/                 read-only helpers: capacity probe, old QA data report
docs/specs/              plan for this suite
```

## Skips

- Role tests skip when that role's QA account can't log in (for example an expired password).
- Stock tests skip when a device has fewer than 5 in stock.
