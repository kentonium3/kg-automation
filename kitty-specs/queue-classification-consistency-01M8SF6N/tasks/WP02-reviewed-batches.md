---
work_package_id: WP02
title: Bounded manual batches and reviewed effective actions
dependencies:
- WP01
requirement_refs:
- FR-003
- FR-004
- FR-005
- FR-006
- FR-007
- NFR-001
- NFR-002
- NFR-003
- C-001
- C-002
- C-003
- SC-002
- SC-003
- SC-004
planning_base_branch: codex/queue-classification-consistency
merge_target_branch: codex/queue-classification-consistency
branch_strategy: Planning artifacts for this mission were generated on codex/queue-classification-consistency. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into codex/queue-classification-consistency unless the human explicitly redirects the landing branch.
subtasks:
- T004
- T005
- T006
- T007
history:
- at: '2026-12-01T19:02:00Z'
  actor: codex
  action: Prompt generated through tasks workflow
agent_profile: reviewer-renata
authoritative_surface: scripts/issue_queue/
create_intent: []
execution_mode: code_change
owned_files:
- scripts/issue_queue/snapshot.py
- scripts/issue_queue/proposals.py
- scripts/issue_queue/writer.py
- scripts/issue_queue/__main__.py
- .github/workflows/issue-queue-reusable.yml
- tests/issue_queue/test_collection.py
- tests/issue_queue/test_writer.py
- tests/issue_queue/test_cli_workflow.py
- scripts/issue_queue/README.md
- docs/runbooks/issue-queue-agents.md
- docs/design/architecture/issue-queue-agents.md
- docs/design/architecture/data/issue-queue-agents.json
role: reviewer
tags: []
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile
Load implementer-ivan and implement context. Read mission artifacts and WP01 outputs;
parent approved interfaces/full arc. You are not alone; own listed files only, preserve
WP01/public-adapter work. Orchestrator owns state/commits/mission artifacts and matching
docs may be delegated back to it. No worker workflow transitions or remote/live calls.

## Objective and branch
Use workspace from `spec-kitty agent action implement WP02 --agent codex --profile implementer-ivan --mission queue-classification-consistency-01M8SF6N`.
Final local target codex/queue-classification-consistency; no manual branches/worktrees.
Integrate bounded manual batches and an optional effective-action guard, preserving
source/protected-state/receipt authority. No cross-run artifact fetch/new permissions.

## T004 — Red production controls
Tests first through real collector/CLI/writer with injected transport. Prove:
- max_targets3/max_calls4 selects catchup2/group3, rotation stride2 covers reports;
  invalid/duplicate/over-cap/conflicting/nonmanual explicit lists cause zero collection /
  inference requests; singular and disabled/empty paths remain valid.
- Actual preview exposes digest; matching apply uses same prepared plans. Captured
  Research-vs-Debt fresh decisions remain structurally valid but changed effective type
  refuses before ANY receipt, issue or parent write. No mocked semantic validator.
- Changes in type/managed label/effective protected priority/duplicate ID/group member /
  resolved parent/new-parent title/body refuse; later-target and mixed pending/new
  mismatches still have zero saves. Pending lineage metadata cannot save before guard.
- Sorting, usage/time/bookkeeping/explanatory wording preserve digest. Ignored requested
  human-priority changes hash protected outcome. Matching guard does not bypass stale
  policy/source/hold/permission/duplicate/parent protection or uncertain recovery.
- New group parent create, existing-parent reuse and unchanged replay use actual runtime
  paths. No reciprocal duplicate target mutation is promised; link is source receipt.
- Two selected targets cross-compare as duplicates and receive metadata updates: verified
  own updates must not stale the later row. External body/type/label/non-receipt-comment
  edits after first completion must still stop second. Conflicting original reservations
  or failed/uncertain first readback must fail closed; no arbitrary baseline adoption.
- CLI/workflow hash outputs are exact64 lowercase hex, mismatch flag exact bool; hostile
  error fields cannot leak into stdout/stderr/summary. Known/unknown paid usage retained.
Record red controls before edits; pair refusal tests with real matching positives.

## T005 — Manual targets and safe input plumbing
Use WP01 helper for default selection, issue_window stride, explicit bounds and
pre-inference snapshot checks. No budget increase. Manual `issues` input default empty
is comma-separated unique positive IDs, optional ASCII spaces, <=1024 chars, mutually
exclusive singular issue and bounded by mode effective cap. Preserve event single-issue
contract; list selection is manual catchup/group. Library collect optional list gets
equivalent pre-network validation. Read selected open reports and include out-of-window
targets in comparisons as existing singular code does. Keep completeness/input caps.

Workflow inputs are EXACT `issues` and `expected_actions_digest`, strings default empty.
Validate manual-only/formats before collection/inference. Forward via env/quoted argv,
never shell interpolation/code. CLI collect --issues; preview/apply
--expected-actions-digest. Expected value empty or64 lowercase hex. Automatic callers
omit both controls. Do not add permissions/endpoints/credentials or another concurrency
owner; existing shared queue:max remains. Parent owns external schema validation note.

## T006 — Read-only prepare, digest, then same-row execution
Read explorer findings in research/plan. Existing writer.apply interleaves pending
_save/recovery with fresh planning. Refactor one read-only whole-batch preparation
after existing policy/takeover guards. Pending rows use _receipts/_lineage/_pending_guard
without save; new rows use fresh source/hold, _plan_issue/_verify_duplicates; groups
use existing completed/pending-key logic, _plan_group/_new_group_review/member/parent
guards. NO receipt/comment/parent/issue mutation until batch digest check completes.

Digest canonical effective prepared intents, NOT raw bundle or guessed snapshot plan.
Include version/repository/policy hash, sorted targets/dispositions, effective native
type/managed labels/priority, operation kind/value/stage, duplicate IDs, group members /
resolved parent or actual _new_parent_data title/body/labels/type. Include pending
intents. Exclude usage/time/provenance/resumption/completion bookkeeping and non-operative
explanatory receipt rationale. New-parent content is actual mutation and MUST bind.

Apply compares optional expected digest BEFORE all _save/_execute calls. Refusal is
sanitized WriterError with bounded usage/current actions_digest and fixed
actions_digest_mismatch=true. No retry. Execute EXACT prepared rows after match/omission,
keeping independent fresh per-operation guards. Do not replan after hash acceptance.
Do not normalize ambiguous pending new-parent semantics: preserve existing creation
meaning where sound, otherwise fail closed and require a fresh recovery preview.

Cross-target own changes: after successful _execute_issue obtain its final issue view
already verified by _fresh_intent. For later prepared rows duplicating that selected
target, require reserved old _comparison_hash equals the exact prepared pre-write hash,
then advance ONLY that reservation to the verified post-write hash. No actions/fields /
digest changes. Never advance from arbitrary live read, failed or uncertain execution.
Later _verify_reserved_duplicates still re-reads and rejects external edits.

Expose validated actions_digest in preview/apply aggregate/summary/fixed GITHUB_OUTPUT;
copy mismatch flag only if exact bool. Existing unchanged collector skip remains a
successful zero-call/zero-write no-op; expected digest does not force unnecessary work.
Public explanatory comments remain covered by scoped agent autonomy and fixed structured
authority, not a false exact-copy human approval. Do not rewrite receipt history.

## T007 — Docs and full verification
Workflow handoff timing: the user explicitly approved the narrow exception recorded
in workflow-timing-exception.md after the concrete code/tests/advisory package existed.
Normal formal review may now proceed; root publishes with automation disabled and
runs actual canaries before enabling agent-bus only if they pass. Wider rollout stays
held. Strict guards remain unchanged; no skipped/failed-run success claim or fake
runner evidence. This overrides only the current skill's runner-before-review timing.

Update owned CLI/runbook/architecture narrative+JSON for type meanings/fallback,
evidence-based label retention, effective caps/stride, manual controls, digest-bound
effects versus explanatory wording, advisory fresh previews without guard, no-op skip,
source-only duplicate link, parent-content sensitivity and recovery boundaries.
Do not claim offline tests prove live semantic/duplicate/group success. Parent owns
canaries and agent-bus-only activation; wider rollout/private harness/office2 held.

Run full issue_queue tests (305 baseline plus WP01/WP02 controls), Ruff, strict mypy,
docs/strict architecture/generated checks and whitespace. No installation/remote/live
actions. Root validates actual shared/public workflow schema and narrow known actionlint
queue:max compatibility rule; do not broadly suppress lints. Return precise logs/counts.

## Definition of Done and review
All FR-003–007 integration behavior has non-vacuous production-path proof, every
mismatch/positive safeguard and cross-target case covered; existing auth/ownership /
recovery/source guards remain independent. New helpers have live callers. No broadening
authority, automatic activation, model repair/retry or cross-run retrieval. Matching
digest cannot silently authorize replanned effects; new-parent content is bound.
Independent native review then full mission acceptance/consolidation/whole-diff review.
