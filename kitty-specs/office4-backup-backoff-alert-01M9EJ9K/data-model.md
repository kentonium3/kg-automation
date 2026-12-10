# Data Model: office4 backup backoff retries and early missed-run alert

## Inventory: `health_check.deadline` (new, optional, state-file only)

Declared on `office4-restic-backup` in `docs/design/architecture/data/service-inventory.json`:

```json
"deadline": {
  "component_id": "office4-restic-backup-nightly",
  "local_time": "09:00",
  "window_start_local": "03:20",
  "timezone": "America/New_York",
  "arrival_key": "script_finished_at_utc",
  "message": "office4 backup missed: no record from office4 since {window_start}. office4 may not be able to reach office2 over the LAN backup path, or office4 was off."
}
```

**Validation** (`check_deadline` in `tooling/scripts/validate_architecture_data.py`):
- The method is `state-file`.
- The times parse as `HH:MM`, and `window_start_local` < `local_time`.
- The timezone resolves with `zoneinfo`.
- `component_id` is unique across the inventory.
- `arrival_key` is declared in the entry's `key_ledger` (adjudicated or diagnostic_only).
- `message` contains `{window_start}`, and no other placeholder.

## Judged night (derived, not stored)

For an evaluation instant `now`, `now_et = to_et(now)`:
- `deadline_today = now_et.date() at local_time (ET)`
- If `now_et ≥ deadline_today`, then `night = now_et.date()`; otherwise `night = now_et.date() − 1 day`.
- `window_start = night at window_start_local (ET)`; `deadline = night at local_time (ET)`.

## Deadline verdict (evaluator output)

| Field | Type | Meaning |
|---|---|---|
| `outcome` | `healthy` \| `missed` \| `skip` | `skip` only when the record file exists but cannot be read or parsed as JSON. A skip is never routed or stored (plan ruling 7). A missing file means no record. |
| `night` | ISO date | the judged night |
| `signal` | str | `missed:<night>` or `ok:<night>`, used by the dedup fingerprint |
| `evidence` | str | `missed`: the `message` with `{window_start}` filled in (ET ISO), plus `last record <arrival ts ET or "none">`. `healthy`: `record received from office4 for night <D> at <ts ET>; the backup result is judged separately`. No other record fields (NFR-004). |

**Rule**: the outcome is `missed` iff the arrival timestamp is absent, unparseable as an instant, before `window_start`, or after `now` plus the skew tolerance. Otherwise it is `healthy`.

## Dedup episode

- Key: `office4-restic-backup-nightly`, independent of `office4-restic-backup`.
- Routed with `emit_on_first_seen=True` (outcomes are only `healthy`/`missed`; a first-seen `healthy` does not emit, by `dedup.decide`).
- Transitions:
  - `healthy`→`missed`, or first-seen `missed`, pages (ERROR, severity `missed` added to `_SEVERITY_BY_OUTCOME`).
  - `missed`→`missed` with the same signal (same night) is suppressed.
  - `missed` for an earlier night → `missed` for a later night: the stored entry is dropped first, so it pages at once as a new episode (plan ruling 7).
  - `missed`→`healthy` sends the standard INFO "recovered".
  - `skip` changes nothing.

## office4 unit (changed directives)

| Directive | Before | After |
|---|---|---|
| `StartLimitIntervalSec` | `6h` | `22h30min` (revised 2026-12-10 from `23h45min`; plan ruling 5) |
| `StartLimitBurst` | `3` | `6` |
| `RestartSec` | `15min` | `15min` |
| `RestartSteps` | — | `4` |
| `RestartMaxDelaySec` | — | `2h` |

The record's key set is unchanged (C-006).
