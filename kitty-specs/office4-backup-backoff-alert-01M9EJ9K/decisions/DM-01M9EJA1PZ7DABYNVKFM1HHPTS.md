# Decision Moment `01M9EJA1PZ7DABYNVKFM1HHPTS`

- **Mission:** `office4-backup-backoff-alert-01M9EJ9K`
- **Origin flow:** `specify`
- **Slot key:** `specify.detection.signal-path`
- **Input key:** `detection_signal_path`
- **Status:** `resolved`
- **Created:** `2026-12-09T23:30:37.407648+00:00`
- **Resolved:** `2026-12-10T00:52:52.903387+00:00`
- **Resolved by:** `kent`
- **Opened by:** `cli`
- **Other answer:** `false`

## Question

How should office2 learn that office4's nightly backup missed (given the record travels over the same SFTP path that fails)? A) deadline rule on office2: page if no fresh record by a set morning time, worded as 'missed tonight; office4 may not reach office2'; B) add a tailnet status path from office4; C) office2 probes office4 over the tailnet

## Options

- A: deadline rule on office2 (recommended)
- B: tailnet status path from office4
- C: office2 probes office4
- Other

## Final answer

A: deadline rule on office2 (recommended)

## Rationale

Kent chose A 2026-12-09: office2-only, deterministic, no new office4->office2 path, no ADR-0008 or jail change. Deadline time not yet stated; 09:00 ET proposed.

## Change log

- `2026-12-09T23:30:37.407648+00:00` - opened
- `2026-12-10T00:52:52.903387+00:00` - resolved (final_answer="A: deadline rule on office2 (recommended)")
