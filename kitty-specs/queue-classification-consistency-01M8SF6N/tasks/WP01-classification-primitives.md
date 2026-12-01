---
work_package_id: WP01
title: Semantic classification and mode-budget primitives
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-003
- NFR-001
- NFR-002
- NFR-003
- C-001
- C-002
- C-003
- SC-001
- SC-003
planning_base_branch: codex/queue-classification-consistency
merge_target_branch: codex/queue-classification-consistency
branch_strategy: Planning artifacts for this mission were generated on codex/queue-classification-consistency. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into codex/queue-classification-consistency unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
history:
- at: '2026-12-01T19:02:00Z'
  actor: codex
  action: Prompt generated through tasks workflow
agent_profile: reviewer-renata
authoritative_surface: scripts/issue_queue/
create_intent:
- tests/issue_queue/test_policy.py
execution_mode: code_change
owned_files:
- scripts/issue_queue/policy.py
- scripts/issue_queue/model.py
- scripts/issue_queue/prompts/classifier.md
- tests/issue_queue/test_inference.py
- tests/issue_queue/test_policy.py
role: reviewer
tags: []
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile
Load implementer-ivan via /spk-charter-profile-load and implement context. Read this
mission's spec/plan/research/contracts/reasons. Parent confirmed interfaces and full
arc; no phase questions. You are not alone: own only listed files, preserve others.
Orchestrator owns lifecycle/commits/mission artifacts and WP02 owns remaining surfaces.

## Objective and branch
Deliver meanings/evidence-first rules rather than keyword guesses and provide the
mode-cap primitive with a LIVE production inference caller. Use only workspace from
`spec-kitty agent action implement WP01 --agent codex --profile implementer-ivan --mission queue-classification-consistency-01M8SF6N`.
Final local target codex/queue-classification-consistency. No branch/worktree/state
edits, commits by worker, remote publication, API/model/workflow calls or installations.

## T001 — Red controls before implementation
Use existing offline transports and neutral fixtures. Add meaningful tests for optional
type_definitions: exact configured keys, nonempty bounded values, no control chars,
too many/unknown/missing keys, defensive copy, absent map leaves normalized policy/hash
unchanged. Supplied custom meanings must reach actual production classifier payload.
Fallback established meanings are filtered to configured names, never expand allowed
native types; unknown custom meanings must be treated as ambiguity in prompt guidance.

Actual Messages payload controls must prove type meanings plus evidence-first
Research/Debt/Bug and label-retention rules are delivered by production prompt/context,
not a test-created prompt. Include relevant public issue84 body/request evidence:
Windows measurement before choosing remedy (Research), with current fitting tooling /
Windows metadata; contrast a known broken contract requiring diagnosis (Bug), concrete
behavior-preserving cleanup (Debt), and a wrong-area routing case that must not freeze
an existing unsuitable label. No runtime issue-ID conditions or keyword classifier.
Mocks prove context/guidance/validation only; do NOT claim semantic model accuracy.

Test effective_target_limit: max_targets3/max_calls4 -> classify2/group3; odd call
budgets, max_targets cap, minimal group-only budget, disabled/empty input and unknown
mode handling. Pre-inference excess must fail before authentication/paid requests,
with safe usage. Capture red evidence before source edits.

## T002 — Definitions and evidence-first producer rules
Add optional trusted type_definitions to strict policy. When present, exact keys equal
all configured types, <=100 entries, each nonempty/control-free <=1000 characters.
When absent do not add a normalized field/change policy hash. Established fallback:
Bug existing intended/documented contract violated; Feature adds/changes user-facing
capability; Documentation docs-only; Research gathers evidence before choosing remedy;
RFC concrete design/policy for decision; Debt internal structure/maintainability while
preserving intended behavior. Supply only definitions for configured names. Explicit
map takes precedence; custom undefined type is not guessed. No new schemas/permissions.

Classifier production context includes definitions beside names/label catalog.
Guidance: assess requested work and known contracts; investigation/measurement without
established violated contract is Research, concrete structure-only maintenance is Debt,
known broken contract remains Bug even if diagnosis/refactoring follows. Test/infra
location and words alone do not decide type. Existing native type is evidence, not a
freeze. Abstain when evidence cannot distinguish meanings.

Retain managed labels whose catalog meaning still clearly fits; change/remove only
for concrete issue scope, add secondary areas/platform only with specific support.
Do not freeze wrong labels (routing outside control-suite is the counterexample).
Keep complete desired classifier labels and existing prose/evidence safety rules.
No output repair, normalization, retry, priority judgment or deeper diagnosis.

## T003 — Budget primitive and verification
Implement pure effective_target_limit in policy.py: group max_targets; classification
modes min(max_targets,max_calls//2). Have model's production preflight call it before
any paid request, rejecting excess target work conservatively. WP02 will integrate
collector stride/selection and snapshot validation; export a small stable helper.
No unused public helper allowed at this WP's review. Preserve disabled/empty zero-cost
paths and group one-call semantics. Do not raise global budget ceilings.

Run full issue_queue tests via /tmp/queue-agents-test-venv, Ruff and strict mypy (new
test module increases file count). No installation/live requests. Return exact red/
green evidence, changed files and handoff helper name; freeze for independent review.
Any out-of-map change needs orchestrator coordination first.

## Definition of Done and reviewer guidance
FR-001/002 and primitive portion of FR-003 have production-path evidence. No keyword /
ID heuristic or unilateral type freeze. Optional policy compatibility/hash preserved;
context provides real meanings; all new helpers have production callers; mode preflight
prevents over-budget paid work. Existing 305 tests plus controls pass with lint/type.
WP02 owns remaining integration and docs, so do not claim collector/guard complete.
Review delivery/non-vacuity and ambiguity honestly; live Research canary remains parent.
