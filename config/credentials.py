"""Credential + URL configuration for the Suter Playwright suite.

Suter has multiple test user roles (super_user, administrator, key_user, …).
Tests select the role they need with `load_role_credentials("super_user")`,
which returns `(email, password)` pulled from the matching `<ROLE>_EMAIL` /
`<ROLE>_PASSWORD` env vars. The legacy `EMAIL` / `PASSWORD` constants are
kept as a default for tests that don't care about the role.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

import utils.prod_guard  # noqa: F401  blocks bt.sutertechnologies.com in every browser context

# Load .env early so ENVIRONMENT is available.
_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    load_dotenv(_env_file)

# URLs — switch with ENVIRONMENT=staging | prod in .env (defaults to staging).
ENVIRONMENTS = {
    "staging": "https://st.sutertechnologies.com/login",
    "prod": "https://bt.sutertechnologies.com/login",
}

_env_name = os.getenv("ENVIRONMENT", "staging").lower()
LOGIN_URL = ENVIRONMENTS.get(_env_name, ENVIRONMENTS["staging"])

# Legacy alias kept for equipment connectivity tests that target prod directly.
PROD_LOGIN_URL = ENVIRONMENTS["prod"]

# Roles defined in .env. Order matches the .env file for readability.
ROLES = (
    "super_user",
    "administrator",
    "key_user",
    "head_of_operations",
    "head_of_sales",
    "project_lead",
    "sales",
    "service_engineer",
    "mechanic",
    "supplier_user",
    "customer",
    "accounting",
)


def load_role_credentials(role: str) -> tuple[str, str]:
    """Return (email, password) for `role` from environment variables.

    Looks up `<ROLE_UPPER>_EMAIL` / `<ROLE_UPPER>_PASSWORD`. Raises if either
    is missing — the test should fail loudly rather than silently sign in as
    a different user.
    """
    key = role.upper()
    email = os.getenv(f"{key}_EMAIL")
    password = os.getenv(f"{key}_PASSWORD")
    if not email or not password:
        raise RuntimeError(
            f"Missing credentials for role '{role}'. "
            f"Set {key}_EMAIL and {key}_PASSWORD in .env or as CI env vars."
        )
    return email, password


def load_credentials() -> tuple[str, str]:
    """Default credentials.

    Priority:
      1. Generic CI env vars EMAIL / PASSWORD.
      2. SUPER_USER_* (the most common interactive default).
      3. OFFER_REQUEST_* (legacy fallback shared with suter_automation).
    """
    email = os.getenv("EMAIL")
    password = os.getenv("PASSWORD")
    if email and password:
        return email, password

    for fallback in ("SUPER_USER", "OFFER_REQUEST"):
        email = os.getenv(f"{fallback}_EMAIL")
        password = os.getenv(f"{fallback}_PASSWORD")
        if email and password:
            return email, password

    raise RuntimeError(
        "Missing credentials.\n"
        "Local: set SUPER_USER_EMAIL / SUPER_USER_PASSWORD (or any role pair) in .env\n"
        "CI: set EMAIL and PASSWORD as environment variables."
    )


EMAIL, PASSWORD = load_credentials()

# Artifacts output directory — under docs/ so the dashboard can read them.
ARTIFACTS_DIR = Path(__file__).parent.parent / "docs" / "artifacts"
