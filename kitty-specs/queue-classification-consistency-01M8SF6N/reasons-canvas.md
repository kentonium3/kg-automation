# REASONS Canvas

## Requirements
Deliver meanings/evidence-first semantics; bound mode-specific batches; allow manual
targets; optionally bind reviewed effective actions before every write. See FR-001–007.

## Entities
Trusted type meaning, requested work intent, target cap/manual set, prepared writer
row, effective action projection/digest, existing authenticated receipt/recovery.

## Approach
Improve semantic inputs without claiming deterministic models. Protect manual review
with an action digest, not raw-proposal hash or privileged artifact replay. Prepare
all rows read-only and execute the same guarded rows. Preserve fast zero-work replay.

## Structure
Two dependent WPs: policy/model/classifier primitives then collection/writer/CLI/
workflow integration and docs. Explicit disjoint ownership; one writer per lane.
Parent owns separate agent-bus adapter, publication and live canaries/activation.

## Operations
Red production payload/policy tests -> semantics primitives -> independent review;
red collection/digest/protected-state tests -> integrated controls/docs -> review;
accept/consolidate -> readonly complete-diff review -> parent handoff.

## Norms
305 baseline tests plus meaningful negative/matching positive controls, full lint/type/
docs checks. Actual paths, not fabricated output shapes. Honest live semantic limits.

## Safeguards
No keyword/ID classifier, type freeze, model repair/retry, new permissions/dependencies,
cross-run artifact fetch, raw logging or weakened protected-state/provenance checks.
Mismatch before all receipts/mutations. New-parent title/body bound. Wider rollout,
private harness and office2 held. No remote/live child actions.

## Deviations
User explicitly approved the current-workflow runner-before-review timing exception;
see workflow-timing-exception.md. Formal review and gated publication precede actual
canaries; agent-bus activation requires those canaries to pass. No runtime/security
guard changed and wider rollout remains held. Root-approved label-retention and
no-op guard details remain within the original plan.
