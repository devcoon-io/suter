# New automation suite: review of the current one and a plan

Date: 15 Dec 2026. Target: staging (`st.sutertechnologies.com`), run after every staging deploy.

## 1. What we have today

| Fact | Number |
|---|---|
| Test files | 338 (334 in suite `all`), about 140k lines of Python |
| Files that are a copy of another file for a different tenant (`_set`, `_sur`, ... `_ebr`) | 204 |
| Hard waits (`time.sleep`, `wait_for_timeout`) | 6,971 calls in 226 files |
| `data-testid` attributes in client-ts templates | 0 of 301 templates |
| Full run, serial | about 6-8 h; starts in the evening, stops at 01:45, resumes the next morning |
| Parallel run (measured 19 Jul, 4 workers) | 0.91x, so no gain, and 6 tests broke |
| Last weekly run (8 Dec) | 238 pass / 85 fail / 11 skip. Of the 85: 56 environment, 13 test bugs, 9 data gaps, 7 app bug, 0 flaky |

### Why it doesn't tell us whether staging works

1. **Coverage is in the wrong place.**
   - 86 of 338 tests are login, logout, sidebar and tenant-access checks per role. Since role passwords expired on 11 Nov, about 56 of them fail every week and say nothing about the app.
   - About 80 more are the same offer or price-list scenario copied for 7 tenants.
   - The flows that matter get thin coverage, each in one tenant, through long UI-only scripts: project lifecycle, equipment assignment, delivery, readings, time sheets, invoicing and Abacus.
2. **Role permissions are hardly tested.**
   - UI: we only check which menu items each role sees.
   - API: only 2 write endpoints are checked (delete delivery, rental stop). Staging has no role check on several reads, including `GET /api/users`, `/api/projects` and `/api/billingDashboardByQuery`. No test catches that.
3. **It breaks with every redesign.** Tests find elements by Angular Material classes and visible text, because the app has no test ids. Recent redesigns broke:
   - 3 Nov, kanban: about 60 tests
   - 20 Nov, project page: 76 tests
   - 9 Dec, dialogs: likely 100+ tests, since 223 files use `formcontrolname`

   Most of our work goes into repairing selectors, not finding bugs.
4. **Tests share state, so they can't run in parallel.**
   - They pick "the last card in the Ordered column".
   - All of them use the one super_user account, whose UI language some tests switch to DE or FR.
   - Project names have one-second precision, so two runs can collide.
   - They draw from the same few heaters and the same peripheral stock, and never give them back. Free devices and stock run out (S-150-005 is held by 36 QA projects).
5. **It is slow because every test does everything through the UI:**
   - logs in through the form
   - builds its own project click by click (offer, checklist, Ordered...)
   - then waits on fixed sleeps

   A single invoice test takes 5-7 minutes, and most of that is setup.
6. **It gives false passes.** Some tests passed even though the step they check never happened, for example:
   - "logged in" while the page was actually the password-expired page
   - Ordered moved someone else's project
   - statistics read before they loaded

   A green result can't be fully trusted.
7. **Own runner, not a test framework.** `run_suite.py` puts subprocesses, JSON artifacts and SKIP markers inside step text, all hand-built. It has no fixtures, no setup/teardown and no trace viewer.

### Worth keeping

What we know about staging and the domain, written down in `utils/` and agent memory:
- the non-RED customer pick
- the free-device pick
- peripheral stock rules
- tenant data gaps (E4R mandant 99200, EBR all-RED, HAG/HKU Abacus persons)
- names capped at 35 characters
- the Reto Kaeser booking rule
- the billing arithmetic audit
- the Abacus transfer checks

This moves into the new suite as API helpers and data factories. The test files themselves don't move.

## 2. What the new suite looks like

### Goals
- **Deploy smoke: under 10 minutes.** Is staging up, can every role log in, and do the core flows work end to end?
- **Full regression: under 30-40 minutes, daytime, run on demand.** Every main feature, every role, every tenant that differs.
- **Flake rate under 1%.** A red result means something broke. Retried passes are reported as flaky, never hidden.
- **Tests run at the same time** (6-8 workers), each on its own data.

### Three layers

| Layer | What | How | Size | Time |
|---|---|---|---|---|
| L0 Health | staging up, version hash, API answers, every role can log in (and isn't expired or stuck in 2FA) | API only | ~15 checks | < 1 min |
| L1 API | role permission matrix (every role × key endpoints → expected status); business rules (state transitions, DEVICE_ON_OTHER_PROJECT, rental stop, billing arithmetic, Abacus payload) | API only, parallel | ~150-250 checks | 2-5 min |
| L2 UI journeys | what a user actually does, one journey per main feature | data set up by API, then the UI part that matters is clicked, then cleaned up | ~35-45 tests | 10-25 min at 6-8 workers |

The key idea: **build data through the API and test the UI only where the UI is what's being tested.**
- Example: an invoicing UI test gets a project that is already Active, with a device delivered and readings in, all created by API in seconds. Then it clicks Invoice and checks the amounts.
- One end-to-end journey per application still clicks the whole way from offer to invoice. That proves the screens connect.

### What it covers

| Feature | L1 API | L2 UI journey |
|---|---|---|
| Login, logout, password expiry, 2FA, session timeout | per role | login page, 2FA page, expired page (1 role each) |
| Roles and permissions | matrix: every role × every key read and write endpoint | per role: menu items match Menu Permissions config; a blocked route goes to /permission-denied |
| Tenant switching and isolation | data of tenant A never returned in tenant B | switcher, reload keeps the tenant |
| CRM customers, sales regions, opportunities | create/filter/permissions | customer list filters, comments |
| Offer / proposal (warm air, hot water, dehumidification, sales) | price calculation per tenant price list | one journey per application: request → offer → PDF |
| Project lifecycle (Offered → Ordered → Ready → Active → Finished), checklists, prepayment gate | every allowed and refused transition | board and project page: move through the states |
| Equipment: assignment, utilization board, device conflicts | DEVICE_ON_OTHER_PROJECT, device periods | assign a device on the project and on the utilization board |
| Delivery, delivery notes, peripheral stock, material list approval | stock math, delete restores stock | deliver, delivery note PDF, approval |
| Readings / energy | readings blocked on a device held elsewhere | add a reading |
| Time sheets and approval | Abacus person rules | book, sign, approve |
| Rental stop / pause | 403 per role, estimate math | stop rental dialog |
| Invoicing, billing dashboard, Abacus transfer | amounts = price × days × (1-discount); one invoice per period | invoice from project, billing dashboard totals match the project |
| Orders, marketplace | lifecycle | order create → confirm |
| Price list, cost units, admin users, config | permissions; edit and read back | admin pages open and save (with fixed QA records only) |
| Statistics | totals match the source data | pages load with numbers |
| Languages (EN/DE/FR) | — | one journey per language on its own account |

**Tenants:** a test takes the tenant as a parameter instead of being copied per tenant. The 7-tenant run covers only what really differs between tenants:
- currency and number format
- Abacus mandant
- price lists
- templates

Everything else runs on SET.

### How it stays fast and stable
- **Log in once per role per run** through the API, and reuse the session for every test (Playwright `storageState`). No UI login, except in the login tests themselves.
- **Every test creates its own data** with a unique name: `QA <area> <worker><short id>`, at most 35 characters. It opens that data by id, never by position on a board. It frees devices, deletes deliveries and closes projects at the end.
- **A sweeper** removes leftover QA data older than a day. That keeps devices and stock free.
- **No fixed sleeps.** Tests wait for the API response or for the element's state.
- **Language tests use their own account,** so one test switching to DE or FR can't affect another.
- **Every failure saves a trace** (DOM, network, console, screenshots). You see why it failed in one click, without rerunning.
- **One retry.** A test that only passes on retry is reported as **flaky**, and a list of flaky tests is kept so they get fixed.
- **Night runs are blocked** (staging behaves differently after about 00:30 Kyiv).

### Framework

**I recommend Playwright Test in TypeScript**, in the existing automation-tests repo under a new folder:
- built-in parallel workers and sharding
- fixtures for auth and data
- trace viewer and an HTML report
- the API client and the browser in one test
- the same language as client-ts, so Ivan, Andrii and Alexander can read and add tests

The alternative is to stay in Python with pytest + pytest-playwright + pytest-xdist. It reuses our helpers directly but has weaker tooling. Both rule out the current custom runner.

## 3. What I need from you or the devs

These are the main reasons today's suite gives no signal, and code alone can't fix them:

1. **QA accounts that don't break:**
   - one QA account per role, password never expires, 2FA exempt (or a TOTP secret we may store in `.env`)
   - one extra super_user for language tests

   Today, role coverage is zero since 11 Nov.
2. **`data-testid` attributes in client-ts.** The devs add them to the elements the journeys use (about 150-250 attributes over the key screens), as a team rule for new UI. This is the one change that stops redesigns from breaking the suite.
3. **The expected role matrix:** which role may read and write what. Without it, the permission tests can only record what staging does today, not what it should do. I can draft it from the Menu Permissions config and routes.js for you to correct.
4. **OK to clean up staging data:**
   - the suite deletes, closes and frees only its own `QA` data
   - one first cleanup of old QA projects that hold devices and stock (S-150-005 on 36 projects, peripheral stock)
5. **Where it runs on deploy:** started by hand by you, or a GitHub Actions workflow in automation-tests that you trigger. (Agents never trigger CI or deploys.)
6. **Staging capacity check.** In July, 4 workers gave no speed-up. That may be staging handling sessions one at a time. Step 1 measures it before we promise 6-8 workers.

## 4. Order of work

| Step | What | Result |
|---|---|---|
| 1 | Skeleton: config, auth fixture per role, API client, data factories (customer, project in any state, device, delivery, reading, time sheet), cleanup, sweeper, report. Capacity test at 1/4/8 workers. | `npm test` runs L0 in < 1 min |
| 2 | L1: role matrix + state transitions + device/stock rules + billing arithmetic | ~150 API checks in < 5 min |
| 3 | L2 core journeys: project lifecycle, equipment assignment, delivery, readings, time sheet, invoicing, rental stop (SET) | deploy smoke < 10 min |
| 4 | L2 rest: offers per application, CRM, orders, marketplace, price list, admin, statistics, languages, tenant matrix | full run < 40 min |
| 5 | Run old and new side by side for 2 weeks, then retire the old suite (kept in git history) | one suite |

Rough size: steps 1-3 take about 1.5-2 weeks of agent work, steps 4-5 another 1-1.5 weeks. Steps 1-2 can start now. Step 3 goes faster once some test ids are in. Until the accounts exist, the role tests (point 1 of section 3) are red on purpose, with the reason "account expired".
