# REASONS Canvas: Safe rejected-proposal evidence

## Requirements
FR-001–005 in spec.md: distinguish validation rejection using finite metadata;
capture bounded untrusted application evidence separately; preserve usage/failure
and writer isolation; upload only fresh evidence on failure; keep valid success
compatible and document actual artifact readership/operator setup.

## Entities
Fixed public diagnostic, rejected application candidate, typed projected evidence
envelope, minimal target/evidence identities, existing numeric usage. See data-model.md.
No new authority-bearing entity or validated proposal format.

## Approach
Instrument existing validation boundary without changing acceptance. Mandatory typed
projection and concrete work/byte caps were chosen after independent post-plan
review; public raw logging and blind retries cannot recover the failed candidate
safely. Optional evidence failure must not mask the primary error or paid usage.

## Structure
Existing proposals/model/CLI seam; existing reusable workflow infer step; matching
CLI README/runbook/architecture JSON/narrative. WP01 owns only enumerated production
and test files; orchestrator owns mission artifacts/state. Parent owns publication.

## Operations
T001 red controls -> T002 finite metadata/projected capture -> T003 optional exclusive
failure file and failure-only upload -> T004 docs and quality gates. Independent WP
review, acceptance/consolidation and complete-diff readonly review precede handoff.

## Norms
Production CLI and same-fixture positive controls; neutral synthetic fixtures only;
Ruff/strict mypy/full queue suite and doc validators. Honest known/unknown paid usage.
No root-cause claim from class-only original failure; actual live pilot remains parent.

## Safeguards
No credentials, provider envelopes, thinking or headers in diagnostics. No untrusted
content in public outputs. Unknown keys/wrong-type subtrees omitted. Depth8, nodes2048,
arrays100, string4096, complete65536 bytes. New isolated mode0600 file, no stale reuse
or Actions command-file aliases. Failure remains nonzero; no extra calls, repair,
validator weakening, permissions, writer execution, remote action or host changes.

## Deviations
None. Post-plan findings refined mandatory safeguards without widening scope.
