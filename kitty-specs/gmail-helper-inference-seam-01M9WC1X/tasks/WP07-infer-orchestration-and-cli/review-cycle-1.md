---
affected_files: []
cycle_number: 1
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T19:01:07Z'
reviewer_agent: codex
wp_id: WP07
---

# WP07 review — cycle 1 (Codex GPT-6, read-only, 2026-12-15) — REJECT

[MAJOR] scripts/common/inference/seam.py:194 — **The overall deadline does not bound admission, settlement, or alert delivery.** `left` is calculated before admission and reused afterward; settlement and alerts receive no remaining-time limit. With `timeout_seconds=1`, I held the real journal lock for 6.3 seconds before admission and again before settlement. Both waits satisfied the individual 10-second limit, but `infer()` returned `Decided` after **12.619 seconds**, exceeding its **12-second** contract. Pass a shared deadline through blocking operations, recalculate remaining time after admission, bound alert delivery, and add a contention regression test.


## Orchestrator notes (felix-lead)
- Realistic likelihood is low (journal appends take milliseconds), but the deadline is a stated contract and the fix is cheap, so fix it. Keep it small:
  - Compute one absolute deadline at call start (already done) and derive `remaining()` fresh before EVERY blocking step: each admission, each adapter call, each settle, and each alert.
  - Pass `timeout=min(LOCK_TIMEOUT_SECONDS, max(0.0, remaining()))` into the journal lock for admission and settle (journal.locked already takes a timeout; add a keyword pass-through on budget.admit/settle and alerts.maybe_alert if needed — minimal edits to WP06 files are in scope, keep WP06 tests green).
  - Settle that cannot get the lock in time -> existing `Failed(record_write_failed)` path, with the reservation left open and charged at max (fail-safe). Alert with no time left -> skipped silently (alerts are best effort; outcome unchanged).
  - Regression test with real cross-process lock contention: infer() returns within 2*timeout+10s (+ small epsilon) under a held lock, for both the admission and the settle phase.
- Everything else passed (orchestrator re-ran the full suite unsandboxed: 348 passed). Do not rework anything else.
