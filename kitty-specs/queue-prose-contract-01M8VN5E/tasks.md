# Work Packages

## WP01 — Protected administrative prose contract

Priority P1; dependencies none. One bounded producer/validator/writer safety seam.
Independent test: unsafe actual inference response rejects with existing diagnostics
and zero writer calls, while neutral same-fixture counterpart reaches actual writer
preview/execution; prior receipts retain original acceptance/rendering.

T001 Add red field/characterization/inference/CLI tests and matching positives (WP01)
T002 Extract pure existing guard/renderer and reject incompatible proposal prose (WP01)
T003 Align all three prompts and verify actual production request payloads (WP01)
T004 Update matching docs and complete queue/quality checks (WP01)

Prompt: [WP01-prose-contract.md](tasks/WP01-prose-contract.md).
Coverage: FR-001–004, NFR-001/002, C-001–003, SC-001–003.
No concurrent writers. Orchestrator owns state/commits/mission artifacts; independent
implementer owns declared source/tests/docs; reviewer independently examines all.
Parent owns new exact pin, hosted publication/CI/canaries/conditional activation.
