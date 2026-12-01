---
work_package_id: WP01
title: Safe inference diagnostics
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-003
- FR-004
- NFR-001
- NFR-002
- C-001
- C-002
- SC-001
- SC-002
- SC-003
planning_base_branch: codex/queue-auth-diagnostics
merge_target_branch: codex/queue-auth-diagnostics
branch_strategy: Planning artifacts for this mission were generated on codex/queue-auth-diagnostics. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into codex/queue-auth-diagnostics unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
- T005
history:
- at: '2026-11-30T23:42:51Z'
  actor: codex
  action: Prompt generated through tasks workflow
agent_profile: implementer-ivan
authoritative_surface: scripts/issue_queue/
create_intent: []
execution_mode: code_change
owned_files:
- scripts/issue_queue/model.py
- scripts/issue_queue/__main__.py
- tests/issue_queue/test_inference.py
- tests/issue_queue/test_cli_workflow.py
- scripts/issue_queue/README.md
- docs/runbooks/issue-queue-agents.md
- docs/design/architecture/issue-queue-agents.md
- docs/design/architecture/data/issue-queue-agents.json
role: implementer
tags: []
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile
Use /spk-charter-profile-load to load implementer-ivan; load implement charter context. Read spec.md, plan.md, research.md and contracts/diagnostics.md under this mission. The user approved full implementation/review/merge/retry without phase confirmations. Do not change workflow state yourself; the orchestrator records state and commits.

## Objective
Make failed inference acquisition actionable without exposing credentials or provider/issue text. Preserve every authentication gate, output proposal, numeric accounting invariant and write boundary.

## Branch Strategy
Use only the workspace returned by `spec-kitty agent action implement WP01 --agent codex --profile implementer-ivan --mission queue-auth-diagnostics-01M8QCT3`. Single-branch topology is expected for one WP, but the CLI is authoritative. No manual worktrees, branches or state edits. Merge target is codex/queue-auth-diagnostics, then PR to main. You are not alone: preserve other edits and own only the files listed above.

## T001 — Failing controls
Add production-path CLI tests first and record a failure against current code. Use existing fixture transports; never real network or credentials. Exercise HTTP401 with body/header sentinels, hostile exception text, invalid/unknown/mutated diagnostic fields including unhashable code and bool status. Check stdout, stderr and GitHub summary. Include same-fixture valid inference positive control. Test malformed JSON, duplicate keys, response size and parser nesting exhaustion during authentication and after a paid Messages attempt.

## T002 — Fixed diagnostic contract
Keep InferenceError(message) compatible. Optional diagnostic code and HTTP status must be normalized at emission against finite trusted choices; derive stage from code. Unknown values -> inference_failed/inference, no status. Exact integer100..599 status only for HTTP failure categories. No serialization of arbitrary exception fields or str(exc).

Add fixed categories at OIDC endpoint/credential/config validation, fixed-stage transport/HTTP/malformed/oversized response boundaries, token type/scope/lifetime/access credential/prefix validation. Separate existing combined token check into equivalent conditions only. No network, retries, scopes, identity claims, API endpoint or acceptance-predicate relaxation. Keep no redirects, caps and timeouts.

Convert RecursionError from JSON parsing to the fixed invalid-JSON error inside the parser boundary. Preserve numeric accounting path both before and after a paid call. Never expose input in the exception or output. Avoid broad catches that turn unrelated programming bugs into authentication claims.

## T003 — CLI and summary
Only InferenceError receives diagnostic output. Keep existing failure fields/exit1/usage/cost. Add error_code/error_stage and optional http_status normalized afresh at emission. Summary uses only normalized values, never free-form exception text. Success output unchanged. Account for unknown paid requests on post-Messages transport/parsing failure.

## T004 — Documentation
Update CLI reference/runbook and architecture JSON/narrative together to state actual codes and confidentiality boundary. Explain exact new immutable SHA caller/provider claim update before retry. No false hosted-success claim; no provider root cause inferred from the original class-only log. INDEX and roadmap already discover this capability; no new capability added. Do not edit unrelated docs or credentials.

## T005 — Verification and handoff
Use /tmp/queue-agents-test-venv/bin/python -m pytest tests/issue_queue, Ruff and strict mypy as appropriate. Run doc validation and JSON parsing; report existing environmental blockers without bypassing. Preserve red/green evidence and exact test counts. No live provider calls, issue mutations, push, merge or workflow dispatch by implementer. Orchestrator independently reviews diff, commits scoped paths and records lifecycle.

## Definition of Done
Every requirement has test or documented operational gate evidence; fixed-code whitelist and stage cannot emit hostile data; token checks are equivalent; JSON recursion failures are sanitized with accurate accounting; old 218 tests plus added meaningful controls pass; docs match behavior. Read-only hosted retry is still gated by exact published pin authorization. Report any deviation before widening ownership.

## Reviewer Guidance
Inspect accepted authentication conditions before/after, exception propagation, parser failures and mutable metadata. Verify tests traverse CLI and step-summary outputs, not just a helper. Confirm zero provider payloads/credential snippets in all outputs. Check numeric unknown usage, no added paid calls/retries and no unrelated edits. SC-003 live retry must remain honestly pending until exact rule pin is saved.
