# soul.md

What the README cannot tell you. The README covers layout and commands. This covers the things
that cost time to learn, and the rules that are not negotiable.

Read this before touching anything.

---

## 1. What this project actually is

This repo is **not the product**. It is the QA suite that interrogates the product.

- **`/Users/romanklym/Code/Work/suter`** (this repo): 327 Playwright tests in Python across 15
  domains, plus helpers, a run report dashboard, and run artifacts.
- **`/Users/romanklym/Code/Work/heater-silo`**: the actual application. Angular 14.2.7 client
  (`client-ts/`) and a Node/Express + Mongoose API (`api/`).

Confusing the two wastes a real amount of time. If you go looking for `api/app/controllers/` in
this repo you will not find it, conclude the code does not exist, and report a false finding. That
has happened. When a task says "read the code", it almost always means `heater-silo`.

The product is a rental and service management system for industrial heating, cooling and
dehumidification equipment, multi-tenant, with an Abacus ERP integration behind invoicing.

## 2. Where the truth lives

**Staging is `https://st.sutertechnologies.com`. It is the only environment you may touch.**

Branch topology, which is genuinely counterintuitive:

- Staging deploys from **`staging-new`**, not from `staging`.
- **`origin/staging` has been frozen since 10 August** at `70479dab3`. It looks like a live branch.
  It is not. Judging "is this deployed" against it gives the wrong answer every time.
- `development` and `master` move, but staging does not serve them.

**`git fetch` fails silently.** As the git account `romaklym` it prints `Repository not found` and
**still exits 0**. Your refs then quietly rot, and you confidently report that a merged commit is
unmerged. Fetch as `romanastarios`:

```bash
git -c http.extraheader="AUTHORIZATION: basic $(printf 'x-access-token:%s' "$(gh auth token -u romanastarios)" | base64)" fetch origin --prune
```

This trap has produced a wrong answer at least five times, including once after being written down.
**Re-fetch immediately before any merge claim**, and prefer `git merge-base --is-ancestor` over
reading commit dates.

## 3. Standing rules

Non-negotiable. These come from Roman and they do not expire between sessions.

1. **Never touch production.** Anything on staging is fair game.
2. **Never deploy, push, merge or change a branch without being told to**, each time, explicitly.
3. **Never name anything in the app starting with `ZZ`.** Not projects, tools, price lists, product
   groups, customers, nothing.
4. **Never use an em dash.** Not in chat, reports, drafts, commit messages or code comments.
   Restructure the sentence instead.
5. **Completing an invoice submits to Abacus.** It is outward facing and needs fresh permission
   every single time. Reading billing figures is fine. Preparation is fine if reversible.
6. **Do not test the DIV tenant.** It is not testable.
7. **Do not reset or enter passwords or 2FA codes.**
8. **This repo is public and `docs/artifacts/` is tracked.** Screenshots only. Never commit customer
   data, real names, addresses or credentials.
9. Run the suite with `--workers 1`. Measured: parallelism gives 0.91x, so no speedup at all, and it
   breaks six tests that pass serially.

## 4. The tenants

Eight exist, seven are testable. Tenant matters more than it looks: price lists, PDF branding,
currency and available data all differ.

| Tenant | Country | Currency | Notes |
|---|---|---|---|
| SET | CH | CHF | The data-rich one. Default choice when the tenant does not matter. |
| SUR | CH | CHF | Shares SET's work-class price lists via `getGroupCompanyId`. |
| SUD | DE | EUR | |
| HAG | CH | CHF | Currency field is empty, normalises to CHF. |
| HKU | DE | EUR | Thin data. |
| E4R | AT | EUR | Thin data. |
| EBR | DE | EUR | Was empty, now has customers and is testable end to end. |
| DIV | none | none | Do not test. |

Data gaps are the most common cause of a false negative. If a dropdown is empty, ask whether the
tenant simply has no such records before reporting a defect. Create what you need rather than
reporting a phantom failure.

## 5. Traps that have burned us

Each of these produced a wrong verdict at least once.

- **`page.is_visible(timeout=...)` is a silent no-op.** It does not wait. Use `expect()` or
  `wait_for`. This broke dialog and equipment detection and produced confident false failures.
- **Always run at 1920x1080.** A default headless viewport is 800x600 and clips right-hand buttons,
  so the button you are about to report as missing is simply off-screen.
- **A missing feature is often a permission-gated feature.** Check the SuperAdmin permission page
  before declaring anything absent. This produced a wrong verdict on the SEPA folder in SILO-2168.
- **Lingering CDK backdrops swallow clicks.** Use `force=True`.
- **The U+2019 right single quote** appears in labels where you would type an ASCII apostrophe.
- **Every stage transition pops an Abacus confirm modal** that silently blocks later clicks. Call
  `confirm_abacus_prompt()` in any new transition test.
- **Never judge a deploy on a pre-deploy record.** A project created before the change does not
  exercise the change. Create fresh data.
- **PDFs are generated client-side by jsPDF**, so an old project picks up the current build. That
  cuts both ways: it makes PDFs easy to re-test, and it means a PDF can change without the project
  changing.
- **`POST /api/projectChangeStateNext` intermittently returns Cloudflare 502.** The kanban route
  `POST /api/projectChangeState` works as a fallback.

## 6. How a ticket gets tested

The loop that produces a verdict worth sending to a developer:

1. **Read the ticket and every comment.** Developers routinely describe work in comments that is
   not in the ticket body, including required migrations and manual post-deploy steps. Skipping the
   comments means missing the deploy dependencies entirely.
2. **Establish whether it is even deployed**, using the fetch and merge-base discipline in section 2.
   A large fraction of tickets sitting in Test are not on staging at all, and everything downstream
   of that question is wasted effort if you get it wrong.
3. **Exercise the real UI on fresh data you create**, and read the persisted state back from the
   API. The screen can happily show a value that was never saved.
4. **Read the code** in `heater-silo` for the mechanism, not just the symptom. A verdict that names
   the failing line is worth ten that describe a symptom.
5. **Try to refute your own finding** before reporting it. A false PASS is worse than a false FAIL,
   and a false FAIL costs a developer's afternoon.

## 7. What a verdict looks like

Three parts, every time:

- **Supposed to be:** the expected behaviour in one line, taken from the ticket.
- **How it is:** what actually happened, with a screenshot, an API response body, or an extracted
  PDF line. Quote real values.
- **Verdict:** PASS, FAIL, PARTIAL or UNVERIFIED, and for anything shipping, **safe to deploy or
  not, and why**.

Say what you created on staging, by name and id. Say what you could not check and why. "Unverified,
because the dialog would not open" is a useful answer. A guess dressed as a result is not.

Prefer the arithmetic over the adjective. "Bills 0.00 where 792.00 is correct, 11 days x 58.00 plus
11 days x 14.00" lands. "Invoicing seems broken" does not.

## 8. The failure modes that actually matter

Ranked by how much damage they do in this product:

1. **Silent wrong numbers.** Invoicing that quietly bills zero, or bills twice, or bills the wrong
   period. Nobody sees an error, the money is just wrong, and it reaches Abacus. Hunt these first.
2. **Silent data loss.** A field that saves on one screen and is dropped on another, with a success
   toast either way.
3. **State left inconsistent.** Equipment belonging to neither a storage nor a project, a template
   pointing at a deleted record, an approval flag flipped without the work being done.
4. Cosmetic and translation issues. Real, worth reporting, never worth blocking a release over
   unless they are customer-facing text on a PDF.

Anything that fails loudly is comparatively safe. The bugs worth your attention are the ones that
succeed convincingly.

---

*Keep this file honest. If something here turns out to be wrong, fix it here rather than working
around it, because the next person will trust it.*
