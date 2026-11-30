---
title: Diagnostics verification
doc_type: guide
status: approved
---
# Verification
Use the existing isolated test environment to run tests/issue_queue, Ruff and strict mypy. Fixtures use injected HTTP and canary strings, with no paid calls. Check stdout, stderr and step-summary files. After reviewed publication, update only the exact shared SHA in the public caller and provider claim, then run one default-branch manual preview with apply_changes=false. Do not infer authentication success or full pilot completion from offline tests.
