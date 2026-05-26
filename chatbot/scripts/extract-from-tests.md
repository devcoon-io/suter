# Auto-extracting knowledge from Playwright tests (sketch)

Each test file in `../tests/<feature>/test_<thing>.py` is essentially a documented user flow. A small Python script can convert them into markdown knowledge base entries.

## Approach

For each test file:

1. Parse the docstring at the top of the file → flow summary
2. Walk the `with TestSession(...) as session:` block → extract `session.step("...")` calls as numbered flow steps
3. Pull the test ID from `test_case_ids.json` to link back to the dashboard artifact
4. Write to `chatbot/knowledge/flows/<feature>/<test_name>.md`

## Frontmatter mapping

```yaml
---
test_case_id: 1.01.001
feature: auth_and_login
test_file: tests/auth_and_login/login_page/test_login_page_loads.py
artifact: docs/artifacts/1.01.001/
last_updated: <git log -1 --format=%cs>
---
```

## Why this is worth doing

- The tests are the source of truth for what flows actually work
- They stay in sync automatically (rebuild knowledge before each deploy in CI)
- Failed tests can be surfaced to the bot ("known issue: login is broken on staging") via the dashboard's artifact index

## Status

Not implemented. Write `scripts/extract_from_tests.py` when you're ready. The Worker doesn't care where the markdown comes from — anything in `knowledge/` gets picked up by `build-knowledge.mjs`.
