---
affected_files: []
cycle_number: 2
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T19:07:59Z'
reviewer_agent: codex
wp_id: WP07
---

# WP07 review — cycle 2 (Codex GPT-6, read-only, 2026-12-15) — REJECT

[MAJOR] scripts/common/inference/alerts.py:186 — **Production emission can still block indefinitely.** Although HTTP delivery has curl’s 10-second limit and a 15-second subprocess timeout, production `emit()` subsequently calls `record_alert()`, whose `scripts/common/alert_bus/ledger.py:87` acquires a blocking flock without a timeout. A stalled emitter holding that daily ledger lock therefore blocks `infer()` indefinitely. With `timeout_seconds=1`, holding the real alert-ledger lock for 13.2 seconds produced `Refused` after **13.206 seconds**, exceeding the 12-second contract; no provider was contacted. Bound production emission end to end, including ledger locking, and add a regression using the default emitter.

The repeated **6.3s + 6.3s journal contention probe passed**: `Failed(record_write_failed)` after **12.012 seconds**, one provider call, no settlement. The reservation remained open.


## Orchestrator notes (felix-lead)
- Realistic likelihood is low (needs another emitter stalled on the shared alert ledger), but NFR-005 is a stated bound, so close it without touching shared alert_bus code (scripts/common/alert_bus/** is outside this mission's ownership):
  - In seam.py, run each alert step (the whole maybe_alert call, budget and failure) through WP05's `run_bounded` (adapters/base.py) with `timeout = max(0, remaining())`. If it does not finish in time, infer() returns its outcome unchanged; the daemon thread is abandoned (best effort; the marker's attempted-state accounting stays fail-safe, and the OS releases flocks at process exit).
  - Exceptions from the alert thread must not escape or print (no thread excepthook output); run_bounded already returns plain values — confirm.
  - Regression: default production emitter path (monkeypatch only the ntfy transport/curl so nothing leaves the machine) with the real alert ledger lock held by a subprocess -> infer() returns within 2*timeout+10s (+ small epsilon).
- Last cycle (3 of 3) next; everything else passed (journal contention probe passed at 12.012s) — touch nothing else.
