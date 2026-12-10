---
affected_files: []
cycle_number: 1
mission_slug: office4-backup-backoff-alert-01M9EJ9K
reproduction_command:
reviewed_at: '2026-12-10T17:21:00Z'
reviewer_agent: codex
wp_id: WP02
---

# WP02 review, cycle 1: changes requested

Reviewer: Codex (OpenAI Codex CLI, read-only sandbox), 2026-12-10. Implementer: Claude Opus 5.5 (python-pedro). The lead (Claude Opus 5.5) records this verdict and applied the lean-delivery@1 triage. The plan addendum is commit 12c606956 (plan ruling 5, revised; Known limitations).

Codex confirmed that the verifier is read-only and cannot page; that the manifest's discovery, schema, executable mode, gate and invocation match felix-deployer; and that no doc claims the office4 schedule is live. Tests: 3418 passed, 4 skipped.

## 1. HIGH: the 23h45min window blocks the next night on the spring DST night. FIX.

- `scripts/office4/backup/office4-backup.service`: StartLimitIntervalSec is wrong. The start limit counts monotonic time. On the spring-forward night, 03:40 EST to the next day's 03:30 EDT is only 22h50min (1,370 min; checked for 2026–2030). After a fully failed night, the next night's start falls inside the 23h45min window and is refused.
- Fix: `StartLimitIntervalSec=22h30min`. With it, the 7th start is refused whenever an attempt fails in under about 2.65 h, and six starts always fit.
- Update `test_retry_schedule.py`'s safety case so it uses real America/New_York wall-clock times across a spring-forward date: the minimum gap between consecutive 03:30 + jitter starts must exceed W. Assert the exact value `22h30min`. Keep it to the owning test; do not add a new layer.
- Update every doc, unit comment or runbook line that says 23h45min, "23 h 50 min", or the old ~2.86 h threshold.

## 2. Catch-up case. Wording only (rare, known limitation).

A `Persistent=` catch-up that starts late (after about 05:00) and uses all six attempts makes systemd refuse the next night's scheduled run. The night after runs normally. The runbook's "one fewer retry" wording is wrong. Replace it with this behaviour and the `reset-failed` recovery, matching plan Known limitations. No test.

## 3. MEDIUM, rare: near-timeout failures can retry indefinitely. Wording only.

When every attempt fails after more than about 2.65 h, each start-limit window expires before its 7th start, so retries continue about every 5 h until a run succeeds. Remove unconditional claims of "at most 6 attempts" in the docs and unit comments. Say instead: at most 6 when attempts fail in under about 2.6 h, which covers office2 being unreachable. Add this case to the runbook's known limits. No test, no machinery.
