---
work_package_id: WP01
title: Preserve the complete bounded priority catalog
dependencies: []
requirement_refs:
- FR-001
- FR-002
- C-001
- C-002
- C-003
- SC-001
- SC-002
planning_base_branch: codex/queue-priority-capacity
merge_target_branch: codex/queue-priority-capacity
branch_strategy: Planning artifacts for this mission were generated on codex/queue-priority-capacity. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into codex/queue-priority-capacity unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
history: []
agent_profile: reviewer-renata
authoritative_surface: scripts/issue_queue/
create_intent: []
execution_mode: code_change
model: gpt-6.2-sol
owned_files:
- scripts/issue_queue/policy.py
- tests/issue_queue/test_policy.py
role: reviewer
tags: []
tracker_refs: []
---

# WP01 — Preserve the complete bounded priority catalog

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in
the frontmatter, and behave according to its guidance before parsing this prompt.

- **Profile**: `python-pedro`
- **Role**: `implementer`
- **Agent/tool**: `codex`

---

## Objective

Accept the existing sixteen-label priority catalog unchanged, with a fixed
inclusive maximum of twenty. Retain the twenty-one-label and malformed-input
refusals through the existing public policy validator.

## Context

The operator requested practical queue enrollment while preserving each existing
label scheme. The current ten-label maximum rejects a verified sixteen-entry
catalog; excluding names would hide existing human priorities from later logic.
The approved plan requires one production-line change and focused tests only.
Read `spec.md`, `plan.md`, `research.md`, `data-model.md` and `reasons-canvas.md`
from this mission directory. The independent post-plan review already approved.

## Branch Strategy

- Mission topic: `kitty/mission-queue-priority-capacity-01M8VY5J`.
- Planning and consolidation target: `codex/queue-priority-capacity`.
- Claim and execution allocation belong to Spec Kitty; do not create or switch
  worktrees, fabricate workflow state, or choose an implementation base manually.
- For this single-branch mission, use the clean execution checkout returned by
  the canonical implementation action. Preserve unrelated changes.

Implementation command:

```sh
spec-kitty agent action implement WP01 --agent codex --mission queue-priority-capacity-01M8VY5J
```

### Subtask T001: Capture focused catalog regression tests

**Purpose**: Demonstrate the observed enrollment blocker before changing code.

1. In `tests/issue_queue/test_policy.py`, build one valid shared fixture containing
   the actual sixteen public priority-label names and descriptions.
2. Call production `validate_policy`; assert the accepted mapping equals the
   original mapping and the original fixture remains unchanged.
3. Extend that fixture to twenty well-formed entries for a positive boundary,
   and to twenty-one for the corresponding refusal.
4. Mutate a description on the valid sixteen-entry fixture to prove existing
   malformed-description validation remains active.
5. Run focused tests with the old ten-label maximum and capture the expected
   failures for the valid sixteen- and twenty-label inputs.

**Files**: `tests/issue_queue/test_policy.py`; a small fixture and focused cases.
**Validation**: Refusals have same-fixture positive controls; valid inputs fail
before the fix. Do not add a broader syntax, ownership or integration matrix.

### Subtask T002: Raise only the fixed catalog maximum

**Purpose**: Admit the full existing scheme without changing its interpretation.

1. In `scripts/issue_queue/policy.py`, change the sole priority-label cardinality
   comparison from ten to twenty.
2. Keep the error message, policy shape, copying behavior and other checks intact.
3. Rerun the focused tests and confirm sixteen and twenty are accepted unchanged,
   while twenty-one and the malformed-description case are refused.

**Files**: `scripts/issue_queue/policy.py`; exactly one production-line change.
**Validation**: Inspect the diff for accidental changes to label semantics,
managed-label disjointness, membership checks, schema, writer or authentication.

### Subtask T003: Verify and hand off the bounded change

**Purpose**: Supply concise evidence for native independent review and rollout.

1. Run the existing full `tests/issue_queue` suite once after focused tests pass.
2. Run project-configured Ruff and strict mypy checks; run required documentation
   validation for authored mission evidence. Do not add tooling or dependencies.
3. Inspect the committed range and stage only the two owned code/test files for
   the implementation commit. Record TDD and verification evidence concisely.
4. Record subtask completion through `spec-kitty agent tasks mark-status`;
   markdown reference rows are not workflow status.

**Validation**: Report actual results and unperformed checks. No GitHub issue or
label writes, inference, credential changes, activation or live grouping occur.
The parent owns remote publication and live enrollment canaries.

## Definition of Done

- FR-001 and FR-002 have focused positive/refusal proof through `validate_policy`.
- T001, T002 and T003 have canonical completion records and actual test evidence.
- Production diff changes only the fixed maximum from ten to twenty.
- All existing applicable tests and configured quality checks pass.
- Native independent review can assess the exact committed change and evidence.

## Risks

Do not omit legacy names, rewrite their descriptions, mutate fixtures during
validation, make the maximum configurable, or broaden this into unrelated hardening.

## Reviewer Guidance

Verify the real catalog is preserved in full, twenty is inclusive, twenty-one is
refused, and malformed descriptions remain rejected on a positive fixture.
Check that the tests exercise the public production validator and detect the
old bound. Confirm the one-line production scope and absence of operational writes.
