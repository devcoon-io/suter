---
ticket_id: 1247
status: resolved
feature: auth
resolved_date: 2026-04-12
---

# "Cannot log in after password reset"

## Problem

User reset their password via the "Forgot password" email link, set a new password, but still got "Invalid credentials" when trying to log in.

## Cause

The reset email link can be used only once. Some users opened the link, set the password, then opened the same link in a new tab and "set the password" again — the second submission silently invalidated the first.

## Solution

Ask the user to:
1. Request a new password reset email
2. Open the link ONCE, in a single tab
3. Enter the new password and submit
4. Log in with the new password — do not reopen the email link
