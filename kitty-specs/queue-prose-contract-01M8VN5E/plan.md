# Implementation Plan: Queue administrative prose parity

## Branch Contract
Start/main baseline91a14723; current kitty/mission-queue-prose-contract-01M8VN5E;
planning/base and final local merge target codex/queue-prose-contract, helper
branch_matches_target=true. Parent owns later main publication/CI/new pin.

## Technical Context
**Language/Version**: Python3.12+ (CI existing supported versions).
**Primary Dependencies**: standard library only; existing pytest/Ruff/mypy tools.
**Storage**: existing proposal/rejected-proposal files and authenticated receipts.
**Testing**:394baseline queue cases, meaningful red-green field/inference/CLI/writer controls.
**Target Platform**: existing hosted GitHub queue runtime; no workflow file edits.
**Project Type**: bounded CLI/reusable runtime.
**Performance Goals**: no additional inference calls; bounded existing text limits.
**Constraints**: preserve writer/receipt behavior, hard500/120, privacy/authority.

## Charter Check
Tier3 runtime maintenance; standard local tests/reviews and existing hosted traceability.
No Tier0 host/install, credential, dependency, network or scope changes. Existing
explicit skip-discovery authority recorded; no unanswered engineering decisions.
No new package/supply-chain decision: standard library helper only, no install or
dependency change; security-impacting dependency challenge not applicable.
Signal-to-doc-map reviewed for runtime/data-flow/runbook maintenance: update queue
README/runbook plus architecture narrative/data; no new docs/navigation surface.

## Confirmed Engineering Alignment
Root explicitly endorsed preserving actual writer acceptance/rendering and old
receipts, tightening model-proposal acceptance to the union of existing guards
plus unchanged rendering. Reject incompatible prose; do not normalize model output.
Literal diagnostic phrases remain banned even in negated disclaimers. Desired
shorter prose targets supplement, not replace, existing hard maxima.

## Design

```mermaid
flowchart LR
  P[Three explicit producer prompts] --> V[Proposal safety and unchanged-render check]
  V -->|invalid| D[Existing finite diagnostic and bounded rejection evidence]
  V -->|valid| W[Existing independent writer guards and rendering]
```

Extract a small pure administrative prose guard/renderer from existing writer
logic into a dependency-free helper if that reduces drift. Preserve its exact
existing acceptance, case/separator matching, length/control checks and rendering.
Writer `_plain` remains an exception adapter with unchanged WriterError semantics;
historic receipt checks continue to use existing writer-compatible acceptance,
not stricter model-proposal restrictions. No receipt version or schema migration.

Proposal `_text` retains existing stricter URL/reference checks, requires shared
writer guard success and rendered result exactly equal to original input, then
returns ORIGINAL input. This is rejection, not repair; no text cleanup or re-inference.
All five prose field paths must reach it: classifier rationale, organizer rationale,
duplicate rationale, group rationale and group summary(limit120).

Prompts explicitly prohibit root-cause/caused-by/structural-fix literals even as
disclaimers; describe reported symptoms directly. Ban formatting rewritten by
writer, standalone bracket/backslash and scheme-shaped prose; evidence arrays
still use native issue/comment/event IDs. Desired rationale<=300 and summary<=80
characters (or equally conservative documented targets), hard500/120 unchanged.
No JSON schema changes: provider support is not being experimented with here.

## Validation Design
First prove original/neutral same-shape contrast: observed forbidden literal in
neutral sanitized fixture passes proposal pre-fix then fails `_plain`; post-fix
rejects at proposal validation and neutral counterpart passes writer unchanged.
Matrix actual field paths across lexical variants/syntax/formatting, plus edge
length/control/stricter-proposal cases; compare shared renderer to original behavior
for historical receipts. Use actual inference callback and production CLI diagnostics
to prove existing allowlisted stage/code, exact known usage, bounded separate evidence,
no raw public-log leak/no writer call. Same-fixture neutral success must reach actual
writer preview/execution using injected recording transport, not just helper checks.
Actual `prepare` payload tests for all three prompt stages prove delivered rules.
No live/private model output committed, network/provider calls or retries.

## Risks and Boundaries
- Tightened proposal acceptance may reject previously accepted formatting; expected,
  documented and finite diagnostic path tested. No old receipt invalidation.
- Shared helper must preserve exact regex behavior, not silently make writer more
  permissive/strict or change existing normalization. Characterization controls.
- Safer prompts do not guarantee future valid generation; invalid text still fails.
- Parent performs actual hosted grouping preview+apply, replay, writer guards and
  conditional agent-bus-only activation after new exact pin; wider rollout held.

## Implementation Concern Map

### IC-01 — One protected text contract (WP01)
FR-001–004, NFR-001/002, C-001–003, SC-001–003. One bounded WP owns pure helper
if needed, proposals/writer adapter, three prompts, queue tests and matching docs.
Independent implementer then profile-loaded reviewer; orchestrator owns mission
artifacts/state/commits. Full tests normal+ambient hostedPR, Ruff/strict types,
docs/architecture/generated/whitespace; all mandatory checkpoints.

## Operations and Handoff
Post-plan plain Codex readonly review before tasks. Red-green implementation,
independent WP review with deterministic CLI verdict, acceptance/consolidation,
mandatory complete consolidated-diff Codex review-and-fix, canonical mission review
and retrospective. Clean local SHA to root; child never publishes/pays/calls live.
No workflow changes means no real-runner-before-review timing exception required.

## Post-plan Independent Review
Plain readonly Codex PASS for task decomposition, no material findings. Log
/tmp/queue-prose-post-plan-review.log. Its in-memory source probes confirmed all
listed mismatches and the reverse www.example.test receipt-compatibility case.
Explicit implementation controls: exact #digits/backticks/asterisks/underscores
rendering and spaces, hard500/120, historic receipt acceptance, finite
proposal_text_invalid with classify/organize/group stage and exact known usage,
bounded separate rejection evidence/no prose leaks/no writer calls, neutral
counterpart through actual writer preview/execution. No live/model requests.
