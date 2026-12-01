# Work Packages: Safe rejected-proposal evidence

## WP01 — Safe proposal diagnostics and evidence

Priority P1. Dependencies: none. One cohesive code-change WP owns the existing
validation/inference/CLI diagnostic boundary, hosted failure upload and docs.
Independent test: injected production CLI rejects invalid model application output
with fixed metadata, a distinct bounded artifact and preserved usage; same fixture
with valid output succeeds without a diagnostic upload or extra calls.

T001 Add red-green production CLI and bounded projection/path safety controls (WP01)
T002 Implement finite ProposalError diagnostics and stage-specific evidence projection (WP01)
T003 Integrate optional safe failure output and failure-only hosted upload (WP01)
T004 Update CLI/runbook/architecture documentation and verify full quality gates (WP01)

Prompt: [WP01-safe-proposal-diagnostics.md](tasks/WP01-safe-proposal-diagnostics.md).
One execution lane; no parallel source ownership. Orchestrator owns lifecycle and
mission artifacts. Implementer owns listed production/test paths only and preserves
unrelated edits. Parent owns remote publication, exact pin integration and real pilot.

## Coverage

FR-001/002: T001/T002. FR-003: T001/T002/T003. FR-004: T001/T003.
FR-005: T001/T004. All NFRs/constraints and success criteria covered by WP01.
