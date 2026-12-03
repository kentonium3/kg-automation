# Data Model: office4 scheduled backup

**Rev 2, 2026-12-02**, after the post-plan review. The changes are listed in the contract's change log; the contract rev 2 governs any wording conflict.

## Entity: backup record (`last-backup.json`)

**Producer**: `scripts/office4/backup/office4-backup.sh`, from its EXIT trap, on every exit.
**Locations**:
- local: office4 `~/.local/state/office4-backup/last-backup.json`;
- observed: office2 `/mnt/backups/office4/state/last-backup.json` (jail path `/state/last-backup.json`).

**Write discipline**:
- Locally: `.tmp` then `mv -f`.
- Upload: `put` to `/state/last-backup.json.tmp`, `chmod 640`, then an atomic `rename` (OpenSSH `posix-rename`), so the canary never reads a partial or unreadable file. There is no non-atomic fallback.
- If the upload fails, the local record keeps an explicit note (`upload_ok` diagnostic) and office2's copy goes stale. A stale observed record is the intended signal.

**Sentinels**: an exit code that was never reached is the integer `127`, never `null`. A measurement that was never taken is `null`. It reads `unknown` where the ledger marks it `unmeasured_is_unknown` (`snapshot_count`) and **unhealthy** otherwise (`repo_fs_free_bytes`).

| Key | Type | Ledger | Rule |
|---|---|---|---|
| `producer` | string | adjudicated `good_values: ["office4-restic-backup"]` | C-006 identity |
| `schema_version` | int | adjudicated `good_values: [1]` | |
| `restic_exit_code` | int | adjudicated `good_values: [0]` (**rev 3**, was `[0, 3]`) | 3 = snapshot produced but some files unreadable, i.e. incomplete: unhealthy on office4, cause `backup_incomplete`. **Never merge with the prune set** (#902). |
| `prune_exit_code` | int | adjudicated `good_values: [0]` | 127 = not reached |
| `integrity_check_passed` | bool or null | adjudicated `good_values: [true, null]` | **sticky** (rev 2): carries forward `false` until a check passes; `null` only when no check has ever been recorded |
| `last_integrity_check_utc` | ISO string | adjudicated `freshness`, `max_age_seconds: 777600` (9 days) | catches the weekly check silently stopping; carried forward from the previous record |
| `snapshot_timestamp_utc` | ISO string | adjudicated `freshness`, `anchor: true` (component `max_age_seconds: 100800`) | sole freshness anchor, **true UTC** converted from restic's local offset time; taken from this run's `backup --json`; the global future-skew guard applies |
| `snapshot_count` | int or null | adjudicated `minimum: 2`, `unmeasured_is_unknown` (no suppress window; see contract §3) | count of host `Office4` snapshots across all path groups; catches a wiped repository (FR-013) |
| `files_processed` | int | adjudicated `minimum: 1` | catches an empty snapshot |
| `source_roots_present` | bool | adjudicated `good_values: [true]` | `/home/kgale` present in the snapshot |
| `repo_fs_free_bytes` | int or null | adjudicated `minimum: 53687091200` (50 GiB) | office2 drive free space via SFTP `df` (statvfs). `null` is **unhealthy** by design |
| `snapshot_id` | string | diagnostic_only | |
| `repo_size_bytes` | int or null | diagnostic_only | |
| `script_finished_at_utc` | ISO string | diagnostic_only | **never** a freshness fallback (#902) |
| `integrity_check_run` | bool | diagnostic_only | |
| `failure_reason` | string or null | diagnostic_only, plus `cause` codes | see below |
| `unreadable_count` | int or null | diagnostic_only (**rev 3**) | count of restic `error` messages in this run |
| `upload_ok` | bool | diagnostic_only | local record only; office2's copy is the previous run's when false |

Rev 3: 18 keys. The reconciliation test fails if the emitted key set differs from adjudicated ∪ diagnostic_only.

**`cause` codes** (`failure_reason`):

| Code | Plain words |
|---|---|
| `password_unreadable` | restic password file could not be read |
| `repo_unreachable` | office2 backup account or repository could not be reached |
| `repo_inaccessible` | restic repository could not be opened |
| `backup_failed` | restic backup command failed |
| `backup_incomplete` (rev 3) | some files could not be read; the snapshot is incomplete |
| `unclassified` | backup script exited early for an unclassified reason |

## Entity: inventory component `office4-restic-backup`

The new `service-inventory.json` `services[]` entry:
- `name: office4-restic-backup`;
- `type: systemd_user_timer` (the exact validator enum spelling);
- `host: office4`;
- `observed_on: office2`, if the schema permits; otherwise in `note`;
- `schedule` (timer spec);
- `repository: sftp:office2-backup:/repo` (jail-relative);
- `password_file: /etc/restic/office4-password` on office4;
- `backup_sources: ["/home/kgale"]`, `backup_excludes` (from `excludes.txt`);
- `deployed_by: manual`, `status: planned` at merge, flipped to `active` after the first healthy upload, `risk_tier: 2`;
- `health_check`: `method: state-file`, `state_path: /mnt/backups/office4/state/last-backup.json`, `max_age_seconds: 100800`, `timeout_seconds: 5`, and `key_ledger` as above, with `reconciliation_harness: tests/office4/backup/test_ledger_reconciliation.py`.

## Entity: access account (office2)

`office4-backup`:
- system user, `nologin` shell, home `/home/office4-backup` (holds `.ssh/authorized_keys`, outside the jail);
- no supplementary groups;
- not in the Tailscale SSH ACL.

Jail layout:

| Path | Owner and mode |
|---|---|
| `/mnt/backups` | `root:secondbrain 0750` |
| `/mnt/backups/office4` | `root:root 0755` (chroot) |
| `/mnt/backups/office4/repo` | `office4-backup:office4-backup 0700` |
| `/mnt/backups/office4/state` | `office4-backup:claude 2750` |

## Entity: office4 SSH client stanza

```
Host office2-backup
  HostName 192.168.1.158
  User office4-backup
  IdentityFile ~/.ssh/office4_backup_ed25519
  IdentitiesOnly yes
  BatchMode yes
  StrictHostKeyChecking yes
  ConnectTimeout 20
  ServerAliveInterval 30
  ServerAliveCountMax 4
Host *
```

Rev 3 (2026-12-02): the stanza is placed first in `~/.ssh/config` (OpenSSH takes the first value), and the marked block ends with `Host *`, so the user's existing global directives and any `Include` keep applying to every other host.

The key has no passphrase, because the run is unattended (NFR-005). Its private half lives only on office4, mode 0600, and its only power is the jail. `office2-backup` keeps the alias distinct from the agent aliases.

## State transitions: a nightly run

```
start → preflight (password readable? sftp reachable? repo opens?) ──fail──▶ record(127s, failure_reason) → upload → exit≠0
      → unlock stale locks → backup ──rc∉{0,3}──▶ record(backup_failed) → upload → exit≠0
      → forget --group-by host --prune (keep 7/4/6/1)
      → if weekly: check
      → measure (snapshot_count, files_processed, roots, df) → record → upload → exit 0
```
