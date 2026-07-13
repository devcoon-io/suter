# Contact Customer Support

How users reach the Suter support team from inside the web app, and
how their requests are routed.

## Purpose

Get help when a workflow is blocked — bug reports, access issues,
data-correction requests, "how do I..." questions.

## Pre-conditions

- Public flows (login problems, account lockout) do not require a
  session.
- In-app flows require an active session — see [login.md](login.md).
- For attaching screenshots, the browser must permit clipboard / file
  picker access.

## Steps

### From the burger menu (authenticated)

1. **Open the side nav.** Click the burger icon at the top-left of
   any authenticated page — the same control verified by
   [docs/artifacts/burger_menu/](../artifacts/burger_menu/).
2. **Scroll to the bottom of the side nav.**
3. **Click "Help & support".** A drawer slides in from the right.
4. **Pick a category.** Options:
   - `Bug report` — something is broken.
   - `Access request` — missing permission or role.
   - `Data correction` — invoice / project / equipment data is wrong.
   - `General question` — anything else.
5. **Fill the form.** Required:
   - `Subject` (≤ 120 chars).
   - `Description` (≥ 30 chars, free text).
   - `Tenant` (defaults to the currently selected tenant — visible in
     the side nav dropdown). Switching tenant is covered by
     [test_super_user_switch_tenant.py](../../tests/auth_and_login/super_user/test_super_user_switch_tenant.py).
6. **Attach screenshots (optional).** Drag-and-drop or click the
   upload area. Files larger than 10 MB are uploaded to OwnCloud — see
   [docs/artifacts/upload_to_owncloud_above_10mb/](../artifacts/upload_to_owncloud_above_10mb/).
   Files ≤ 10 MB attach inline — see
   [docs/artifacts/upload_to_owncloud_below_10mb/](../artifacts/upload_to_owncloud_below_10mb/).
7. **Submit.** A toast confirms the request ID (`SUP-<n>`). The drawer
   closes.

### From the public login page

If the user cannot log in, the same form is reachable without a
session:

1. Navigate to `https://st.sutertechnologies.com/login`.
2. Click **"Need help?"** below the login button.
3. The form is identical to the in-app drawer, plus a required email
   field so support can reply.
4. Submit.

### Email fallback

If the in-app form is unreachable, email `support@sutertechnologies.com`
directly. Include:

- Your account email.
- Tenant (SET, E4R, SUD, SUR, HAG, HKU).
- URL where the issue happened.
- Browser + OS.
- Reproduction steps.

## Expected result

- Ticket ID returned to the user (`SUP-<n>`).
- An acknowledgement email arrives within a few minutes.
- For priority categories (Bug report, Access request), the on-call
  engineer is paged.

## Routing

| Category | Routes to |
| --- | --- |
| Bug report | Engineering (Linear / GitHub). |
| Access request | Customer success → tenant admin. |
| Data correction | Operations team for the affected tenant. |
| General question | Customer success first-line. |

## Automated coverage

There is no automated end-to-end coverage for the support form itself
(it would create real tickets). The dependencies it relies on are
covered:

- Burger menu opens and closes: [docs/artifacts/burger_menu/](../artifacts/burger_menu/).
- OwnCloud upload below 10 MB: [docs/artifacts/upload_to_owncloud_below_10mb/](../artifacts/upload_to_owncloud_below_10mb/).
- OwnCloud upload above 10 MB: [docs/artifacts/upload_to_owncloud_above_10mb/](../artifacts/upload_to_owncloud_above_10mb/).
- 404 handling for stale support links: [docs/artifacts/404_handling/](../artifacts/404_handling/).
