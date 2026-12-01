# Implementation Plan: Consistent queue classification and reviewed actions

Branch contract: current `kitty/mission-queue-classification-consistency-01M8SF6N`;
planning/base and final local target `codex/queue-classification-consistency`;
CLI match true. Parent owns source publication and separate agent-bus adapter.

## Technical Context
**Language/Version**: Python 3.12 standard library and existing Actions YAML.
**Primary Dependencies**: Existing issue_queue modules; no new dependencies/endpoints.
**Storage**: Existing snapshots/validated bundles/receipts; optional trusted policy map
and metadata-only digest. No cross-run artifact retrieval or credential storage.
**Testing**: Production CLI/library payload and writer paths with injected transport;
305 baseline tests plus red-green controls, Ruff, strict mypy, docs/architecture checks.
**Target Platform**: Existing GitHub-hosted shared workflow and offline CLI tests.
**Scale/Scope**: Two dependent WPs, one shared computed lane; one writer at a time.
**Constraints**: No live calls, remote action, automatic enablement or broader rollout
by child. Preserve strict validators/permissions/provenance/protected human state.

## Summary and engineering alignment
Missing delivered meanings allowed Research/Debt ambiguity; structured validation
correctly accepted both outputs. Deliver authoritative meanings and evidence-first
rules, but do not pretend prompts guarantee deterministic judgment. A separate manual
preview is advisory unless its effective actions_digest is supplied to a later apply.
Automatic jobs infer once and execute that run's validated plan without a manual guard.

Parent approved trusted type_definitions, mode-aware target caps, manual issues and
optional expected_actions_digest. Root's adapter worker uses those exact names in its
separate clone. Wider rollout, private harness and office2 are out of scope.

## Charter Check
Deterministic helpers own budgets and action identity; model proposes within trusted
taxonomy, never authority. Preserve human priority/hold/parent protections and receipt
authorship. Graceful failure retains paid usage; digest mismatch is zero-write and
metadata-only. No new permission, dependency, host/deploy/rebaseline or secret surface.
Existing scope permits automatic public administrative comments after root's canaries.

## Design

### D1 — Trusted definitions and semantic guidance
Add optional policy type_definitions (dict, at most100 entries, exact keys equal
configured types, each nonempty/control-free text at most1000 characters). If absent,
do not inject a new field into normalized policy or change its hash. Supply established
six-type definitions filtered to configured names as classifier-context fallback.
An explicit map replaces that fallback and supports custom types. Missing meanings
must lead to ambiguity/abstention, not a guessed custom-type interpretation.

Classifier context includes type_definitions beside existing type names/catalog.
Prompt rules classify requested work and evidence of violated contracts; measurement
before choosing a remedy is Research, a concrete behavior-preserving cleanup is Debt,
a known broken intended contract is Bug even if diagnosis/refactoring is needed.
Feature/Documentation/RFC retain established meanings. Infrastructure/test context
and words such as investigate/refactor never alone decide type. Retain fitting
managed labels; change/remove only for concrete scope evidence; add secondary areas
or platforms only with support. No ID rules, keyword classifier, type freeze, retries
or post-hoc normalization. Existing bounded prose/evidence field rules remain intact.

### D2 — Mode-aware target bounds
Add a pure effective_target_limit(policy,mode) helper: group -> max_targets;
other classification modes -> min(max_targets,max_calls//2). Group retains its
existing one model call. Insufficient classification call budget refuses before
collection/paid inference when nonempty work is requested. Collection issue_window
stride, default target slicing, explicit-target bounds and snapshot/inference
preflight use the effective limit. Do not reduce group capacity or increase budgets.
Keep disabled/empty work zero-cost and preserve existing global byte/input caps.

### D3 — Explicit manual target list
Reusable input `issues`: string default empty. CLI `collect --issues "36, 77,79"`
parses at most1024 ASCII characters into unique positive integers (spaces around
comma entries permitted), no empty item/duplicates/over-cap values. It is mutually
exclusive with --issue; library collect receives an optional list with equivalent
checks before taxonomy/network reads. Hosted explicit lists require authenticated
workflow_dispatch; automatic intake/catchup/group use normal bounded selection.
Read all selected reports, require open state and preserve original comparison and
completeness logic. Explicit IDs outside candidate window are included as before.

### D4 — Whole-batch read-only writer preparation
Refactor the existing writer.apply seam, not output validation. After policy and
takeover permission guards, prepare all pending, fresh issue and group rows using
the existing receipts/lineage/pending guards, live fingerprint/hold checks,
_plan_issue/_verify_duplicates, _plan_group/_new_group_review and parent/member guards.
Preparation performs no _save, receipt comment, parent creation or issue mutation.
Compute/check one digest, then execute those SAME rows; do not hash a raw proposal
and later replan. Existing per-operation freshness/source/policy/duplicate/parent
checks remain independent and can still stop execution after a concurrent change.
This is not a transaction promise: later network races may still produce existing
tracked partial writes; the guard itself always runs before all writes.

For two selected targets that compare each other as duplicates, earlier legitimate
metadata writes must not invalidate the later row merely through this batch's own
effects. After successful _execute_issue, retain the final issue read already
verified by _fresh_intent. Advance ONLY later prepared duplicate-baseline reservations
for this selected target, requiring their old hash equals the target's exact prepared
pre-write _comparison_hash. Replace only that bookkeeping hash with its verified
post-write hash; never change actions, fields or digest. No advancement after failed/
uncertain execution or from arbitrary live reads. Later _verify_reserved_duplicates
still re-reads and rejects external body/type/label/non-receipt-comment changes.

### D5 — Canonical effective action projection
Hash a versioned canonical JSON projection with repository/policy hash, sorted target
IDs and effective prepared intents. Include classified/abstained disposition,
effective native type, sorted managed labels/priority, operation kind/value/stage,
sorted duplicate target IDs, group members and resolved existing parent. Include
the actual new-parent title/body/labels/optional type from _new_parent_data; those
are issue mutations and cannot be dropped to make fresh prose match. Include pending
intents before any resumption save; exclude completion counters, provenance/run/time
bookkeeping, usage and non-operative explanatory rationale/comment wording.

The digest approves administrative effects, not exact-copy explanatory receipts.
Receipt authority stays in validated structured IDs/actions and fixed rendering;
model prose never grants permission or claims human approval. Duplicate linking is
a link in the source authenticated receipt, not reciprocal target comments.

Pending creation intent must not be mistaken for an unrelated existing-parent choice
just because a parent number was allocated/rediscovered. Use existing pending creation
state to preserve meaning where unambiguous; otherwise fail closed and require a
fresh recovery preview. Do not invent state normalization or weaken recovery guards.

### D6 — Optional manual guard and metadata
Input `expected_actions_digest`: string default empty, otherwise exactly64 lowercase
hex characters. CLI preview/apply accepts --expected-actions-digest; hosted nonempty
guard is manual-only. Workflow validates malformed/manual controls in collect before
inference and forwards values via environment variables/quoted args, never shell code.
writer.apply accepts the optional expected value and compares after full preparation.
Mismatch raises a sanitized WriterError carrying bounded usage plus fixed
actions_digest_mismatch=true and current actions_digest, with zero receipt/issue writes.
Never log expected/source content or exception prose. No retry.

Preview/apply aggregate JSON, step summary and fixed GITHUB_OUTPUT expose validated
actions_digest; mismatch flag is exact boolean. If useful, reusable workflow exposes
that output without new permissions. Empty expected value retains automatic mode.
The proven unchanged collector path still skips inference/apply entirely as a
successful zero-call/zero-write no-op; the guard does not force work to check an old
digest when no writer plan is needed. Document this boundary and advisory previews.

## Implementation Concern Map and ownership

### IC-01 — Classification semantics and shared budget primitive (WP01)
FR-001, FR-002; NFR-001/003; C-001. Own policy.py, model.py, classifier.md,
test_inference.py and a new test_policy.py. Deliver bounded optional definitions,
fallback meanings, effective target helper and evidence-first type/label guidance.
Tests first: actual production payload delivers explicit/fallback definitions,
captured84 work/context and contrasting Bug/Debt/unknown/invalid-label cases. Mocks
prove delivery/validation, not live semantic correctness. Do not add a classifier
heuristic. Policy optionality/hash and mode helper edge cases get direct tests.

### IC-02 — Bounded manual execution and reviewed action set (WP02)
FR-003–007; NFR-001–003; C-001–003. Depends WP01. Own snapshot.py, proposals.py,
writer.py, __main__.py, reusable workflow, test_collection.py/test_writer.py/
test_cli_workflow.py and CLI/runbook/architecture narrative+JSON. No overlap with WP01.
Wire helper into collection/stride/preflight, add explicit targets and prepared
action digest/guard, preserve source/priority/receipt/parent invariants.

## Validation
Red-green tests must invoke production entry points, with same-fixture matching
positive controls. Type guidance tests inspect actual Messages payload and frozen
meanings/counterexamples; captured Research/Debt fresh proposals remain structurally
valid and the guard—not a fake semantic validator—refuses changed effects.

Batch tests prove max_targets3/max_calls4 yields catchup2/group3, stride2 without
starvation and no request for malformed/duplicate/mutually conflicting/over-cap/
nonmanual lists. Preserve explicit singular and disabled/empty behavior.

Digest tests cover type/label/effective priority/duplicate/group member/resolved parent/
new-parent title/body changes, a later-target mismatch, pending/new mixed batches and
resumption lineage with zero save/write. Sorting/usage/time/explanatory rationale
changes stay stable; ignored human-priority proposals hash the protected outcome.
Matching guard still fails stale source/policy/hold/permission/duplicate/parent checks.
New-parent creation/reuse and receipt idempotency use actual writer/CLI paths.
Two selected cross-duplicate targets with legitimate metadata changes must complete
under a matching digest without replanning; injected external changes after the
first completion must still stop the second, and baseline conflicts/uncertain first
execution must fail closed without adopting arbitrary state.
No real issue/API/model calls in child. Run full queue tests, Ruff, strict mypy,
docs/architecture/generated checks. Root performs real duplicate/group canaries and
enables only agent-bus after those pass; wider rollout stays held.

## Reviews and publication
Mandatory plain Codex readonly post-plan review before tasks, native independent
review per WP, acceptance/consolidation, then plain Codex complete-diff readonly
review. Fix material findings. Root publishes the final source, coordinates exact
provider job_workflow_ref pin and owns all external/live steps.

## Design review record
Mandatory readonly Codex post-plan review approved with no material findings.
Parent independently identified the cross-target comparison self-staleness case;
read-only explorer supplied the bounded verified compare-and-advance bookkeeping
seam above. This refines existing source-safety requirements without new actions.
Targeted plain Codex readonly supplement independently approved that refinement:
exact original reservation comparison plus successful verified final read preserves
external stale guards without changing prepared actions/digest. No material findings.
