# Contract: office4 backup producer, observer and access

**Rev 2, 2026-12-02**, after the post-plan review: Codex gpt-6.1-sol (C1–C10) and paula-patterns on Claude Fable 5.2 (P1–P10). Rev 1 is in git history. Authoritative alongside `data-model.md` rev 2. The change log is at the end.

## 1. Producer (`scripts/office4/backup/office4-backup.sh`)

**Invocation**: `office4-backup.service` (`Type=oneshot`, `TimeoutStartSec=3h`, `Restart=on-failure`, `RestartSec=15min`, `StartLimitBurst=3` within `StartLimitIntervalSec=6h`) runs it as kgale with:
- `Environment=HOME=/home/kgale`;
- `RESTIC_REPOSITORY=sftp:office2-backup:/repo`;
- `RESTIC_PASSWORD_FILE=/etc/restic/office4-password`;
- `OFFICE4_BACKUP_STATE_DIR=%h/.local/state/office4-backup`.

Every path is overridable by an environment variable for the test harness. The timer runs nightly with `Persistent=true` and `RandomizedDelaySec=10min`.

**Must**:
- **P1.** Install `trap write_and_upload_record EXIT` before any step that can fail. All exit codes start at the integer `127`.
- **P2.** Back up `/home/kgale` with `--host Office4 --exclude-file excludes.txt --one-file-system --exclude-caches --json`. The host is **pinned** (C8; the interim snapshot's host is verified `Office4`). Never back up the repository path or the password path; a test asserts both lie outside the source root.
- **P3.** Take the snapshot id, file count and time from **this run's** `backup --json` summary message. Never select "latest" from `snapshots`, which returns one entry per host+paths group, so `.[0]` can be the interim snapshot (P1). `snapshot_count` is the number of snapshots for host `Office4`, counted across all path groups.
- **P4.** Timestamps are converted to **true UTC** (`date -u -d <restic time> +%Y-%m-%dT%H:%M:%SZ`), never by appending `Z` (C5, P1). Fixtures cover `-05:00` and `-04:00` offsets.
- **P5.** Run `restic unlock` (stale locks only) before the backup. Never `--remove-all`.
- **P6.** Run `forget --host Office4 --group-by host --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --keep-yearly 1 --prune`.
- **P7. Integrity (C3, C6).**
  - Run `restic check --read-data-subset=<n>/8`, where `n` is `(ISO week number mod 8) + 1`. Every data pack is therefore read once every 8 weeks.
  - When it runs: on Sunday; or when the carried `last_integrity_check_utc` is absent, invalid or older than 7 days; or when the previous record's `integrity_check_passed` was `false` (retry after failure).
  - **A failure is sticky.** `integrity_check_passed` carries forward as `false` from the previous record until a check passes. It is `null` only when no check has ever been recorded and none ran.
- **P8.** Measure `repo_fs_free_bytes` through `sftp -b` with `df` (statvfs) and `repo_size_bytes` through restic `stats --mode raw-data`. A failed measurement is `null`.
- **P9.** Never print the password, key material or environment.
- **P10.** Exit 0 only when the backup produced a snapshot (rc 0 or 3) and prune rc is 0. Otherwise exit non-zero.

**Must not**:
- write anywhere on office2 except `/repo` and `/state`;
- call the alert bus.

## 2. Upload (C4, C7, P3)

`sftp -b` against `office2-backup`, after the local atomic write:
```
put <local record> /state/last-backup.json.tmp
chmod 640 /state/last-backup.json.tmp
rename /state/last-backup.json.tmp /state/last-backup.json
```
- `rename` must replace an existing target atomically (OpenSSH `posix-rename@openssh.com`, used by `sftp`'s `rename` when the server offers it). **No `rm` + `rename` fallback.** If atomic replacement is unavailable, the upload fails and `upload_ok: false`.
- A test proves a second upload replaces the first.
- The producer uploads a record on **every** exit where the connection works, including early failures with 127 sentinels. A failed backup with a reachable office2 therefore reads **unhealthy** on the next canary tick.
- **Known, bounded delay (C7):** when office2 itself is unreachable, nothing new can arrive. The observed record stays at the last good run and goes stale at 28 hours after that run's snapshot. A test drives a previously healthy record across the 28-hour line and asserts unhealthy.

## 3. Observer (office2 felix-canary)

- **Inventory entry:** `type: systemd_user_timer` (exact enum spelling; C2, P8), `host: office4`, `observed_on: office2`. It is merged at `status: planned` (not alert-eligible, `scripts/canary/registry.py` `ALERT_ELIGIBLE_STATUSES`), and flipped to `active` only after the first healthy upload (P4).
- A test asserts that `load_targets` yields the target with `pointer_path` and ledger once it is active, and none while it is planned.
- **Outcome class per case (P7):**

  | Case | Outcome | Paging |
  |---|---|---|
  | Any adjudicated predicate fails, or the anchor is stale beyond 28 hours | `unhealthy` | ERROR, on the next tick |
  | Record missing, unreadable (permissions) or malformed JSON | `unknown` | recorded; WARN after the canary's 6-hour persistence window |
  | `snapshot_count: null` (`unmeasured_is_unknown`) | `unknown` | WARN after the window |

  The `chmod 640` step and the verifier's read-as-`claude` check make the unreadable case a setup failure that is caught before activation.
- `repo_fs_free_bytes: null` is **unhealthy** (no `unmeasured_is_unknown`; P10). This is deliberate: an unmeasurable drive means office2 is unreachable at that moment.
- **No `suppress_until_utc`** (P10). Activation happens after the first scheduled upload, when the count is already 2 (interim plus first). A blind window would only hide a real wipe. Recorded against the key-ledger contract line 131, which anticipated a brand-new repository; this one is not new.

## 4. Access (Tier 0; Kent runs `setup-office4-backup-account.sh` as office2-kgale)

**Delivery (P4):** the script is committed to `main` in the merge. Kent fetches it with `git -C ~/repos/kg-automation pull` on office2 as kgale, or copies it from office4 with `scp`. The runbook gives both. The script refuses to run unless `/mnt/backups` is a mountpoint.

The sshd drop-in `/etc/ssh/sshd_config.d/20-office4-backup.conf`:
```
Match User office4-backup
    ChrootDirectory /mnt/backups/office4
    ForceCommand internal-sftp -u 0027
    AuthenticationMethods publickey
    PasswordAuthentication no
    PermitTTY no
    AllowTcpForwarding no
    AllowStreamLocalForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTunnel no
```

Activation (C1, P9):
1. `sshd -t`.
2. `sshd -T -C user=office4-backup,host=office4,addr=192.168.1.97` shows `chrootdirectory /mnt/backups/office4` and `forcecommand internal-sftp -u 0027`.
3. `systemctl reload ssh` if `ssh.service` is active (it is today, socket-started); otherwise nothing, because a socket-activated per-connection sshd reads the config fresh.

The script then moves `/mnt/backups/office4-restic` to `/mnt/backups/office4/repo`, only if the destination is absent, and `chown -R office4-backup:office4-backup`.

**Host key (C1):** office4's `known_hosts` already holds `192.168.1.158`. The install step checks that its ed25519 fingerprint equals the one office2 reports over the tailnet (`ssh office2-claude ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`) before setting `StrictHostKeyChecking yes`.

**Verify** (`verify-office4-backup-access.sh`, run from office4 **after** the client stanza is installed; SC-004):
1. `sftp` `ls /` lists exactly `repo` and `state`.
2. `ssh office2-backup true` executes no command.
3. `ssh -tt office2-backup` gives no shell.
4. `cd /..` stays inside the jail.
5. `ls /mnt` fails.
6. A port forward is refused.
7. An uploaded test file in `/state` is `0640` and readable as `claude` (`ssh office2-claude cat …`), then removed.
8. `claude` can still write inside `/mnt/backups/restic-repo`: `ssh office2-claude test -w /mnt/backups/restic-repo`.

## 5. Security-monitor interaction (P6)

`scripts/office2/security-monitor/audit.sh` fingerprints none of `/etc/ssh/sshd_config.d`, `/etc/passwd` or the groups. Its `ssh-keys` loop cannot read `/home/office4-backup/.ssh` (`0750` home), and port 22 and enabled services are unchanged. Kent's change therefore raises **no drift**, and **no baseline reset** is needed or allowed. The merge records `Rebaseline: not required — no baseline covers the sshd drop-in, the new account or its key`. That nothing monitors the drop-in or the key is recorded as a gap in `security-posture.md`.

## 6. Repository tests (P2)

`tests/deploy/test_audited_surface_unit_coverage.py` default-denies tracked `.service` and `.timer` files. The office4 units get a new, truthful exemption class `non_office2_units` (path plus reason citing ADR-0008) in the audited-surfaces registry, read by `_exempt()`. They are **not** added to an office2 surface pattern, and **not** listed as `system_scope_units`.


## Rev 3 (2026-12-02, post-merge): Codex post-merge review, findings F1–F7

Added after consolidation. Rev 2 text above is kept for history; where they conflict, this section wins.

- **F1:** office4's `restic_exit_code` good-set is `[0]`, not `[0, 3]`. Exit 3 means some source files could not be read, so the snapshot is incomplete. On 2026-12-02 the lead measured 0 unreadable files or directories in office4's backup set; all 347 `! -readable` hits are dangling symlinks, which restic stores without reading. On exit 3 the producer still keeps the snapshot and prunes, records `failure_reason=backup_incomplete`, and exits 1. A new diagnostic_only key, `unreadable_count`, brings the record to 18 keys. office2's ledger is unchanged.
- **F2:** the setup script writes `authorized_keys` last, after the sshd checks. It restores a previous drop-in on failure.
- **F3:** a retry after a failed integrity check runs a full `restic check --read-data`, never a rotating subset (amends §1 P7).
- **F4:** tests no longer pin the real inventory to `planned`.
- **F5:** the installer puts the client stanza first in `~/.ssh/config` and verifies the effective values with `ssh -G`.
- **F6:** verifier check 6 requires `administratively prohibited`; check 2 also probes the unjailed path.
- **F7:** activation requires an observed `snapshot_count` of at least 2.

## Change log (rev 1 → rev 2)

| Finding | Change |
|---|---|
| C1 | Activation steps; verify after the client stanza; host-key check |
| C2, P8 | `systemd_user_timer`; `load_targets` test |
| C3 | Sticky integrity failure; retry after failure; initial check |
| C4, P3 | `chmod 640` before rename; read-as-`claude` verify |
| C5, P1 | True-UTC conversion; offset fixtures |
| C6 | `--read-data-subset` rotation, 8-week full coverage |
| C7 | Atomic-only rename; bounded-delay test; upload on every reachable exit |
| C8 | `--host Office4` pinned |
| C9, P4, P5 | Planned→active activation; verification manifest (plan rev 2); spec rev 3 |
| C10 | Spec rev 3 supersedes the `/mnt/backups` assumption; verify item 8 |
| P1 | Snapshot facts from this run's `backup --json` |
| P2 | `non_office2_units` exemption class |
| P6 | No baseline reset; gap recorded |
| P7 | Outcome-class table |
| P9 | Unit timeouts, bounded restart; client timeouts |
| P10 | `repo_fs_free_bytes` null is unhealthy by design; no suppress window |
