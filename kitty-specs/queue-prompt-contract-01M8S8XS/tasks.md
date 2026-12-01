# Work Packages

## WP01 — Align prompt evidence fields
Priority P1; dependencies none. One cohesive prompt/test/docs WP.
Independent proof: production prepared system payloads express field-exclusive
evidence rules; captured bad rationale remains rejected and prose counterpart passes.

T001 Add red production payload and captured/prose validation regressions (WP01)
T002 Clarify all three prompt field contracts without runtime code changes (WP01)
T003 Synchronize docs and run full local checks (WP01)

Prompt: [WP01-prompt-field-contract.md](tasks/WP01-prompt-field-contract.md).
No parallel source ownership. Orchestrator owns mission artifacts/lifecycle and
matching docs while delegated implementer owns prompts/tests. Parent owns remote/live.

Coverage: FR-001 T001/T002; FR-002 T001; FR-003 T003; all NFRs/constraints/SCs WP01.
