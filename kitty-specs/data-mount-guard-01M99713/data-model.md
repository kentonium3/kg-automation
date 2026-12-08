# Data Model: data-mount-guard-01M99713

## BootCheckStatus (file: `~claude/.local/state/felix/data-mount-check/last.json`, root fs)

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | int | `1` |
| `boot_id` | str | `/proc/sys/kernel/random/boot_id` at check time |
| `checked_at_utc` | str (ISO-8601 Z) | when the check ran |
| `mounted` | bool | `/data` is a mount point |
| `source` | str \| null | mount source from `findmnt` when mounted |
| `alerted` | bool | an alert was delivered for this boot (`emit` returned ok) |
| `attempts` | int | delivery attempts made this boot (0 when mounted) |
| `last_reason` | str \| null | `emit` reason from the last attempt (for example `NTFY_MISSING_TOPIC`) |
| `recovered` | bool | `/data` became mounted during the retry window |
| `decided` | bool | a terminal decision exists for this boot (mounted, alerted, or retries exhausted) |

**Invariants**
- At most one delivered alert per `boot_id`. If the file's `boot_id` equals the current one and `alerted` is true, the check exits 0 without emitting.
- The file is written atomically (temp file + rename) and never under `/data`.
- `mounted: true` implies `alerted: false` and `attempts: 0`, and it is **terminal for the boot**. A later run in the same `boot_id` exits 0 without checking or emitting, so a deliberate unmount later in the boot is never reported as a boot failure.
- Before each retry the mount is rechecked. If `/data` has been mounted since, the run records `mounted: true, recovered: true` and stops.

**State transitions (per boot)**: `absent → checked(mounted)`, terminal; or `absent → checked(not mounted, attempts=n, alerted=false) → … → checked(alerted=true)`, terminal for the boot. Exhausting retries leaves `alerted=false`, and the service exits non-zero so `systemctl --user --failed` shows it.

## UnitPolicy (file: `scripts/office2/data_mount_policy.json`)

| Field | Type | Meaning |
|---|---|---|
| `hold` | list[str] | claude user service names that must carry the `/data` start guard (`ExecStartPre=` the guard script) |
| `stand_down` | list[str] | alert-emitter services that must carry `ConditionPathIsMountPoint=/data` |
| `exempt` | list[str] | claude user services with no directive, each with a reason |
| `dropins` | object | unit name → repo path of a drop-in that carries the directive (the gateway) |
| `not_user_units` | list[str] | repo unit files that are system or office4 units, excluded from the policy |

**Invariant**: every `*.service` under the repo's unit directories appears in exactly one list. The policy test fails on an unclassified or doubly classified unit.

## Alert (felix-alert bus `Alert`, existing model)

- `source`: `office2/data-mount-check`
- `severity`: `critical`
- `title`: `office2: /data not mounted after boot`
- `description`: dependent services are held; check the disk check log
- `action`: run the diagnostic `python3 -m scripts.office2.data_mount_check --report`, then `sudo journalctl -b -u 'systemd-fsck@*'`, then the runbook section
- `details`: `boot_id`, `checked_at_utc`

## Corrections (2026-12-08, from the WP01/WP02 reviews and the Codex post-merge review)

Added, not rewritten. Source: reviewer-renata WP01 and WP02 verdicts; Codex post-merge finding 1.
- **`attempts` on recovery.** `mounted: true` implies `attempts: 0` only when `/data` was mounted at the first check. A `recovered: true` record keeps the real number of delivery attempts made before the mount appeared.
- **UnitPolicy shape.** `exempt` and `not_user_units` are objects mapping a name or path to its reason, not `list[str]`.
- **Alert ledger location.** The boot check routes the alert bus's best-effort ledger to `~/.local/state/felix/data-mount-check/alert-ledger/` (beside the status file, root fs), so even its ledger never lands under an unmounted `/data`. An operator-set `FELIX_ALERT_LEDGER_DIR` is respected unless it resolves under the mountpoint.
