---
work_package_id: WP01
title: Align prompt evidence fields
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-003
- NFR-001
- NFR-002
- C-001
- C-002
- SC-001
- SC-002
- SC-003
planning_base_branch: codex/queue-prompt-contract
merge_target_branch: codex/queue-prompt-contract
branch_strategy: Planning artifacts for this mission were generated on codex/queue-prompt-contract. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into codex/queue-prompt-contract unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
history:
- at: '2026-12-01T17:07:00Z'
  actor: codex
  action: Prompt generated through tasks workflow
agent_profile: implementer-ivan
authoritative_surface: scripts/issue_queue/prompts/
create_intent: []
execution_mode: code_change
owned_files:
- scripts/issue_queue/prompts/classifier.md
- scripts/issue_queue/prompts/organizer.md
- scripts/issue_queue/prompts/grouping.md
- tests/issue_queue/test_inference.py
- scripts/issue_queue/README.md
- docs/runbooks/issue-queue-agents.md
- docs/design/architecture/issue-queue-agents.md
- docs/design/architecture/data/issue-queue-agents.json
role: implementer
tags: []
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile
Use /spk-charter-profile-load for implementer-ivan; load implement context. Read
mission spec/plan/research/contract/reasons. User approved full arc, no phase questions.
You are not alone; preserve others' edits. Orchestrator owns lifecycle/commits and
mission artifacts. Delegated worker owns only prompts/tests; orchestrator handles docs.

## Objective
Remove field ambiguity in three producer prompts. Evidence IDs belong only in
evidence arrays; rationale/summary are normal prose. Preserve all safety validation.

## Branch Strategy
Use only workspace from `spec-kitty agent action implement WP01 --agent codex --profile implementer-ivan --mission queue-prompt-contract-01M8S8XS`.
Final local target codex/queue-prompt-contract. No manual branch/worktree/state edits,
commits by worker, push/PR/remote merge, real API call or workflow dispatch.

## T001 — Red and regression controls
Before prompt edits, add meaningful production prepare or Messages-payload assertions
for all three stages that demonstrate field rules are delivered by real prompt
loading. Do not test a separate literal/substitute prompt. Avoid brittle whole-text
snapshots; constrain explicit evidence-array exclusivity, prohibited scheme references
in free text, and normal-prose examples for every affected field.

Use exact captured public application rationale from
/tmp/agent-bus-preview-46697865427/rejected/rejected-proposal.json as a neutral fixture;
retain only rationale, not provider/identity envelopes. It is416characters and begins
issue:59. Unchanged validation must reject it while same-fixture test-only replacement
of that one reference to Issue 59 passes. This is not production response normalization.
Cover classifier rationale, organizer rationale, nested duplicate rationale and group
rationale with appropriate valid collected evidence. For group summary use a separate
under-120-character pair changing only issue:59 to Issue 59; all membership/evidence
and other fields identical, so length cannot mask the scheme guard. Include colon-space
valid prose. Preserve existing URI/HTML/mention rejection and required evidence IDs.
No real requests. Save exact red log before prompt edits; record final counts.

## T002 — Prompt-only production fix
Classifier: evidence array cites target issue:N and relevant collected IDs; those
strings appear ONLY there, never rationale. Use normal prose references such as Issue59.
Organizer: top-level evidence and each duplicate evidence cite required collected IDs;
both top-level and each duplicate rationale use normal prose only. For duplicate
evidence keep both target and duplicate issue identifiers as existing validation requires.
Grouping: each group evidence cites every member plus relevant collected IDs; group
summary and rationale use normal prose only. Retain120/500 character/single-line budgets.

Explicitly prohibit scheme-shaped strings and any colon not followed by a space in
these free-text fields, plus existing mentions/HTML/URLs/links. Scope that restriction
to prose fields, not JSON syntax or evidence IDs. Add compact valid field examples
where helpful. Do not change schemas or add provider constraints/dependencies.

FROZEN: proposals.py/model.py/__main__.py/writer.py/policy.py, workflow, schemas,
credentials, permissions, policy data, labels, priorities, issue authority. No repair,
normalization or retries; no additional diagnostic machinery or broader hardening.

## T003 — Docs/checks
Orchestrator updates CLI reference, operator runbook and architecture narrative/JSON
to state field distinction and observed cause only for the captured preview. Earlier
discarded response remains unknown; successful hosted preview/write/replay remain
root gates. No exact pin/provider configuration changes by this WP.

Use existing /tmp/queue-agents-test-venv: full issue_queue suite (296baseline plus
regressions), Ruff, strict mypy12files. Docs/architecture/generated standards checks
and whitespace checks. No installations/host work/network. Return red/green logs,
counts, changed files and any deviations; freeze for independent review.

## Definition of Done
FR-001–003 visibly satisfied; production payload tests fail before prompt change and
pass after; unchanged validators reject bad and accept paired valid text at every
affected field. Only listed prompts/tests/docs changed. Quality checks and independent
review pass. No live-pilot success claim or unauthorized actions.

## Reviewer Guidance
Read actual prompt delivery in production request preparation, not helper strings.
Check nested rationale and group summary instruction coverage. Inspect captured
fixture exactness and paired-only reference change, independent short summary budget,
required evidence preserved, no frozen runtime/source/schema edits. Validate scope
and non-vacuity. Return findings/verdict; orchestrator records state through CLI.
