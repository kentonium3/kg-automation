---
title: Diagnostic value contract
doc_type: design
status: approved
---
# Diagnostic value contract
Diagnostic is a transient value, not a stored entity: error_code from a finite allowlist; error_stage derived from code; optional http_status exact integer100..599 only for an HTTP failure. Generic fallback: inference_failed, stage inference, no status. Never serialize exception state wholesale. Existing usage remains an independent bounded numeric record. No lifecycle or database changes.
