# Decision Moment `01M9EQ18R9T7N22R9KNRV0HSKE`

- **Mission:** `office4-backup-backoff-alert-01M9EJ9K`
- **Origin flow:** `specify`
- **Slot key:** `specify.retry.schedule`
- **Input key:** `retry_schedule`
- **Status:** `resolved`
- **Created:** `2026-12-10T00:53:12.586016+00:00`
- **Resolved:** `2026-12-10T00:53:13.967763+00:00`
- **Resolved by:** `kent`
- **Opened by:** `cli`
- **Other answer:** `false`

## Question

What retry schedule should office4's backup use after a failed run?

## Options

- Exponential backoff 15min -> 2h cap over 5 retries, no jitter (recommended)
- Other

## Final answer

Exponential backoff 15min -> 2h cap over 5 retries, no jitter (recommended)

## Rationale

Proposed 2026-12-09 alongside the 09:00 deadline; Kent accepted the deadline and raised no objection to the schedule. Read back in the Intent Summary for confirmation.

## Change log

- `2026-12-10T00:53:12.586016+00:00` - opened
- `2026-12-10T00:53:13.967763+00:00` - resolved (final_answer="Exponential backoff 15min -> 2h cap over 5 retries, no jitter (recommended)")
