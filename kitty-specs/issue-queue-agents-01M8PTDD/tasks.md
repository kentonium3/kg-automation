---
tags: [issue-queue, automation]
---
# Work Packages: Shared issue queue administration

Inputs: spec.md, plan.md, research.md, data-model.md and contracts/queue-administration.md in this mission.
Tests are required by the approved specification. Subtasks are event-sourced reference rows, never checkboxes.

## Subtask Index

| ID | Description | WP | Parallel |
|---|---|---|---|
| T001 | Write production collection contract tests | WP01 | no |
| T002 | Implement strict policy contract | WP01 | no |
| T003 | Implement bounded GitHub transport | WP01 | no |
| T004 | Build snapshot and ownership evidence | WP01 | no |
| T005 | Verify collection boundaries and document interfaces | WP01 | no |
| T006 | Write model boundary tests first | WP02 | no |
| T007 | Implement narrow direct WIF authentication | WP02 | no |
| T008 | Implement structured output and local validation | WP02 | no |
| T009 | Write classifier and organizer prompts | WP02 | no |
| T010 | Wire explicit inference chain and budgets | WP02 | no |
| T011 | Write writer acceptance tests first | WP03 | no |
| T012 | Implement deterministic authority and ownership | WP03 | no |
| T013 | Implement authenticated pending receipts and replay | WP03 | no |
| T014 | Implement duplicate and symptom grouping links | WP03 | no |
| T015 | Verify readback failure and observable outcomes | WP03 | no |
| T016 | Build CLI production path with contract tests | WP04 | no |
| T017 | Implement pinned three-job reusable workflow | WP04 | no |
| T018 | Document operations and architecture together | WP04 | no |
| T019 | Prepare private pilot adapter contract and dry-run acceptance | WP04 | no |
| T020 | Run integrated tests and docs validation | WP04 | no |

## Work Package WP01: Trusted policy and bounded collection (Priority: P1)

**Goal**: Trusted policy and bounded collection.
**Prompt**: tasks/WP01-policy-and-collection.md
**Requirement Refs**: FR-001, FR-008, NFR-001, NFR-002, C-001, C-005
**Dependencies**: None.
**Independent Test**: Public production interface contract tests demonstrate required effects and same-fixture guarded refusals.

### Included Subtasks

T001 Write production collection contract tests (WP01)
T002 Implement strict policy contract (WP01)
T003 Implement bounded GitHub transport (WP01)
T004 Build snapshot and ownership evidence (WP01)
T005 Verify collection boundaries and document interfaces (WP01)

### Implementation Notes
Test-first; enforce the interface boundary and owned files in the prompt. No private pilot data in public source.
### Parallel Opportunities
Read-only research/review can proceed independently. Implementation follows explicit dependencies to avoid shared-package integration races.
### Risks & Mitigations
Guard live authority and credential separation; abstain on incomplete evidence.

## Work Package WP02: Two prompts and federated structured inference (Priority: P1)

**Goal**: Two prompts and federated structured inference.
**Prompt**: tasks/WP02-structured-inference.md
**Requirement Refs**: FR-002, FR-003, FR-004, FR-005, NFR-001, NFR-002, C-001, C-002
**Dependencies**: Depends on WP01.
**Independent Test**: Public production interface contract tests demonstrate required effects and same-fixture guarded refusals.

### Included Subtasks

T006 Write model boundary tests first (WP02)
T007 Implement narrow direct WIF authentication (WP02)
T008 Implement structured output and local validation (WP02)
T009 Write classifier and organizer prompts (WP02)
T010 Wire explicit inference chain and budgets (WP02)

### Implementation Notes
Test-first; enforce the interface boundary and owned files in the prompt. No private pilot data in public source.
### Parallel Opportunities
Read-only research/review can proceed independently. Implementation follows explicit dependencies to avoid shared-package integration races.
### Risks & Mitigations
Guard live authority and credential separation; abstain on incomplete evidence.

## Work Package WP03: Safe writer, receipts and issue relationships (Priority: P1)

**Goal**: Safe writer, receipts and issue relationships.
**Prompt**: tasks/WP03-validated-reconciliation.md
**Requirement Refs**: FR-002, FR-003, FR-004, FR-005, FR-006, FR-008, NFR-003, NFR-004, C-001, SC-001, SC-002
**Dependencies**: Depends on WP02.
**Independent Test**: Public production interface contract tests demonstrate required effects and same-fixture guarded refusals.

### Included Subtasks

T011 Write writer acceptance tests first (WP03)
T012 Implement deterministic authority and ownership (WP03)
T013 Implement authenticated pending receipts and replay (WP03)
T014 Implement duplicate and symptom grouping links (WP03)
T015 Verify readback failure and observable outcomes (WP03)

### Implementation Notes
Test-first; enforce the interface boundary and owned files in the prompt. No private pilot data in public source.
### Parallel Opportunities
Read-only research/review can proceed independently. Implementation follows explicit dependencies to avoid shared-package integration races.
### Risks & Mitigations
Guard live authority and credential separation; abstain on incomplete evidence.

## Work Package WP04: Reusable workflow, CLI and operational pilot package (Priority: P1)

**Goal**: Reusable workflow, CLI and operational pilot package.
**Prompt**: tasks/WP04-hosted-delivery-and-operations.md
**Requirement Refs**: FR-007, FR-009, FR-010, NFR-001, NFR-002, NFR-003, NFR-004, C-003, C-004, C-005, SC-003, SC-004, SC-005
**Dependencies**: Depends on WP03.
**Independent Test**: Public production interface contract tests demonstrate required effects and same-fixture guarded refusals.

### Included Subtasks

T016 Build CLI production path with contract tests (WP04)
T017 Implement pinned three-job reusable workflow (WP04)
T018 Document operations and architecture together (WP04)
T019 Prepare private pilot adapter contract and dry-run acceptance (WP04)
T020 Run integrated tests and docs validation (WP04)

### Implementation Notes
Test-first; enforce the interface boundary and owned files in the prompt. No private pilot data in public source.
### Parallel Opportunities
Read-only research/review can proceed independently. Implementation follows explicit dependencies to avoid shared-package integration races.
### Risks & Mitigations
Guard live authority and credential separation; abstain on incomplete evidence.
