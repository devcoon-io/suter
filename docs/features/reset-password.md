# Reset Password

Self-service password reset flow, reachable from the login page via the
"Forgot password?" link. Users receive a one-time link by email and set
a new password from the linked page.

## Purpose

Allow an authenticated or locked-out user to set a new password
without contacting an administrator.

## Pre-conditions

- The account exists in the identity store and the email address is
  verified.
- The account is not disabled (administrator accounts can be disabled
  from the superadmin config — see
  [admin_users_list.json](../artifacts/admin_users_list/admin_users_list.json)).
- SMTP delivery to the recipient's inbox is functional.

## Steps

### Request the reset email

1. **Navigate to login.** Open `https://st.sutertechnologies.com/login`.
2. **Click "Forgot password?".** The link sits below the login button
   on the same form. Browser navigates to `/auth/forgot-password`.
3. **Enter the account email.** Use the registered email address.
4. **Submit.** Click the "Send reset link" button. A toast confirms a
   reset email has been queued. The page returns to the login screen.
5. **Open the email.** The message subject is "Reset your Suter
   password". The body contains a one-time link of the form
   `https://st.sutertechnologies.com/auth/reset-password?token=...`.
   Tokens expire after 60 minutes and are single-use.

### Set the new password

6. **Open the reset link.** The page validates the token and renders a
   form with two fields: `password` and `passwordConfirm`.
7. **Type the new password.** Must satisfy the policy: minimum 10
   characters, at least one uppercase letter, one lowercase letter, one
   digit, and one symbol. The password is case-sensitive on subsequent
   login — confirmed by
   [test_password_case_sensitivity.py](../../tests/auth_and_login/login_page/test_password_case_sensitivity.py).
8. **Confirm the new password.** The two fields must match; the submit
   button stays disabled until they do.
9. **Submit.** Click "Set new password". On success, the token is
   invalidated and the page redirects to `/login` with a green toast
   "Password updated".
10. **Log in with the new password.** Follow [login.md](login.md).

## Expected result

- New password is accepted on subsequent login.
- All existing sessions for the user are invalidated — opening another
  authenticated tab redirects to `/login` (the same behaviour exercised
  by
  [test_logout_from_all_tabs.py](../../tests/auth_and_login/session_security/test_logout_from_all_tabs.py)).
- Old password no longer authenticates.

## Failure modes

| Symptom | Cause | Recovery |
| --- | --- | --- |
| "Token expired" | More than 60 minutes since the email was sent | Repeat from step 1. |
| "Token already used" | Link was clicked twice | Repeat from step 1. |
| Email never arrives | Inbox filter, wrong address, or SMTP outage | Check spam folder; confirm address; if confirmed, escalate via [contact-customer-support.md](contact-customer-support.md). |
| "Password too weak" | Policy violation | Adjust password to meet the policy above. |
| "Passwords do not match" | Confirmation field differs | Re-type both fields. |

## Automated coverage

The current Playwright suite does **not** yet exercise the reset
password flow end-to-end (it would require an inbox fixture). The
manual smoke matrix is the canonical coverage. Adjacent tests that
share invariants:

- Password masking: [test_password_field_masked.py](../../tests/auth_and_login/login_page/test_password_field_masked.py).
- Password case sensitivity: [test_password_case_sensitivity.py](../../tests/auth_and_login/login_page/test_password_case_sensitivity.py).
- Session token storage: [test_session_token_storage.py](../../tests/auth_and_login/session_security/test_session_token_storage.py).

## Administrator-initiated reset

Super-admins can also trigger a reset on behalf of a user from
**Superadmin > Config > Admin Users**. The list view that admins land
on is exercised by
[docs/artifacts/admin_users_list/](../artifacts/admin_users_list/).
Steps:

1. Log in as super_user.
2. Open `https://st.sutertechnologies.com/superadmin/config`.
3. Click **Admin Users**.
4. In the table row for the target user, open the row action menu and
   pick **Send reset link**. The user receives the same email as in the
   self-service flow.
