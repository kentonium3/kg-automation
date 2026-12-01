# Consistent queue classification and reviewed actions

Created: 2026-12-01. Status: approved scope. Follow-up to tracking issue 1158.
Local landing: `codex/queue-classification-consistency`; parent owns publication,
public adapter, real duplicate/group canaries and automatic-enable decision.

## User Scenarios & Testing

### Story 1 — Classify requested work from defined meanings (P1)
An operator expects Research, Debt and Bug to reflect requested work and known
contracts, not subsystem names or the presence of investigation words.

1. Given a request to measure Windows write costs before choosing a remedy, when
   the classifier receives production context, then it receives all configured
   trusted type definitions and evidence-first Research/Debt/Bug distinctions.
2. Given a known violated contract requiring diagnosis, then Bug remains the
   applicable meaning; a concrete behavior-preserving structural cleanup means
   Debt; uncertain competing interpretations require abstention.
3. Given a separate fresh inference, output may vary. Offline tests prove delivered
   semantics and safety, not deterministic or objectively correct model judgment.

### Story 2 — Review administrative actions without silent substitution (P1)
An operator can optionally bind a manual apply to the effective actions from a
preview, even when fresh inference produces a different proposal.

1. Given matching expected action digest and unchanged guards, apply executes the
   same prepared actions and existing freshness checks remain authoritative.
2. Given a changed later target, duplicate, group parent/content or pending recovery,
   mismatch refuses before every issue mutation, parent creation and receipt save.
3. Usage/timestamps/explanatory wording may differ without changing administrative
   effects. New-parent title/body are mutations and must be bound. The guard does
   not claim exact-copy approval of routine explanatory comments.

### Story 3 — Run bounded natural canaries and safe automatic batches (P1)
An operator can select a bounded manual issue list while scheduled work respects
per-mode model-call limits and daily rotation does not skip reports.

1. With max_targets3/max_calls4, catchup/event select at most two targets and group
   can select three for its one call. Rotation stride uses that effective cap.
2. Invalid, duplicate, mutually conflicting or over-cap explicit targets fail before
   collection/inference. Automatic runs cannot use manual explicit target lists.

## Requirements

### Functional Requirements
| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Delivered type definitions | Optional trusted type_definitions is bounded and, when supplied, covers exactly configured types. Classifier context receives those meanings; absent maps use established six-type meanings filtered to configured names without modifying policy hashes. Undefined custom types must not be guessed. | High | Open | [build] | no |
| FR-002 | Evidence-first work intent | Producer instructions distinguish Research measurement before remedy, Debt concrete behavior-preserving maintenance, Bug known violated contract even when diagnosis is needed, plus Feature/Documentation/RFC. Retain managed labels whose catalog meaning clearly fits; change/remove only for concrete scope evidence and add secondary/platform labels only with specific support. Existing metadata is evidence, not a freeze; ambiguity abstains. No keyword/issue-ID rule or output repair. | High | Open | [build] | no |
| FR-003 | Mode-aware bounded selection | Effective catchup/event target cap is min(max_targets,max_calls//2), grouping retains max_targets and existing one-call path; collection rotation and pre-inference validation use effective bounds. Insufficient classification call budget fails before paid work. | High | Open | [build] | no |
| FR-004 | Explicit manual targets | Optional issues comma-separated positive IDs permits bounded manual selection, mutually exclusive with singular issue. Invalid/duplicate/over-cap/nonmanual hosted requests fail before collection. Existing singular/rotating behavior remains supported. | High | Open | [build] | no |
| FR-005 | Effective action digest | Preview/apply expose a canonical actions_digest of effective administrative effects, including protected priority outcome, sorted labels/relationships, resolved group parent or new-parent content, and pending intents. Optional manual expected_actions_digest mismatch returns sanitized failure with zero issue/receipt writes and no retries. | High | Open | [build] | no |
| FR-006 | Same prepared plans and safeguards | A read-only whole-batch preparation precedes digest checks and every write; execution uses those same prepared rows, retaining independent source/policy/hold/permission/duplicate/parent/per-operation guards. No unchecked replanning after matching. Exclude usage/time/recovery bookkeeping and non-operative explanatory prose; bind actual new-parent title/body. | High | Open | [build] | no |
| FR-007 | Hosted/manual contract and evidence | Wire issues/expected_actions_digest safely through existing workflow permissions, emit only validated hash/flags, document advisory fresh previews without guard and trusted explanatory comments. Cover captured classification case/counterexamples and actual runtime duplicate/group create/reuse/replay safety with offline tests. | High | Open | [build] | no |

### Non-Functional Requirements
| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Bounded data | Existing 20-target/global file/input/call caps remain; definitions max100 entries/1000 characters each; manual target text max1024 characters; expected digest empty or64 lowercase hex. No new executable config, dependencies or endpoints. | Security | High | Open |
| NFR-002 | Verification | Existing 305 queue tests plus meaningful red-green controls pass, with Ruff/strict mypy and matching docs/architecture checks. Independent design/WP/complete-diff reviews pass. | Quality | High | Open |
| NFR-003 | Honest costs and nondeterminism | No automatic model retries or additional model calls; paid known/unknown usage survives guard failure. Offline fake responses never prove live semantic classification or live relationship-write success. | Reliability | High | Open |

### Constraints
| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Authority | Preserve validation, native catalog restrictions, human-priority/hold/relationship protection, authentication scopes, source provenance and existing receipt authority. No unilateral type freeze, issue-specific shortcut, keyword classifier or model-output normalization. | Security | High | Open |
| C-002 | Publication boundary | Child performs no push/PR/remote merge/live workflow/paid call/issue mutation or enablement. Parent owns agent-bus-only adapter/canaries/enablement; wider rollout, private harness and office2 remain on hold. | Operational | High | Open |
| C-003 | Simplicity | Optional digest is an action-set guard, not cross-run artifact retrieval or exact public-copy approval. No new permissions or opaque repair platform. Ambiguous partial-recovery normalization fails closed and requires a fresh preview. | Technical | High | Open |

### Key entities
Trusted type definition; requested work intent; effective per-mode target cap;
explicit manual target set; prepared writer row; canonical effective action set;
expected/current action digest; existing authenticated pending/completed receipt.

## Success Criteria
- **SC-001**: Actual classifier payload delivers meanings and the captured Research/counterexample distinction; uncertainty and live semantic limits are explicit. — [build] · no-op passable: no
- **SC-002**: A changed later or pending action refuses with zero writes, while the same-fixture matching action digest applies and unchanged replay remains idempotent. — [build] · no-op passable: no
- **SC-003**: Group selection of three and catchup selection of two respect four-call policy without starvation; malformed manual controls refuse before external work. — [build] · no-op passable: no
- **SC-004**: Complete local arc is clean/reviewed and all real canaries/automatic activation remain parent-owned, with wider rollout held. — [ratchet] · no-op passable: yes — paired with FR-001–007 additions

## Confirmed intent and coordination
User instructed fixing classification consistency, then testing duplicate linking
and grouping before enabling agent-bus automatic runs, with wider rollout on hold.
Parent explicitly approved optional trusted definitions, evidence-first guidance,
mode-aware batching/manual targets and narrow expected-action digest. Full arc
was already authorized without discovery/phase confirmations. Root's public adapter
worker owns its separate clone; shared input names are issues and expected_actions_digest.
