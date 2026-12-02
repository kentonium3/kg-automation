---
title: Priority capacity verification evidence
doc_type: review
status: approved
last_updated: '2026-12-02'
---

# Verification evidence

The fixture reproduces all sixteen current public priority names and descriptions,
including the existing spaced name P3 - feature. It changes no repository labels.

- TDD red: four focused cases failed under the original ten-label cap. The valid
  sixteen/twenty cases and refusal tests' valid sixteen-label positive controls
  were refused as too many priorities.
- One production change: the existing comparison now refuses counts greater than
  twenty instead of greater than ten. Error text and every other rule are unchanged.
- TDD green: four focused cases passed through the public validate_policy entry point.
- The complete existing issue_queue suite passed: 452 tests in 1.84 seconds.
- Ruff check passed; Ruff format check reported both changed files formatted.
- Strict mypy passed for all nine runtime source files.
- validate_docs passed; git diff --check passed.

The tests confirm both accepted mappings and original input are unchanged, twenty
is accepted, twenty-one is refused, and malformed descriptions are refused after
the same fixture has passed validation. No model calls, GitHub writes, credential
changes, activation or grouping were performed. Parent-owned publication and live
enrollment canaries remain pending.

The canonical claim used a bare codex actor and emitted its known independence
warning. The prescribed typed identity is recorded at review submission; no event
log or workflow state is edited manually. The prompt metadata handoff to the
reviewer follows the implementation skill's required review preparation.
