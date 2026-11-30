---
title: Queue diagnostics implementation plan
doc_type: plan
status: approved
---
# Implementation Plan

Branch contract: current `kitty/mission-queue-auth-diagnostics-01M8QCT3`; planning and mission merge target `codex/queue-auth-diagnostics` (CLI match true). Publish by reviewed PR to main after consolidation.

## Summary
Expose a small fixed diagnostic contract at the existing inference boundary. Keep existing authentication, refusal, usage and write behavior. No new retry, logging mode or external dependency.

## Technical Context
**Language/Version**: Python 3.12, standard library only.
**Primary Dependencies**: existing issue_queue modules; no new packages.
**Testing**: pytest same-fixture CLI integration and transport injection; Ruff, strict mypy, existing queue regression suite, doc validation.
**Target Platform**: GitHub-hosted Actions and local mocked CLI tests.
**Storage**: existing numeric aggregate stdout and GitHub step summaries only; no diagnostic artifact containing provider data.
**Scale/Scope**: one error classification and emission seam, existing commands only.
**Constraints**: no raw exception or provider content, no permission/identity validation changes; default any unknown code to generic. Preserve constructor compatibility.

## Charter Check
Separation of concerns: deterministic diagnostic classification belongs in the existing library. Idempotency and graceful failure: preserve failure exits, no additional calls or writes. Observability: fixed categories make the existing failure actionable. Decoupling and recovery unchanged. No new single point of failure or state. Privacy, credentials and traceability preserved. Tier 3 library/Tier 4 docs, no host deployment or rebaseline surface.

## Design
`InferenceError` retains its message constructor but gains optional diagnostic data. Maintain a fixed allowlist in model.py mapping code to stage. At emission, validate code is a plain accepted string and HTTP status is an exact integer in 100..599; reject bool/unhashable/unknown/oversized values. Stage derives exclusively from this map. Unknown codes become inference_failed and omit status. HTTP status appears only for known HTTP failure codes. Never print str(exc), repr, traceback, headers, URLs or response bodies.

Known categories cover OIDC request endpoint and credential validation, provider config validation, OIDC/federation/Messages transport, HTTP, malformed/duplicate-key JSON, invalid object and oversized responses; and individual token type, scope, lifetime, access credential and prefix checks. The existing combined token validation predicate may be separated only into equivalent checks, retaining exact accepted values.

`_http` has only three production stage names; map them to fixed diagnostic prefixes without accepting arbitrary strings as output. Preserve no-redirect behavior, response caps and timeouts. Configuration/credential helper failures at the authentication boundary receive fixed categories without emitting field values. At CLI catch, include only normalized diagnostics for InferenceError. All other exception handling remains as before. Summary rendering includes only these normalized fields. Existing usage is copied and estimated exactly as before, including unknown paid requests.

Parsing boundary requirement from post-plan review: `_json` must convert `RecursionError` (deeply nested responses within the byte cap) to a fixed invalid-JSON diagnostic. This is an error-reporting correction, not an authentication relaxation. The exception must traverse the existing usage-preserving InferenceError path. CLI fixtures must exercise nesting exhaustion both during authentication (zero model calls) and after a Messages attempt (one unknown paid call), with sanitized stdout/stderr/summary and nonzero exit. Do not rely on only ordinary JSON syntax errors.

## Project Structure
- `scripts/issue_queue/model.py`: fixed contract and categories at existing raises.
- `scripts/issue_queue/__main__.py`: normalized aggregate emission and summary.
- `tests/issue_queue/test_inference.py`, `test_cli_workflow.py`: positive and adversarial controls.
- `scripts/issue_queue/README.md`, `docs/runbooks/issue-queue-agents.md`, `docs/design/architecture/issue-queue-agents.md`, JSON counterpart: output contract and recovery instructions.

## Implementation Concern Map
### IC-01 — Safe diagnostic boundary
Relevant: FR-001, FR-002, FR-003, NFR-001, NFR-002, C-001. Deterministic tests before code; inspect stdout, stderr and summary. Include malformed response, JSON nesting exhaustion and hostile transport exceptions, unknown or mutated diagnostic fields, HTTP401 body/header sentinels, token validation cases and paired valid inference. Regression proves usage and refusal behavior unchanged.

### IC-02 — Publication and operator contract
Relevant: FR-004, C-002, SC-003. Update docs/architecture in the same change; verify no new INDEX/roadmap entry needed. Whole-diff independent review before shared PR merge. Resolve immutable published SHA, update agent-bus caller by reviewed PR, then ask the operator to replace only the exact job_workflow_ref SHA in Anthropic. The old pinned rule cannot authenticate a different workflow SHA; never loosen it. Actual hosted retry remains pending until that external step is saved. The first retry is apply_changes=false; inspect safe error/usage and decide subsequent action from evidence.

## Validation and Deployment
Red-then-green CLI contract test first, then full existing queue tests, Ruff, strict mypy, compile and docs checks. No paid requests in tests. Mocked HTTP failure after a paid attempt retains unknown usage. Valid fixture still succeeds. Keep all automated pilot triggers off. Read-only hosted retry is evidence collection, not a successful full pilot; write/replay gates remain on parent tracker.

## Reviews
Independent design review approved with safeguards incorporated: emission-time validation; token type/scope/lifetime distinction; malformed/oversized JSON and hostile transport coverage; constructor and usage compatibility. Plain Codex read-only post-plan review found one blocker: parser-depth exhaustion bypassed sanitized output/accounting. Disposition: explicitly require conversion at `_json` and CLI tests before and after a paid request, incorporated above. Planning command's explicit stop gate applies before task generation.
