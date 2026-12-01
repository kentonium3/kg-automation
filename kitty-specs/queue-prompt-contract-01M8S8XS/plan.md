# Implementation Plan: Unambiguous issue evidence fields

Branch contract: current `kitty/mission-queue-prompt-contract-01M8S8XS`; planning
and final local merge target `codex/queue-prompt-contract`; CLI match true.
Parent owns remote publication and pilot. Full local arc already authorized.

## Summary
Clarify producer instructions in the existing three prompts. Evidence identifiers
belong only in evidence arrays; all rationales and grouping summary are normal
single-line prose. The observed issue:59 rationale failed the existing scheme
guard; fix instructions, not acceptance or returned model output.

## Technical Context
**Language/Version**: Existing Python 3.12 runtime and Markdown system prompts.
**Primary Dependencies**: Standard library/current tests; no dependency changes.
**Testing**: Production `_Client.prepare`/Messages payload plus infer/validator
negative and positive controls; full 296 baseline tests, Ruff, strict mypy.
**Storage**: Existing application evidence; no new files/artifacts or runtime state.
**Target Platform**: Existing local CLI and GitHub reusable runtime.
**Project Type**: Prompt-only production behavior change with regression tests/docs.
**Scale/Scope**: Three prompts, existing inference tests, matching four docs surfaces.
**Constraints**: Freeze model.py/proposals.py/__main__.py/writer.py/policy.py/schema /
workflow. No repair, output normalization, retry, API call or permission change.

## Charter Check
Keep deterministic validation authoritative; improve producer/consumer contract
without weakening safety. No credential handling or host/service changes. Tier 3
runtime prompts and Tier 4 docs only. Self-discoverable guidance and production-path
tests make the failure explainable. Parent retains all live rollout gates.

## Design
Each prompt explicitly separates evidence-array identifiers from normal prose:
- Classifier: evidence includes issue:N and relevant collected comment/event IDs;
  those strings must never appear in rationale. Use prose such as Issue 59.
- Organizer: its evidence array and EACH duplicate's evidence array contain the
  required collected identifiers; top-level and duplicate rationale use prose.
- Grouping: each group's evidence array cites every member and relevant evidence;
  summary/rationale use prose. Retain 120/500 character limits.
For every free-text field, retain no mentions, HTML, URLs or links and explicitly
avoid URI/scheme-shaped strings, including any colon immediately followed by a
non-space. No production string replacement or model-response normalization.
Include compact valid field examples to remove ambiguity, without new schemas.

## Test strategy
Before prompt edits, add production preparation/payload assertions that fail
because stage instructions do not assign evidence identifiers exclusively to
arrays. Assert semantic field rules and examples rather than whole prompt snapshots.
Use the actual captured 416-character public-pilot rationale in a neutral test
context (no provider/identity/credential envelope). It must still fail unchanged
production validation; a test-only same-fixture prose counterpart passes. Exercise
classifier, organizer main/duplicate rationale, group rationale/summary and required
evidence arrays. Production prepare must load each updated Markdown prompt; no
test-created substitute prompt or live/model request. Positive examples themselves
must pass existing validators, including colon-space prose where appropriate.
Keep the exact 416-character captured pair only for rationale coverage. For group
summary use a separate pair shorter than 120 characters, changing only issue:59
to Issue 59; membership, evidence and every other field remain identical. This
isolates scheme rejection from the independent summary-length limit.

## Implementation Concern Map
### IC-01 — Prompt field contract
FR-001, FR-002, NFR-001, C-001. One WP owns three prompt files and test_inference.py.
Red-green prompt payload tests, captured rejected text plus positive prose, all
affected stages/nested text fields. Existing blocked syntax remains blocked.

### IC-02 — Operator context and verification
FR-003, NFR-002, C-002. Same WP updates CLI README/runbook/architecture narrative/JSON
only as needed for producer contract. Proven cause is limited to captured run;
earlier discarded response still unknown. Full suite/lint/type/docs checks, native
WP review, acceptance/consolidation and complete-diff readonly Codex review.

## Reviews and rollout
Plain Codex readonly post-plan review before decomposition; native independent WP
review; full acceptance/consolidation then plain Codex readonly whole-diff review.
Fix material findings within scope. Parent publishes/pins and runs the next preview;
this mission does not dispatch workflows, call APIs or change issues.

Post-plan readonly Codex review found one P2 test-design ambiguity: the captured
416-character pair cannot isolate scheme validation in a 120-character summary.
Accepted and clarified above with an independent short summary pair. No other
material findings; no safety or scope change.

## Complexity Tracking
No schema descriptions or production code needed: plain prompt instructions can
express the existing validator contract. Rejected alternatives: accepting issue:N
in rationale would widen URI acceptance; replacing text after inference hides a
producer failure; retries incur cost without resolving the contradictory contract.
