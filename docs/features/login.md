# Login

End-to-end walkthrough of the Angular login flow at
`https://st.sutertechnologies.com`. The same form is reused for every
role (super_user, head_of_sales, head_of_operations, sales,
project_lead, key_user, mechanic, service_engineer, accounting,
supplier_user, administrator, customer).

## Purpose

Authenticate against the Suter web app, receive a session, and land on
the role-appropriate dashboard.

## Pre-conditions

- Valid credentials for the target role configured in `.env`
  (see [config/credentials.py](../../config/credentials.py) — `EMAIL`,
  `PASSWORD`, and the per-role `*_EMAIL` / `*_PASSWORD` pairs).
- Network access to `st.sutertechnologies.com`.
- Stage banners must be visible — they indicate the environment
  ("STAGE" vs. production) and are asserted by
  [test_stage_banner_displayed.py](../../tests/auth_and_login/login_page/test_stage_banner_displayed.py).

## Steps

1. **Navigate to login.** `GET https://st.sutertechnologies.com/`. The
   browser is redirected to `/login` if no session cookie is present.
2. **Verify login form is rendered.** Expect:
   - `input[formcontrolname="username"]` (email field)
   - `input[formcontrolname="password"]` (password field, type=password)
   - `button[type="submit"]:has-text("login")`
   - "STAGE" banners in screen corners.
3. **Fill the email field.** Use the role's email
   (e.g. `SALES_EMAIL`).
4. **Fill the password field.** The field must mask input — covered by
   [test_password_field_masked.py](../../tests/auth_and_login/login_page/test_password_field_masked.py).
5. **Submit the form.** Click the login button. The form posts
   credentials to the backend; a JWT session is established.
6. **Wait for redirect away from `/login`.** The URL changes to the
   role's landing page (typically `/dashboard` or `/projects`).
7. **Confirm authenticated UI is visible.** The logout button is present
   in the side nav; the role-appropriate menu items are rendered.

## Expected result

- URL no longer contains `/login`.
- Side nav shows the role's menu (super_user sees everything;
  mechanic, sales, supplier_user see role-restricted subsets).
- Selected tenant is the user's default (super_user defaults to a
  configured tenant per
  [test_super_user_default_tenant.py](../../tests/auth_and_login/super_user/test_super_user_default_tenant.py)).

## Failure modes

| Symptom | Covered by |
| --- | --- |
| Wrong password | [test_invalid_credentials_error.py](../../tests/auth_and_login/login_page/test_invalid_credentials_error.py) |
| Empty email or password submitted | [test_required_fields_validation.py](../../tests/auth_and_login/login_page/test_required_fields_validation.py) |
| Password is case-sensitive | [test_password_case_sensitivity.py](../../tests/auth_and_login/login_page/test_password_case_sensitivity.py) |
| Session token storage | [test_session_token_storage.py](../../tests/auth_and_login/session_security/test_session_token_storage.py) |
| Session timeout | [test_session_timeout.py](../../tests/auth_and_login/session_security/test_session_timeout.py) |
| Tenant isolation across users | [test_tenant_isolation.py](../../tests/auth_and_login/session_security/test_tenant_isolation.py) |

## Automated coverage

- Generic login (default role): [tests/auth_and_login/login_page/](../../tests/auth_and_login/login_page/) — login form rendering, validation, masking.
- Per-role login + sidebar + tenant access (one file per role under
  [tests/auth_and_login/](../../tests/auth_and_login/)), e.g.
  [test_super_user_login.py](../../tests/auth_and_login/super_user/test_super_user_login.py),
  [test_sales_login.py](../../tests/auth_and_login/sales/test_sales_login.py),
  [test_mechanic_login.py](../../tests/auth_and_login/mechanic/test_mechanic_login.py).
- Artifacts: [docs/artifacts/login/](../artifacts/login/),
  [docs/artifacts/login_redirecting_to_dashboard/](../artifacts/login_redirecting_to_dashboard/),
  and one folder per per-role test.

## Shared helpers

The reusable Playwright primitives live in
[utils/auth_helper.py](../../utils/auth_helper.py):

- `goto_login(page, LOGIN_URL)`
- `fill_credentials(page, email, password)`
- `click_login(page)`
- `assert_login_form(page)`
- `assert_url_left_login(page)`
- `assert_logout_visible(page)`
