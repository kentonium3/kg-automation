---
work_package_id: WP01
title: Safe proposal diagnostics and evidence
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-003
- FR-004
- FR-005
- NFR-001
- NFR-002
- NFR-003
- C-001
- C-002
- C-003
- SC-001
- SC-002
- SC-003
planning_base_branch: codex/queue-proposal-diagnostics
merge_target_branch: codex/queue-proposal-diagnostics
branch_strategy: Planning artifacts for this mission were generated on codex/queue-proposal-diagnostics. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into codex/queue-proposal-diagnostics unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
history:
- at: '2026-12-01T12:43:00Z'
  actor: codex
  action: Prompt generated through tasks workflow
agent_profile: implementer-ivan
authoritative_surface: scripts/issue_queue/
create_intent: []
execution_mode: code_change
owned_files:
- scripts/issue_queue/proposals.py
- scripts/issue_queue/model.py
- scripts/issue_queue/__main__.py
- scripts/issue_queue/README.md
- tests/issue_queue/test_inference.py
- tests/issue_queue/test_cli_workflow.py
- .github/workflows/issue-queue-reusable.yml
- docs/runbooks/issue-queue-agents.md
- docs/design/architecture/issue-queue-agents.md
- docs/design/architecture/data/issue-queue-agents.json
role: implementer
tags: []
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile

Use /spk-charter-profile-load for implementer-ivan and load implement charter context.
Read this mission's spec.md, plan.md, research.md, data-model.md and contract.
The operator approved the full implementation/review arc; do not ask phase questions.
You are not alone; preserve all unrelated edits and stay within owned files.
Orchestrator owns lifecycle, commits and mission artifacts; no manual state edits.

## Objective

Make a rejected paid application proposal inspectable without raw public logging,
credential/provider-envelope retention, validator weakening, writer invocation or
extra model requests. Exact field causing the original pilot rejection is unknown.

## Branch Strategy

Use only the workspace issued by:
`spec-kitty agent action implement WP01 --agent codex --profile implementer-ivan --mission queue-proposal-diagnostics-01M8RSNA`.
Planning and final local merge target: `codex/queue-proposal-diagnostics`.
No manual worktrees, branches, pushes, PRs, remote merges or live workflows/model calls.

## T001 — Red-green controls

Use neutral synthetic fixtures and injected existing HTTP transport. Add meaningful
production CLI tests before implementation; save red evidence. Test malformed
rationale, evidence identity/scope, label and duplicate relationship, classify /
organize / group stages; known paid usage and unknown prior usage remain accurate.
Check stdout, stderr and step summary for absence of raw sentinel strings. Assert
nonzero exit, no validated output, no writer calls and no retry/model call growth.

Use same-fixture valid positive control for unchanged output/accounting. Test malformed
or mutated diagnostic attrs including unhashable/custom code and stage, never str(exc).
Test projection excludes arbitrary credential/provider-shaped unknown keys and
wrong-type nested objects under expected fields, while retaining diagnostic app text
only in artifact. Test failure-output aliasing snapshot/output/summary/GITHUB_OUTPUT /
GITHUB_ENV/GITHUB_PATH, descriptor devices, existing files, symlink file/ancestors.
These invalid destinations must fail before inference and must not overwrite data.

Test complete UTF-8 JSON byte bound with multibyte and escaped strings, per-scalar,
depth/node/width/cycle/custom-subclass/nonfinite inputs. Omission is fixed metadata,
does not erase primary failure or known usage, and never produces partial evidence.
Test failure evidence write error and workflow failure/upload isolation condition.

## T002 — Finite diagnostics and bounded projection

Keep ProposalError(message) compatible. Add finite validation code choices to existing
raises, keeping every validation predicate equivalent. Defensive emission normalization
must accept exact plain allowlisted strings only and derive no free-form content.
Unknown code/stage -> fixed fallback. No model/exception/provider text in public fields.

At classify/organize/group application validation only, attach minimal trusted target /
evidence IDs and rejected application candidate to ProposalError. Never attach whole
HTTP response, headers, thinking, OAuth metadata or exception args. Final bundle or
snapshot failure can use fixed validation stage and omit application candidate.

Implement mandatory stage-specific recursive projection to expected fields/types.
Unknown keys and wrong-type subtrees are NEVER copied; record fixed omissions rather
than arbitrary field names/values. Do not serialize custom objects or call custom
str/repr/iter methods. Accept exact built-in dict/list/scalars only. Limit depth8,
nodes2048, arrays100, strings4096 characters; detect cycles/nonfinite numbers. Check
budgets before copy/traversal/escaping, and cap COMPLETE encoded envelope at65536 bytes.
Excessive candidate -> fixed omission envelope. Keep bounded work even on one huge
scalar or wide structure. Artifact strings are untrusted issue/model application
text with existing snapshot readership, not authority or executable instructions.

## T003 — CLI path safety and hosted lifecycle

Add optional infer --failure-output. Validate path before handoff/inference. It must
be distinct from snapshot/validated output and Actions public command files, cannot
be an existing file/hardlink/symlink or have symlink ancestors, cannot target special
devices or stdout/stderr fd paths. Canonicalize before mutation. Create exclusively
mode0600, signal fresh evidence only after complete success; no stale reuse/deletion.
Optional capture failures preserve primary validation metadata, exit1 and paid usage.
Avoid raising an error while handling another error; no tracebacks/data leaks.

Add fixed sanitized ProposalError diagnostics to CLI/step summary. Success format stays
compatible. Writer never receives rejected artifact and is never called after failure.
Inference artifact output is separate from validated --output; no retry/repair.

Mark workflow infer step and pass separate fixed path. Upload distinct diagnostic
artifact only when that step failed and its fresh evidence output flag is true,
retention-days1. Validated proposal upload/apply remain success-gated. No diagnostic
artifact ID is assigned to proposal_artifact; no new permissions or dependencies.

## T004 — Docs and quality gates

Update owned CLI/runbook/architecture narrative+JSON together. State public repository
artifact readership accurately; logs/summary remain metadata only. Explain fixed codes,
artifact projection/omissions/bounds and local opt-in behavior; no current full pilot
success claim. WIF instructions: inspect actual OIDC sub/provider history rather than
assuming legacy name-only format; rule workspace authorization does not add service
account membership. Console Add to workspace -> Workspace Developer for dedicated
workspace, prefer verified explicit workspace ID; do not claim server bug or add scope.

Run `/tmp/queue-agents-test-venv/bin/python -m pytest tests/issue_queue`, Ruff and
strict mypy on issue_queue/test modules as existing repository checks prescribe.
Validate architecture JSON and documentation. No environment installation or host work.
Return exact red/green results, changed files, limitations and significant decisions.

## Definition of Done

All five FRs visibly verified; old full queue suite plus controls pass. No acceptance
predicate relaxed. Safe code/stage whitelist, projected bounded evidence, path isolation,
fresh-only upload, unchanged usage and writer isolation are independently reviewable.
No real provider requests/issue mutations/publication by implementer.

## Reviewer Guidance

Inspect original/new accepted validator values, complete error propagation, all optional
capture errors, byte/work limits before allocations, path check before model calls,
projection under expected wrong types, arbitrary metadata leaks, workflow step outcomes
and separate artifact trust. Confirm tests exercise production main, positive control,
known/unknown usage and no writer invocation. Report severity with concrete repro.
