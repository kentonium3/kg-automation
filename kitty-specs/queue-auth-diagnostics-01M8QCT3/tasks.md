---
title: Safe diagnostics work packages
doc_type: plan
status: approved
---
# Work Packages

## WP01 — Safe inference diagnostics
One cohesive error-reporting seam. Priority P1. Dependencies: none.
Prompt: tasks/WP01-safe-diagnostics.md. Independent test: mocked CLI transport failures emit fixed categories without canary content, and valid inference remains successful.

T001 Add failing CLI diagnostic and confidentiality controls (WP01)
T002 Implement bounded diagnostic values at inference error boundaries (WP01)
T003 Integrate sanitized CLI and summary emission (WP01)
T004 Synchronize operator and architecture documentation (WP01)
T005 Run regression/security checks and provide reviewed deployment evidence (WP01)

## Execution and boundaries
Single work package, five subtasks; no parallel editing. IC-01 and IC-02 are combined because reporting, tests and same-feature docs must agree. Fixed diagnostics are deterministic library work; interpretation of the real pilot failure remains operator/agent judgment after retry. Hosted preview is gated by the external exact SHA claim update and tracked separately; no false success claim.

## Coverage
FR-001/FR-002 -> T001,T002,T003; FR-003 -> T001,T002,T005; FR-004 -> T004,T005; NFR-001/NFR-002 -> T001,T002,T003,T005; C-001/C-002 -> all. SC-003 publication can be verified before provider rule update, but live retry remains explicitly pending until that external action.
