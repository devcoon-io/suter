# Tenant lifecycle findings

Last verified: 15 July 2026 (staging)

The lifecycle tests select the last Offered project, set its invoice issuer,
complete the Ordered, Ready, Active, and Invoicing checklists, and verify that
the project reaches the next Kanban state.

| Tenant | Result | Evidence |
| --- | --- | --- |
| HAG | Pass | Existing lifecycle coverage passes through Invoicing. |
| E4R | Pass | All 23 lifecycle steps passed, including the final Invoicing-state check. |
| HKU | Blocked after Ordered checklist | The project accepts the Ordered checklist, but does not move to the Ordered Kanban column. |
| EBR | Blocked before start | There is no Offered project to open. |

## Staging defects found

1. **HKU — Ordered transition does not complete.** The lifecycle test saved an
   invoice issuer, clicked Ordered, and completed the Ordered checklist. It
   then timed out waiting for the project in the Ordered Kanban column. The
   final screen still exposes the Ordered action on the project, showing that
   the transition was not committed. See
   `docs/artifacts/project_lifecycle_hku/`.
2. **EBR — no Offered project.** The lifecycle cannot begin because EBR's
   Offered column has no project card. This follows from the missing project
   customer configuration found during EBR project creation. See
   `docs/artifacts/project_lifecycle_ebr/` and
   `tests/create_project/TENANT_CREATION_FINDINGS.md`.

These cases intentionally remain failing so that resolving the tenant setup or
HKU transition issue produces a visible test recovery.
