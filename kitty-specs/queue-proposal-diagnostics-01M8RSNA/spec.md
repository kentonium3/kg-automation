# Safe rejected-proposal evidence

**Created**: 2026-12-01  
**Status**: Approved scope  
**Tracking**: Follow-up to kg-automation issue 1158.  
**Landing branch**: `codex/queue-proposal-diagnostics` (local preparation; parent publishes).

## User Scenarios & Testing

### User Story 1 — Explain a rejected inference (Priority: P1)

An operator inspecting a failed queue preview can distinguish a rejected rationale,
evidence reference, label, or relationship using fixed public diagnostic metadata.
The unsuccessful run remains unsuccessful and cannot invoke the writer.

Acceptance scenarios:
1. Given a paid classifier response with an invalid rationale, when production
   inference runs, then it returns failure, a fixed rationale-validation code and
   classifier stage, retains numeric usage, and produces no validated bundle.
2. Given malicious exception metadata or model strings, when failure is reported,
   then stdout, stderr and the step summary contain no such strings and use a
   fixed fallback where metadata is not explicitly allowlisted.

### User Story 2 — Review bounded application evidence (Priority: P1)

An operator can inspect the rejected application proposal and minimal validation
context in a distinct one-day artifact, within the existing snapshot readership
boundary. This artifact cannot grant write authority.

Acceptance scenarios:
1. Given an invalid parsed classifier, organizer or grouping proposal, when the
   operator opts into failure evidence, then a bounded, explicitly untrusted JSON
   envelope identifies the stage and target(s) and retains application evidence.
2. Given excessive or unserializable evidence, when capturing diagnostics, then
   failure still reports known usage and a fixed omission reason without leaking
   content or creating a partial/validated proposal.
3. Given valid proposals on the same fixture, when inference runs, then the normal
   validated output remains compatible and failure evidence is not published.

## Requirements

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Fixed proposal diagnostics | Emit finite allowlisted validation codes and stages for ProposalError, defensively normalized at emission without printing raw exception text. | High | Open | [build] | no |
| FR-002 | Separate bounded evidence | Persist an explicitly untrusted failed application proposal plus only minimal identifiers and validation context in an optional distinct JSON diagnostic artifact, bounded to 65536 bytes and bounded nesting/work. Omit oversized/unsupported evidence safely. Never retain provider bodies, thinking, headers, credentials or token metadata. | High | Open | [build] | no |
| FR-003 | Failure and usage preservation | A rejected proposal remains exit failure, emits accurate known/unknown bounded usage, produces no validated output and never invokes the writer or retries inference. | High | Open | [ratchet] | yes — paired with FR-001/002/004 observable additions |
| FR-004 | Hosted artifact lifecycle | Upload failure evidence only when this inference step failed and this invocation created evidence; use a distinct artifact name/path not consumed by apply and one-day retention. | High | Open | [build] | no |
| FR-005 | Positive control and operator contract | Valid inference retains successful output and accounting; document public artifact readership, opt-in local capture, fixed public metadata, no repair/authority changes, and the separate WIF workspace-membership requirement with actual-sub verification. | High | Open | [build] | no |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Bounded diagnostics | Diagnostic envelopes are at most 65536 UTF-8 bytes; invalid/hostile metadata cannot cause unbounded traversal, execution or logging. | Security | High | Open |
| NFR-002 | No additional cost | Evidence capture makes zero network/model calls and does not retry failed validation. | Reliability | High | Open |
| NFR-003 | Verification | Offline issue-queue suite, Ruff and strict mypy pass, with non-vacuous production CLI tests for both rejected and valid proposals. | Quality | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Authority | No validator weakening, proposal repair, changed taxonomy/priority policy, permissions, credentials, deployment, real model calls or issue mutations. | Security | High | Open |
| C-002 | Privacy | Untrusted proposal content is artifact-only; snapshots and diagnostic artifacts have the same repository-reader visibility. Public repository artifacts are accessible to repository readers. | Security | High | Open |
| C-003 | Scope | Reuse Python standard library and existing workflow upload action; preserve unrelated clone changes; parent owns remote publication and pilot. | Technical | High | Open |

### Key Entities

- Public diagnostic: finite validation code and inference stage, numeric usage/cost.
- Failed application proposal: parsed untrusted proposal, distinct from any validated bundle.
- Failure evidence envelope: bounded versioned artifact with minimal target/scope identifiers,
  validation code/stage, candidate evidence or a fixed omission reason.

## Success Criteria

- **SC-001**: Every representative rationale/evidence/label/duplicate rejection is distinguishable using only fixed diagnostic metadata, while hostile strings never enter public outputs. — [build] · no-op passable: no
- **SC-002**: Failure evidence is bounded and readable, writer-ineligible, one-day retained, and absent from success publication; known paid usage survives capture failures. — [build] · no-op passable: no
- **SC-003**: A valid same-fixture inference still succeeds without extra calls, and all offline quality gates pass. — [ratchet] · no-op passable: yes — paired with SC-001/002

## Engineering alignment and existing consent

The operator already approved safe diagnostic capture and the complete workflow
without further phase confirmations. The parent assigned a full security-sensitive
mission, local-only until its hosted integration gate. Minimal bounded capture is
the chosen scope; exact cause of the paid pilot rejection remains unknown.
