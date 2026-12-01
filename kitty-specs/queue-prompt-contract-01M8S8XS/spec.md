# Unambiguous issue evidence fields

Created: 2026-12-01. Status: Approved scope. Follow-up to tracking issue 1158.
Local landing branch: `codex/queue-prompt-contract`; parent owns publication/pilot.

## User Scenarios & Testing

### Story 1 — Valid administrative text (P1)
An operator expects every administrative agent to receive instructions compatible
with the existing text-safety contract. Collected evidence IDs belong only in the
appropriate evidence arrays; rationale/summary use plain prose references.

Acceptance scenarios:
1. Given classifier/organizer/group inference, when production request payloads are
   prepared, then the system prompt assigns evidence identifiers to evidence arrays
   exclusively and forbids scheme-shaped identifiers in rationale/summary.
2. Given the captured rejected rationale beginning issue:59, when unchanged validation
   runs, then it remains rejected; a same-fixture normal-prose reference passes.
3. Given duplicate and group proposals, when validated, then rationale/summary reject
   identifiers outside evidence arrays while correctly cited prose counterparts pass.

### Edge cases
Nested duplicate rationales and group summaries need the same field rule as top-level
rationale. Colons with no following space, mentions, HTML and URLs stay prohibited.
Evidence arrays retain required collected IDs. No model-output repair or live retry.

## Requirements

### Functional Requirements
| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Explicit producer contract | All three production system prompts instruct that collected issue/comment/event identifiers appear only in evidence arrays, including nested duplicate evidence; rationale and summary use normal prose without scheme-shaped strings or colons without a following space. | High | Open | [build] | no |
| FR-002 | Non-vacuous regression | Reproduce the captured public-pilot rationale rejection under unchanged production validation, pair it with a valid same-fixture prose counterpart, and exercise production prepared payloads and classifier/organizer/group text fields with required evidence preserved. | High | Open | [build] | no |
| FR-003 | Matching operator contract | Document the field distinction and proven failure cause for the captured response, while preserving uncertainty about the earlier discarded response and all deployment gates. | Medium | Open | [build] | no |

### Non-Functional Requirements
| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Zero extra inference | Offline regressions make zero real network/model calls; production changes add zero calls, retries or dependencies. | Reliability | High | Open |
| NFR-002 | Quality | Existing 296 queue tests plus meaningful regressions, Ruff, strict mypy and relevant docs/architecture checks pass. | Quality | High | Open |

### Constraints
| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Frozen safety boundary | Do not change validator predicates, production model/CLI code, output schemas, policy, permissions, credentials, writer authority or automatic repair/normalization/retry behavior. | Security | High | Open |
| C-002 | Scope | Three prompt files, existing inference tests and matching docs only; parent owns remote/live actions. Preserve exact local failure evidence without credentials/provider envelopes in fixtures. | Technical | High | Open |

### Key entities
Evidence ID: collected issue:N, comment:ID or event:ID, retained in evidence arrays.
Prose reference: ordinary wording such as Issue 59, permitted in rationale/summary.

## Success Criteria
- **SC-001**: Every stage receives an unambiguous field contract through the production preparation path. — [build] · no-op passable: no
- **SC-002**: The observed rejection remains rejected and its prose counterpart passes across affected text fields without safety changes. — [ratchet] · no-op passable: yes — paired with new FR-001 producer-contract assertions
- **SC-003**: All local checks and independent reviews pass, with real preview/write gates still parent-owned. — [build] · no-op passable: no

## Existing consent and evidence
The operator already approved the full build/review/merge/pilot arc without phase
confirmations. Parent authorized this scoped follow-up and retained remote actions.
Captured public run 46697865427 preserved a 416-character classifier rationale that
starts issue:59; evidence already cited issue:59 separately. Its scheme-shaped text
matches the unchanged URI safety guard. This proves this captured response's cause,
not the cause of the earlier discarded response. No live inference in this mission.
