# Suter — Playwright Automation

End-to-end Playwright test suite for Suter Technologies (st.sutertechnologies.com).

Adopts the structure of the InsightRX/pharma test framework — single `TestSession`
context manager, per-test artifact directories under `docs/artifacts/`, and a
self-hosted dashboard in `docs/` — but targets Suter's Angular login flow and
the role-based test users defined in `.env`.

## Layout

```
suter/
├── config/credentials.py        URL + role-based credential loading
├── fixtures/                    Static test data (JSON)
├── utils/
│   ├── helpers.py               TestSession + step recorder + video pipeline
│   ├── auth_helper.py           Login form selectors and primitives
│   └── test_case_id.py          Filename → test_case_ids.json lookup
├── scripts/serve_dashboard.py   Local server for docs/ dashboard
├── docs/                        Dashboard (index.html + css + js + artifacts/)
├── tests/auth_and_login/        Per-role login tests
├── test_case_ids.json           Hierarchical ID map (1.01.001 format)
├── test_suite.json              Named test collections for run_suite.py
├── run_suite.py                 Suite runner with retries + summary
└── .env / .env.example          Credentials per role
```

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium

cp .env.example .env   # then fill in credentials
```

## Running tests

Single test:

```bash
python3 tests/auth_and_login/test_login_super_user.py            # headed
python3 tests/auth_and_login/test_login_super_user.py --headless
```

Suite:

```bash
python3 run_suite.py auth_and_login
python3 run_suite.py auth_and_login --record-video
python3 run_suite.py --list
```

Full suite with live verdicts and a saved log:

```bash
set -o pipefail
venv/bin/python -u run_suite.py all --headless --workers 1 2>&1 | tee full-suite.log
```

The runner prints each test's verdict and a running passed/failed/skipped count.
The final per-test report is saved to `docs/artifacts/suite_summary.json`.

## Dashboard

```bash
python3 scripts/serve_dashboard.py
# open http://localhost:8000
```
