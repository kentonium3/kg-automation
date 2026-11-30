---
title: Diagnostics reasons canvas
doc_type: design
status: approved
---
# REASONS Canvas
## Requirements
See spec.md: actionable fixed diagnostics with zero secret disclosure and unchanged authority/accounting.
## Entities
Transient Diagnostic and numeric Usage; no persistent state.
## Approach
Fixed categories at existing failure raises; emission-time whitelist. Raw error logging rejected.
## Structure
Existing model error boundary, CLI reporting, mocked tests and same-feature documentation.
## Observations
Actual pilot failed pre-Messages; precise cause still unknown.
## Next steps
Post-plan review, tasks after the planning stop gate, red/green implementation, independent review and publication, exact provider pin update, read-only retry.
## Safeguards
No provider bodies, credentials, claim relaxation, new retries or automated issue mutation.
