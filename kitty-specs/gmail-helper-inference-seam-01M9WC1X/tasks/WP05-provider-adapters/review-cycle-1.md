---
affected_files: []
cycle_number: 1
mission_slug: gmail-helper-inference-seam-01M9WC1X
reproduction_command:
reviewed_at: '2026-12-15T18:19:16Z'
reviewer_agent: codex
wp_id: WP05
---

# WP05 review — cycle 1 (Codex GPT-6, read-only, 2026-12-15) — REJECT

- [MAJOR] scripts/common/inference/adapters/anthropic_adapter.py:47 — Logging protection misses SDK child loggers. With `anthropic._base_client` set to DEBUG, a real SDK call through `MockTransport` logged the prompt marker despite `_pin_logging()`. Parent logger filters do not process propagated child records. Apply protection to emitting loggers or handlers, and add a real-SDK logging regression with a positive control.

- [MAJOR] scripts/common/inference/adapters/openai_compat_adapter.py:65 — The configured timeout does not bound an attempt. Capability negotiation gives both requests the full timeout; two responses delayed 0.65 seconds each returned successfully after 1.30 seconds with `timeout_seconds=1`. HTTPX timeouts also bound individual network operations rather than total elapsed time, affecting the Anthropic SDK configuration too. Enforce one elapsed-time deadline across each attempt, including negotiation and response reading.

- [MAJOR] scripts/common/inference/adapters/openai_compat_adapter.py:99 — Valid JSON scalars are rejected before seam validation. Probes returning `true`, `42`, `"valid"` and `null` all raised `not_json`; `true` matched the supplied boolean schema. Return every successfully decoded JSON value and leave schema validation to the seam.


## Orchestrator notes (felix-lead)
- Fix all three. For logging: protect at the record source (e.g. a filter installed on a handler-independent level such as a logging record-factory wrapper scoped to the `anthropic`, `httpx`, `httpcore` families and their children, or set those families' child loggers explicitly) and add a regression that drives a real `anthropic.Anthropic` client through an `httpx.MockTransport` with `anthropic._base_client` at DEBUG, asserting the marker is absent, plus a positive control that the marker reaches the transport.
- For the deadline: one monotonic deadline per `complete()` call covering negotiation fallback and body read; each request gets `min(remaining)`; exceeding it is `AdapterError("timeout")`. Test with a stub that delays twice.
- Return any successfully decoded JSON value as `parsed` (scalars, null included); the seam validates.
- Note for your testing: the reviewer's sandbox blocks loopback sockets, so 9 stub-server tests could not run there; run them yourself and report the count.
