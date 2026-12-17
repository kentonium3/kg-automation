---
id: restic-backup-ops
doc_type: runbook
title: Restic Backup Operations
status: approved
level: 2
owners: [kent]
audience: agents_and_humans
last_validated: '2026-12-17'
updated_by: '#1242 (backup-drive boot quirk and rung-0 release) + #1181 (backup drive boot recovery; real-mount check) + backup-failure-cause-in-alert-01M502K3 (#1067) + canary-deadman-backup-coverage-01M4XVY3 (#1063) + pointer-key-ledger-01M189P6 (#934) + #511'
---

# Restic Backup Operations

The nightly backup for office2. Runs as a plain cron job under the `claude`
user with `NOPASSWD sudo` for one specific script — there is no systemd
unit or timer, so `systemctl status` will not find it.

> **Current state (2026-12-07).** #1181 changed the repo `backup.sh`'s mount
> check to require a real ext4 mount (needed once `/mnt/backups` becomes an
> automount). Until Kent runs the #1181 setup script, which installs it,
> `backup-script-drift` reports `drift`; that is expected. Before this, the
> deployed copy matched the #1067 producer (`schema_version: 2`, fifteen keys
> including `failure_reason`), installed 2026-10-15 at 17:07Z from `ca5451e2`.

## Where things live

| Resource | Path / Value |
|---|---|
| Script (canonical source) | [`scripts/office2/restic-backup.sh`](../../scripts/office2/restic-backup.sh) |
| Script (deployed) | `/data/services/backup/scripts/backup.sh` on office2 |
| Restic repo | `/mnt/backups/restic-repo` on office2 (2.7 TB drive at `/mnt/backups`) |
| Password file | `/etc/restic/password` (root-owned 0600; moved out of `/home/claude/.config/restic/` by #888 because the key lived inside the tree it protects) |
| Daily logs | `/data/services/backup/logs/backup-YYYY-MM-DD.log` |
| Health pointer | `/data/services/backup/state/last-backup.json` |
| Cron entry | `claude`'s crontab on office2, `0 4 * * *` (04:00 UTC daily) via `sudo /data/services/backup/scripts/backup.sh` |
| Sudoers grant | `claude ALL=(root) NOPASSWD: /data/services/backup/scripts/backup.sh` |

## Verifying backup currency (the load-bearing check)

The pre-flight check that Tier 2 changes depend on. Fast (sub-second),
no restic creds needed at check time, no read load on the repo:

```bash
ssh office2-claude 'jq -er '"'"'
  if .snapshot_timestamp_utc == null then "FAIL: no snapshot recorded" else
    (now - (.snapshot_timestamp_utc | fromdateiso8601)) as $age_sec |
    if ($age_sec > 100800) then "FAIL: stale (\($age_sec / 3600 | floor) hours old)"
    elif (.restic_exit_code != 0 and .restic_exit_code != 3) then "FAIL: restic exit \(.restic_exit_code)"
    elif (has("prune_exit_code") and .prune_exit_code != 0) then "FAIL: prune exit \(.prune_exit_code)"
    else "OK (\($age_sec / 3600 | floor) hours since snapshot)"
    end
  end'"'"' /data/services/backup/state/last-backup.json'
```

Returns one line on stdout and exit 0 (`OK …`) or exit 1 (`FAIL: …`).

The `prune_exit_code` clause is guarded with `has(...)` so a pointer written
before #902 — which carries no such field — still evaluates. Note the good-set
is `0` alone, deliberately narrower than the backup's `{0, 3}`: a `restic backup`
exiting 3 completed with warnings but still produced a snapshot, whereas
`restic forget` exiting 3 means snapshots could not be removed, which is not a
successful retention pass. `127` is the script's "never attempted" sentinel.

Freshness budget: 28 hours = 24 h cadence + 4 h slack for a slow run.
Restic exit codes 0 (success) and 3 (success with permission-denied
warnings) both pass.

## Health-pointer schema (#511, schema v2 as of pointer-key-ledger-01M189P6/#934)

The pointer at `/data/services/backup/state/last-backup.json` is written
atomically (`.tmp` + `mv`) by `backup.sh` on every exit — success OR
failure — so a stale pointer means the cron has not fired, or the run was
killed by SIGKILL (for example the OOM killer) or host loss, which runs no
exit handler and leaves the previous run's pointer in place.

**Fifteen keys, `schema_version: 2`.** The four rows marked **new** below
were added by mission `pointer-key-ledger-01M189P6` (#934); `failure_reason`
was added by `backup-failure-cause-in-alert-01M502K3` (#1067) without a schema
bump, because it is diagnostic only. Which keys
*decide health* and which are recorded for diagnosis only is no longer
prose here — it is the machine-readable declaration at
`health_check.key_ledger` on the `restic-backup` entry in
`docs/design/architecture/data/service-inventory.json`, described in full in
[Key ledger: what decides health](#key-ledger-what-decides-health) below.
This table is the schema/source reference; treat the ledger as authoritative
for adjudication.

| Field | Source | Notes |
|---|---|---|
| `schema_version` | constant `2` | Adjudicated (`good_values: [2]`, C-008). A future bump forces a deliberate ledger review instead of passing silently. |
| `snapshot_timestamp_utc` | `restic snapshots --latest 1 --json` after the run | Authoritative. `null` when the snapshot query failed (repo broken). This is the ledger's freshness **anchor** — the key that decides component staleness. |
| `snapshot_id` | same query | `null` on failure. Diagnostic only — identifier for investigation, carries no health meaning. |
| `restic_exit_code` | the `restic backup` step's `$?` | NOT the script's overall exit. `127` = "never reached the backup step" (pre-check failed). Good set `{0, 3}`. |
| `prune_exit_code` | the `restic forget --prune` step's `$?` (#902) | Good set `{0}` ONLY. `127` = "never reached the prune step". Before #902 this was logged as a WARNING and discarded, so a stale lock blocked retention for ten hours while every health surface correctly reported the *backup* healthy. |
| `script_finished_at_utc` | `date -u` at script-end | Diagnostic only. Separate cron-finished witness so "did the cron fire" stays distinct from "did restic succeed" — deliberately **not** a freshness fallback: it was one, and a run producing no snapshot once read fresh through it (#902/FR-009). |
| `repo_size_bytes` | `du -sb /mnt/backups/restic-repo` | Diagnostic only. Trend data with the daily logs — measures the repository, not the filesystem that fills; `repo_fs_free_bytes` below is the capacity signal. |
| `snapshot_count` | `restic snapshots --json` length | After prune. Minimum 2 (a single snapshot means a wiped-and-recreated repository, US6). `null` (query failed) reads **unknown**, not unhealthy — `unmeasured_is_unknown`. |
| `integrity_check_run` | bool — true on Sundays | Diagnostic only. Whether the weekly check *executed today* — recency is adjudicated via `last_integrity_check_utc`, not this field; see below. |
| `integrity_check_passed` | bool or `null` | `null` on non-Sunday runs (good) or a run that never reaches the check. `false` (a real corrupt-repository verdict) is unhealthy — FR-001. |
| `last_integrity_check_utc` **(new)** | UTC instant of the last **passing** weekly `restic check`, carried forward from the prior pointer when today's run doesn't reach or doesn't pass the Sunday check | Adjudicated, freshness, bound 777600 s (9 days: tolerates one late/skipped Sunday, not two). See [why this key exists](#last_integrity_check_utc-vs-integrity_check_run) below — it is easy to mistake for redundant with `integrity_check_run` and it is not. |
| `files_processed` **(new)** | `.total_file_count` from `restic stats --mode files-by-contents latest --json` | Adjudicated, minimum 1. Distinguishes a real capture from an empty one — a source-path typo or an over-broad exclude can exit 0 with a fresh snapshot and capture nothing (US4). |
| `source_roots_present` **(new)** | whether every path in `SOURCE_ROOTS` appears in the latest snapshot's `paths` | Adjudicated, `good_values: [true]`. A partial capture — one configured root silently missing — is not mistaken for a complete one. `good_values` carries no `unmeasured_is_unknown` modifier (only `minimum` predicates may), so a producer-emitted `null` here (evaluation genuinely could not run) is **unhealthy**, not unknown — a narrower guarantee than `snapshot_count`'s, worth knowing before assuming the two behave alike. |
| `repo_fs_free_bytes` **(new)** | `df -B1 --output=avail` on the filesystem backing `RESTIC_REPOSITORY` | Adjudicated, minimum 53687091200 (50 GiB). The approach to a full volume is visible before the backup starts failing outright (US5). |
| `failure_reason` (#1067) | a fixed code set by the script on the way out; see [Failure cause in alerts](#failure-cause-in-alerts-failure_reason-1067) | Diagnostic only, never decides health. `null` when the run completed (even if the prune or integrity check failed); otherwise `backup_mount_missing`, `repo_inaccessible`, `backup_failed` or `unclassified`. The ledger's `cause` member turns the code into the words on the alert. |

## Key ledger: what decides health

`restic-backup` is the first (and, until #913/office4 adopts its own, only)
producer whose emitted keys are governed by a **key ledger** — a
per-component declaration, at
`health_check.key_ledger` on the `restic-backup` entry in
`docs/design/architecture/data/service-inventory.json`, of what every
emitted key means for health. Full predicate semantics are the contract:
[`kitty-specs/pointer-key-ledger-01M189P6/contracts/key-ledger.md`](../../kitty-specs/pointer-key-ledger-01M189P6/contracts/key-ledger.md).

The ledger has two categories, and every key the producer emits is in
exactly one:

- **`adjudicated`** — a key with an explicit predicate (`good_values`,
  `minimum`, or `freshness`, plus optional modifiers). A value outside the
  predicate makes the component unhealthy; a key **absent** from the
  document is unhealthy too, regardless of predicate — the producer that
  stops emitting a health-bearing key cannot pass unnoticed (FR-007).
- **`diagnostic_only`** — a key deliberately excluded from deciding
  *canary* health, with a written, non-empty reason. "Diagnostic" does not
  mean "unused by anything": a second reader, the Tier-2 deploy pre-flight
  gate (`scripts/deploy/lib/snapshot.py`), reads the same document with its
  own independent rules, and a key marked diagnostic here may still be
  load-bearing there.

**How a key gets placed.** The generative rule this mechanism enforces:
*every key the producer actually emits is either adjudicated with a stated
good-set, or declared diagnostic-only with a stated reason — a test executes
the producer, enumerates the keys it actually wrote, and fails, naming the
key, if any key is in neither list.* That test is
`tests/office2/restic_backup/test_ledger_reconciliation.py` (the
`reconciliation_harness` the ledger itself names); it also fails if the
ledger is deleted wholesale, or if the reconciled component selection is
empty. So a new key added to the producer without a corresponding ledger
entry is not a documentation debt — it is a red test.

**What this buys, and what it does not.** It makes *silent* inertness
impossible: a new key cannot be ignored by default, because the suite goes
red until someone places it. It does **not** remove the reviewer from the
loop — `diagnostic_only` remains a legitimate escape hatch, and a good-set
spanning the whole value domain adjudicates nothing. What changes is that an
inert key stops being the default and becomes a line in a diff, with a
written reason attached. Read this runbook's earlier schema table, or any
future one, with that distinction in mind: **the ledger cannot make a
reviewer's oversight impossible, only silence.**

### `last_integrity_check_utc` vs `integrity_check_run`

The least obvious of the four new keys, and the one most likely to be
mistaken for redundant with the pre-existing `integrity_check_run`:

- `integrity_check_run` (diagnostic only) answers **"did the weekly check
  execute today?"** — true only on the Sundays it ran, false every other
  day by design. A truthiness read on this field alone would cry wolf six
  days in seven.
- `last_integrity_check_utc` (adjudicated, freshness, 9-day bound) answers a
  different question: **"how long has it been since the check last
  *passed*?"** It is carried forward from the previous pointer whenever
  today's run doesn't reach or doesn't pass the Sunday check — because every
  backup failure path in the producer exits *before* the weekly check runs,
  a run of bad Sundays would otherwise reset a same-shaped field to `null`
  every week instead of accumulating the gap. That accumulation is exactly
  what closes US2/FR-012: a verification that has **silently stopped
  running** (not "didn't run today", but "hasn't passed in weeks") is
  invisible to `integrity_check_run` and visible to this key alone.

### The ledger binds the repo copy, not the deployed producer

**This is the caveat that bounds the whole mechanism's guarantee, and it is
stated here prominently on purpose.**

The key ledger, its reconciliation test, and the evaluator that adjudicates
health are all enforced against the **repository's** copy of
`scripts/office2/restic-backup.sh`. The **live** producer executing nightly
on office2 is a separate, independently-installed file:
`/data/services/backup/scripts/backup.sh`, `deployed_by: manual`, owned
`root:root`. These two files are reconciled by exactly one thing: a daily,
**observe-only** comparator, `backup-script-drift` (#903) — and observe-only
is deliberate, not a gap to be closed later: automating the install would
make `/data/services/backup/scripts/` writable by the `claude` deploy
account, which reopens the #899 privilege escalation this component exists
to avoid. `backup-script-drift` can report divergence; it can never
converge the two files.

**So: everything the ledger guarantees about live backup health is void
while `backup-script-drift` reports the two copies have diverged.** A
reader who does not know this will over-trust the mechanism — the ledger
adjudicates a document schema, not the process that writes it on office2
tonight. Check the current verdict before relying on the ledger for
anything live:

```bash
ssh office2-claude 'cat /data/services/backup/drift/script-drift-last-tick.json'
```

| `verdict` | meaning |
|---|---|
| `match` | the deployed script is the repo script — the ledger's guarantee holds for the live producer too |
| `drift` | they differ — the ledger's guarantee is **void** for whatever is actually running until this is resolved |
| `inconclusive` | the comparator could not read one side — treat identically to `drift`, never as agreement |

### What this does not cover

- **The canary's liveness is now watched independently (closed by #1063).**
  This was recorded here as open risk R-001, and it is exactly what happened:
  from 2026-09-27 to 2026-10-14 the canary was dark (#1062) and every backup
  failed with no alert. `felix-health-check` (an independent calendar timer)
  now evaluates both `felix-canary`'s tick and this `restic-backup` ledger
  twice a day through the canary's own evaluator. See
  [What tells you backups stopped](#what-tells-you-backups-stopped).
- **Sixteen other pointer-emitting components have no ledger.** This
  mechanism covers `restic-backup` (and its sibling retention keys) only.
  The adoption path for the rest is tracked as
  [#937](https://github.com/kentonium3/kg-automation/issues/937); absence
  of a ledger on a component means "not yet adopted," never "no keys."

## Operational tasks

### Trigger a backup manually

```bash
ssh office2-claude 'sudo /data/services/backup/scripts/backup.sh'
```

The NOPASSWD sudoers entry allows this without a password prompt. The
run writes to today's log file at `/data/services/backup/logs/` and
refreshes the pointer.

### Inspect the most recent run

```bash
ssh office2-claude 'cat /data/services/backup/state/last-backup.json | jq .'
ssh office2-claude 'tail -20 /data/services/backup/logs/backup-$(date -u +%Y-%m-%d).log'
```

### List snapshots (requires sudo via kgale)

The repo files are `root:root` mode 400, so `claude` cannot run
`restic snapshots` directly. From your laptop:

```bash
ssh office2-kgale 'sudo RESTIC_REPOSITORY=/mnt/backups/restic-repo \
  RESTIC_PASSWORD_FILE=/etc/restic/password \
  restic snapshots --latest 5'
```

### Backup drive missing (`/mnt/backups not mounted`)

**Symptom:** the backup log shows `ERROR: /mnt/backups not mounted. Backup
drive missing?` and the pointer has `restic_exit_code: 127` with a null
`snapshot_timestamp_utc` and `failure_reason: "backup_mount_missing"`; the
alert says "backup drive /mnt/backups is not mounted". Seen for 17 days after
the 2026-09-27 reboot (#1064), and again after a reboot investigated in #1181.

**How it is mounted now (#1181).** The fstab line is
`LABEL=backups /mnt/backups ext4 defaults,nofail,x-systemd.automount,x-systemd.device-timeout=10s 0 2`.
An autofs trigger sits on `/mnt/backups` whether or not the drive is there, so
`mountpoint /mnt/backups` says yes even when the drive is absent. The test that
counts is a **real ext4 mount**:

```bash
ssh office2-claude 'stat /mnt/backups/. >/dev/null; findmnt -n -t ext4 --mountpoint /mnt/backups'
```

Empty output means the drive is not mounted. `backup.sh` makes the same check.

**What usually happened.** After some boots the drive attaches at **0 bytes**:
its USB-SATA bridge wedges (TEST UNIT READY returns `HARDWARE ERROR 44h/81h`),
the kernel never spins the disk up, and `sdX` appears empty. Only removing
power resets the bridge, and office2's xHCI cannot switch port power. The
**`backup-drive-recover`** job (system timer: 5 min after systemd starts, and
03:45 daily) tries software resets first. It is a best-effort mitigation: its
rungs may not cure the wedge. Since #1242 it also releases the drive from the
boot-time usb-storage quirk (rung 0; see [Backup-drive boot quirk](#backup-drive-boot-quirk-1242)).

Work through these in order:

1. **Read the recovery job's verdict.** It is world-readable:
   ```bash
   ssh office2-claude 'jq . /var/lib/backup-drive-recover/last.json'
   ssh office2-claude 'journalctl -u backup-drive-recover.service -b --no-pager | tail -60'
   ```
   `boot_id` tells you whether the record is from this boot
   (`cat /proc/sys/kernel/random/boot_id`).

   | `outcome` | Meaning | Next |
   |---|---|---|
   | `already_mounted`, `mounted_no_reset` | the drive was (or got) mounted without a reset | Nothing; if a backup failed earlier, [trigger one](#trigger-a-backup-manually). |
   | `recovered_rung_A`, `recovered_rung_B` | a software reset brought it back and it is mounted. `usb2_fallback: true` means it came back at 480M | Do step 4 (health), then trigger a backup. On a USB2 fallback, replug it into the SuperSpeed port when convenient. |
   | `needs_physical_replug` | both rungs failed | Step 3. The `evidence` array shows size, SCSI state and error counters before and after each rung; keep it for #1181. |
   | `drive_absent` | no USB `1058:2625` device at all | Cable or power; step 3. |
   | `mount_failed` | the label is present but mounting failed | A filesystem problem, which a reset cannot fix: step 4, starting with fsck. |
   | `in_use`, `not_wedged`, `ambiguous`, `mounts_unreadable` | a guard refused a reset (`not_wedged`: it reports capacity, but has no `backups` label). The guards run again immediately before every disruptive step, so this can also come after rung A; the guard then prevented further resets | Read the journal lines before the outcome, then go to step 2. |
   | `port_mismatch`, `quiesce_timeout`, `deadline` | the ports could not be derived from sysfs, there was no positive evidence that the disk was idle (no registered `sdX`, I/O in flight, or SCSI error handling running), or the 25 min budget left no room for the next rung. Each can come before any reset or after rung A; either way the guard prevented further resets | Journal, then step 2. |
   | `interrupted` | the job was stopped (for example by `systemctl stop`) and put back every USB attribute it had changed | Journal, then step 2. |
   | `restore_failed` | the job could not put back a USB attribute it had changed; the `evidence` names it | Check that attribute in sysfs (`authorized` should read `1`, each port's `disable` should read `0`), then step 3. |
   | `error` | the job stopped unexpectedly | Journal, then step 2. |
   | `release_deferred_not_ready` | the boot quirk (#1242) is still holding the drive and startup had not finished within 20 min (`multi-user.target` not active, or another systemd job still queued), so rung 0 touched nothing | The next run (03:45) retries. See [Backup-drive boot quirk](#backup-drive-boot-quirk-1242). |
   | `release_failed` | rung 0 could not clear the quirk (write failed or read back differently) or could not write `drivers_probe`; no rung ran | Read the `evidence` array and the `release` object, then the [which-layer table](#which-layer-failed). |

   The `release` object (#1242) is in every `last.json`: `outcome` is one of
   `held_released`, `already_released`, `release_deferred_not_ready`,
   `release_failed`, `drive_absent`, `ambiguous`; with `quirks_before`/`quirks_after`,
   `quirk_cleared`, `interfaces_probed`, `sd_registered`, `multi_user_active`, `other_jobs`, `docker_active`,
   `tailscaled_active` and `uptime_seconds`.

   To run it again by hand (as `office2-kgale`):
   `sudo systemctl start backup-drive-recover.service`. It does nothing when
   the drive is mounted.
2. **Find the drive by model, not by `sdX`.** The kernel name drifts, and the
   internal card reader's empty slots also appear as 0-byte `sdX` devices.
   ```bash
   ssh office2-claude 'lsblk -d -o NAME,SIZE,TRAN,MODEL | grep -i -E "easystore|WD10SDRW"'
   ```
   A real size (931.5G) means the drive is fine and only needs mounting (step 5).
   **0B** is the wedge. In sysfs, `ioerr_cnt` ≈ `iodone_cnt` confirms every I/O
   is failing.
3. **Physical replug (the manual fallback).** Unplugging is safe while it is
   unmounted. It belongs on the rear SuperSpeed port (`lsusb -t` shows `5000M`;
   it was on bus 4 port 3). Messages like `failed to bind enclosure -19` and
   `Failed to get diagnostic page 0x1` on the console are harmless WD enclosure
   noise. The lasting fix is a powered USB3 hub with per-port power switching,
   so software can cycle VBUS (follow-up to #1181).
4. **Before trusting it after a replug or a recovery, check health** (as
   `office2-kgale`):
   ```bash
   sudo smartctl -a -d sat /dev/sdX
   ```
   fsck needs the filesystem unmounted, and nothing must remount it under
   the check. Stop the consumers first (no backup running:
   `pgrep -f backup.sh` prints nothing, and nothing else holds a file open:
   `sudo fuser -vm /mnt/backups` lists no process), then
   stop the recovery job (its timer, and the service in case a run is in
   progress: it puts back any USB attribute it changed), stop the automount
   and unmount, and only then check read-only:
   ```bash
   sudo systemctl stop backup-drive-recover.timer backup-drive-recover.service
   systemctl is-active backup-drive-recover.service   # inactive or failed
   sudo systemctl stop mnt-backups.automount mnt-backups.mount
   findmnt /mnt/backups        # must print nothing
   sudo fsck.ext4 -n /dev/sdX1
   sudo systemctl start mnt-backups.automount backup-drive-recover.timer
   ```
   Require SMART PASSED with 0 reallocated, pending and uncorrectable sectors
   and a spin-retry count of 0, plus a clean fsck. `smart_health` in
   `last.json` is only `smartctl -H`; it does not replace this. If it still
   shows 0B on another machine, the drive or its adapter has failed: start a
   fresh repository on a replacement rather than waiting.
5. **Mount, back up, verify** (as `office2-kgale`):
   ```bash
   sudo systemctl start mnt-backups.mount
   sudo /data/services/backup/scripts/backup.sh
   sudo restic -r /mnt/backups/restic-repo --password-file /etc/restic/password check
   ```
   The weekly integrity check only runs on Sundays, so run `restic check`
   explicitly after any unclean disconnect.

   ⚠️ A manual `restic check` does **not** update `last_integrity_check_utc`:
   only `backup.sh`'s Sunday block writes it. If the outage spanned Sundays,
   the ledger keeps reporting `restic-backup` **failed** on that key (9-day
   bound) until the next Sunday 04:00 run, even though the snapshot is fresh.
   That is expected; it clears on its own. (Seen 2026-10-14 → 10-18.)

#### Installing or removing the recovery job (Tier 0, Kent)

`scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh` installs
the runtime script (a root-owned copy at `/usr/local/sbin/backup-drive-recover`),
the two system units, `/var/lib/backup-drive-recover/`, the #1181 `backup.sh`
(only if the live copy is exactly the pre-#1181 version), and the fstab line;
it then always runs `daemon-reload`, checks that `mnt-backups.automount` was
generated, and runs `systemctl enable --now backup-drive-recover.timer`. Run it
from a clone only you can write, at the reviewed commit, never from
`/home/claude/kg-automation`. It refuses a checkout (or any directory above it)
owned by another account, world-writable, group-writable by anything but your
private group (one with no other members that is no other account's primary
group), or carrying an ACL for a named user or group. Without `getfacl` it
says it checked mode bits only.

```bash
sudo bash scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh --dry-run
sudo bash scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh
systemctl list-timers backup-drive-recover.timer
```

Run it with the drive mounted. `enable --now` starts the timer, and on a host
that has been up for more than 5 minutes the `OnStartupSec=5min` trigger has
already passed, so the service runs at once. With the drive mounted that run is
the `already_mounted` no-op; with it unmounted it would go straight to the reset
rungs. Setup also refuses if `usbreset`, `smartctl`, `lsusb`, `findmnt`,
`udevadm`, `timeout` or `update-grub` is missing (packages usbutils, smartmontools). It does
not start the automount over the live mount; that takes over at the next boot. It ends by printing the manual
security-baseline reset, since enabling a new system unit drifts
`enabled-services.txt` ([security-baseline-ops](<./security-baseline-ops.md>):
archive the baselines first). `--uninstall` always stops the recovery service
(a running oneshot shows as `activating`, so it does not ask first; the job
puts back any USB attribute it changed) and waits up to 60 s for it to be
`inactive` or `failed`, removing nothing if it is not, then
removes the units and script, puts the fstab line back and runs
`daemon-reload`. It leaves `backup.sh` as it is (its real-mount check is right
either way; `backup.sh.pre-1181` is kept) and keeps the status directory. An
active `mnt-backups.automount` stays active until the next reboot.
`/etc/fstab.pre-1181` is a fallback for a manual restore only.

### Backup-drive boot quirk (#1242)

**Why.** On 2026-12-17, after a full power-off, the drive wedged at enumeration
(`sd 7:0:0:0: [sdc] tag#0 timing out command, waited 180s`) and pid 1 sat in
`init_module_from_file` → `async_synchronize_full` for about 6 minutes until it
was unplugged: the boot never reached userspace. Every earlier layer acts after
userspace starts. The boot quirk keeps the drive out of the kernel boot; rung 0
of `backup-drive-recover` hands it back once the system is up. Design:
[backup-and-recovery](<../design/architecture/backup-and-recovery.md#the-backup-drive-at-boot-1181-1242>).

**What the installer adds** (the same `setup-backup-drive-recovery.sh`, as its
last step, after the recover script and units are in place):
`/etc/default/grub.d/99-backup-drive-boot-quirk.cfg` (first line is an ownership
marker; a file without it is refused), then `update-grub`, then a check that every
non-recovery `linux` line of `/boot/grub/grub.cfg` carries
`usb-storage.quirks=1058:2625:ui` and still carries the `nvidia-drm.*`
parameters it had. Failure or interruption restores the drop-in and `grub.cfg`
(snapshots: `grub.cfg.pre-1242`, `99-backup-drive-boot-quirk.cfg.pre-1242`) and
exits non-zero. It refuses if another usb-storage quirks option exists
(`/etc/modprobe.d`, `/etc/default/grub`, another drop-in) or the quirks string
would pass 128 bytes. Recovery-mode entries do not get the token.

**Preflight (Kent, before the real install).** Check what `update-grub` produced
last time and that the inputs the installer will trust are in order:

```bash
sudo grep -nE '^\s*linux' /boot/grub/grub.cfg
sudo ls -l /etc/default/grub /etc/default/grub.d/ /etc/grub.d/
```

Expected shape of the `grep`: for each installed kernel in the main section
(`### BEGIN /etc/grub.d/10_linux ###`), a normal line and a recovery line:

```text
NN:	linux	/boot/vmlinuz-6.8.0-155-generic root=UUID=... ro  nvidia-drm.modeset=1 nvidia-drm.fbdev=1
NN:	linux	/boot/vmlinuz-6.8.0-155-generic root=UUID=... ro recovery nomodeset ...
```

plus possibly memtest86+ lines (`linux /boot/memtest86+x64.efi`, and a serial
variant) and os-prober lines. Only the normal `vmlinuz-` lines of the main
section get the token and must keep `nvidia-drm.modeset=1 nvidia-drm.fbdev=1`;
the others are ignored by the check. If no normal line carries the two nvidia
parameters today, stop and tell the agent before installing. The files listed
by `ls -l` must be owned by root and not writable by group or others (the
installer refuses otherwise, naming the file or directory), and `update-grub` and
`grub-mkconfig` must be root-owned regular files too. None of these inputs may
be a symlink (the installer refuses one, since it cannot vouch for every hop of
the chain); office2 has none, and `ls -l` shows a `->` if one ever appears.

**Install (Kent, office2, from a fresh clone at the reviewed commit):**

```bash
sudo bash scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh --dry-run
sudo bash scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh
grep -c 'usb-storage.quirks=1058:2625:ui' /boot/grub/grub.cfg
```

`--dry-run` should end with `DRY-RUN complete: nothing was changed`, and its
step 10 should print the drop-in it would write (the marker comment, then the
`GRUB_CMDLINE_LINUX_DEFAULT=... usb-storage.quirks=1058:2625:ui` line) and one
line saying it would snapshot `grub.cfg`, run `update-grub` and verify. Nothing
under `/etc/default/grub.d` or `/boot/grub` may change (`ls -l` them before and
after if in doubt). The real run ends step 10 with `grub.cfg verified: every
non-recovery linux line carries usb-storage.quirks=1058:2625:ui and keeps
nvidia-drm.modeset=1 nvidia-drm.fbdev=1`; a rerun says `already current`.

The quirk is **not active until the next reboot**, and an already-bound drive
stays bound meanwhile. No baseline reset is needed for this part (no new unit;
the audit does not fingerprint GRUB or `/proc/cmdline`); the installer still
prints the baseline steps when it changes the timer or units, as before.

**Test reboot (do one deliberate reboot with the drive attached).** Agents cannot
read the kernel journal, so Kent runs the `journalctl` lines.

1. Before the reboot, record: `cat /proc/cmdline`,
   `cat /sys/module/usb_storage/parameters/quirks`, `lsusb -t`.
2. Reboot. After it comes back (the same commands again):
   ```bash
   cat /proc/cmdline                                     # carries usb-storage.quirks=1058:2625:ui
   cat /sys/module/usb_storage/parameters/quirks         # empty once rung 0 has released it
   lsusb -t                                              # the 5000M device: Driver=usb-storage
   systemd-analyze
   systemd-analyze blame | head -15
   sudo jq .release /var/lib/backup-drive-recover/last.json
   sudo jq '{outcome, boot_id}' /var/lib/backup-drive-recover/last.json
   cat /proc/sys/kernel/random/boot_id                   # must equal last.json's boot_id
   ```
3. Kernel log, on the monotonic clock (Kent runs it):
   ```bash
   sudo journalctl -k -b -o short-monotonic | grep -E 'usb-storage|1058:2625|device ignored|sd [0-9]+:0:0:0|sdc'
   sudo journalctl -u backup-drive-recover.service -b -o short-monotonic --no-pager | grep -E 'release:|drivers_probe'
   ```
   Expected: a `usb-storage ... device ignored` line **early** in the boot, and
   the `sd` attach lines only **after** the `release: held_released` line in the
   `backup-drive-recover.service` journal (rung 0 logs it immediately before its
   first `drivers_probe` write; compare the monotonic timestamps of the two
   `journalctl -o short-monotonic` listings, not the time the run finished).
4. Responsiveness while the drive attaches: time a harmless module load, for
   example `time sudo modprobe dummy && sudo modprobe -r dummy`; it should take
   well under a second.
5. The drive is really back: `findmnt -t ext4 /mnt/backups`,
   `sudo restic -r /mnt/backups/restic-repo --password-file /etc/restic/password snapshots | tail -3`,
   one manual backup (`sudo /data/services/backup/scripts/backup.sh`), and
   `sudo smartctl -H -d sat /dev/sdX`.

The 2026-12-17 boot is the negative control: no quirk, and the drive bound during
early boot. The intermittent wedge probably will not reproduce on the test
reboot, so this proves that the drive is kept out of the boot and comes back,
not that a real wedge is survived.

<a id="which-layer-failed"></a>

**Which layer failed?**

| Observation | Layer | What to do |
|---|---|---|
| `/proc/cmdline` lacks the token, or `grep -c ... /boot/grub/grub.cfg` is 0 | GRUB section (not installed, rolled back, or a different boot entry was chosen: recovery entries have no token) | Rerun the installer; read its output |
| Token present, no `device ignored` line, and the `sd` attach is in early boot | the quirk did not apply (module loaded with another parameter source, or the id differs: compare `lsusb`) | Keep the evidence; unplug for trips; file a follow-up |
| `device ignored` present, `release.outcome` `release_deferred_not_ready` | the readiness gate never saw startup finish in 20 min (`multi-user.target` inactive, or another job queued: see `other_jobs`) | `systemctl is-active multi-user.target`, `systemctl list-jobs`, `systemctl --failed`; the 03:45 run retries |
| `release.outcome` `release_failed` | rung 0 could not write or verify the quirks parameter, or `drivers_probe` | `evidence` array; `cat /sys/module/usb_storage/parameters/quirks` |
| `held_released`, `sd_registered: false`, outcome `quiesce_timeout` or `needs_physical_replug` | the drive did not come back after the release; the #1181 rungs ran | The earlier [recovery table](#backup-drive-missing-mntbackups-not-mounted); physical replug |
| `held_released`, then slow module loads or a stalled service for minutes | the residual risk: a wedged scan after the release (`async_synchronize_full`) | Wait for the SCSI timeouts; unplug if it persists |
| `already_released` and mounted, with the token in `/proc/cmdline` | rung 0 ran in an earlier boot step or the quirk was cleared by hand | Nothing |

**Rollback.** `sudo bash scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh --uninstall`
removes the GRUB drop-in first (`update-grub`, verify the token is gone from every
`linux` line, restoring the old state if that fails), then clears our entry from
the running quirks and re-probes the drive, then removes the rest as before:
a full uninstall removes the recover script too. **The running kernel keeps the
token on its command line until the next reboot**, so a `usb_storage` reload
before then would hold the drive again with nothing left to release it:
**reboot after an uninstall** (the uninstall prints this). A by-hand fallback if the installer cannot run: delete
`/etc/default/grub.d/99-backup-drive-boot-quirk.cfg`, run `sudo update-grub`,
and check `grep -c 'usb-storage.quirks=1058:2625:ui' /boot/grub/grub.cfg` prints 0.

**Away-period fallback (2026-12-19 to 2027-01-04).** If the test reboot does not
meet every item by the evening of 2026-12-18, unplug the drive for the trip: an
absent drive cannot wedge the boot, and the nightly backup records
`backup_mount_missing` until it is plugged back in. With the quirk installed
and no drive present, rung 0 still clears the quirk entry once startup has
finished (`release.outcome` `drive_absent`, `quirk_cleared: true`), so a drive
plugged in afterwards binds normally and the next recover run (or `sudo
systemctl start backup-drive-recover.service`) mounts it; check `last.json` as
above.

### What tells you backups stopped

Two independent watchers judge this pointer by the same declaration
(`health_check.key_ledger` above):

- **felix-canary**, every 15 minutes, through its dedup windows (first
  sighting pages; a persisting failure re-reminds).
- **felix-health-check**, at 11:00 and 23:00 UTC, as a `coverage:restic-backup`
  detail on its alert (#1063). It does not depend on the canary running, and
  it also reports when the canary itself has stopped ticking.

A missed 04:00 run is reported by the first health-check run after the
snapshot passes its 28 h bound, at most about 12 h later. A run that ran,
failed and wrote its pointer pages sooner: the canary's next tick, within
about 15 minutes. A run killed outright (SIGKILL, for example the OOM killer,
or host loss) writes no pointer at all; the previous pointer survives, and
only the staleness bound reports it.

`backup.sh` itself does not alert, on purpose. It runs as root, and the alert
bus is code the `claude` user can write; root running it would amount to
giving `claude` root (#899). #1067 instead made both watchers' alerts say *why*
the run failed; see the next section.

### Failure cause in alerts (`failure_reason`, #1067)

When a run does not complete, the script records a cause code in the pointer.
The `restic-backup` key ledger's `cause` member maps it to plain words, which
felix-canary and felix-health-check append to their alert as
`; cause: <words>`. The cause only decorates an alert the ledger has already
decided to send: it never changes health, and never changes how often
alerts fire.

| Code | What happened | What to do |
|---|---|---|
| `backup_mount_missing` | no ext4 filesystem was mounted at `/mnt/backups` (an automount trigger alone does not count), so nothing ran | Follow [Backup drive missing](#backup-drive-missing-mntbackups-not-mounted). |
| `repo_inaccessible` | `restic snapshots --latest 1` failed. First rule out the drive: touch the mountpoint so the automount fires (`stat /mnt/backups/. >/dev/null`), then if `findmnt -t ext4 /mnt/backups` prints nothing, it is the drive, so follow [Backup drive missing](#backup-drive-missing-mntbackups-not-mounted). Otherwise the causes are: a wrong or unreadable password file, a stale lock, a damaged repository, or a repository directory that is missing or unreadable even though the drive is mounted | Kent, from his own terminal: confirm `/etc/restic/password` exists (root, 600) and `/mnt/backups/restic-repo` is present. If the run's log names a lock, first make sure no backup is running (`pgrep -f backup.sh` prints nothing). Then clear stale locks with `ssh office2-kgale 'sudo RESTIC_REPOSITORY=/mnt/backups/restic-repo RESTIC_PASSWORD_FILE=/etc/restic/password restic unlock'`. Plain `unlock` removes only stale locks. Finish with the same form of `restic check`, which reads the whole repository and takes a while. |
| `backup_failed` | `restic backup` exited with a code other than 0 or 3 | Read `/data/services/backup/logs/backup-<date>.log` for the restic error. |
| `unclassified` | The run stopped some other way, or exited non-zero after the backup: typically stopped by a catchable signal (SIGTERM or SIGINT from a cron or systemd stop) before it finished | Read the same log and `journalctl` around 04:00. Then [trigger a backup manually](#trigger-a-backup-manually). |

A run killed by SIGKILL (the OOM killer, `kill -9`) or by host loss runs no
exit handler, so it records **no** cause. The pointer from the previous run is
left in place, and the run surfaces only as a stale snapshot, not as a fresh
failure.

A completed run records `null`, even when the prune or the Sunday integrity
check failed. Those conditions already page under their own keys
(`prune_exit_code`, `last_integrity_check_utc`).

The cause appears only once the #1067 version of `backup.sh` is installed by
hand (see [Operator handoff](#operator-handoff-installing-the-schema-v2-producer)).
Until then the pointer has no `failure_reason`, and alerts read exactly as
before.

### Restore from a snapshot

The standard restic workflow. Identify the snapshot id from the listing
above, then:

```bash
ssh office2-kgale 'sudo RESTIC_REPOSITORY=/mnt/backups/restic-repo \
  RESTIC_PASSWORD_FILE=/etc/restic/password \
  restic restore <snapshot-id> --target /tmp/restore-<date>'
```

Inspect `/tmp/restore-<date>/`; copy paths back into place as needed.

### Verify a stale pointer fails the freshness check

Used to confirm the pre-flight check is actually load-bearing:

```bash
# Save the current pointer
ssh office2-claude 'cp /data/services/backup/state/last-backup.json /tmp/last-backup.json.bak'

# Inject a stale timestamp
ssh office2-claude 'jq ".snapshot_timestamp_utc = \"2026-05-25T04:00:00Z\"" \
  /tmp/last-backup.json.bak > /tmp/last-backup.json.stale'

# Run the freshness check against the stale copy — must FAIL
ssh office2-claude 'jq -er '"'"'<the check from above>'"'"' /tmp/last-backup.json.stale'
echo $?  # should be 1
```

The real pointer file is owned `root:root`, so this manual test is
sandboxed in `/tmp` and does not perturb production state.

## Operator handoff: installing the schema v2 producer

`scripts/office2/restic-backup.sh` is the repo source of truth. The deployed copy
is `/data/services/backup/scripts/backup.sh`, owned `root:root` in a `root:root`
directory.

**It is installed by hand, on purpose, and that will not change.** The deploy
pipeline runs as `claude`, so automating this install would mean making
`/data/services/backup/scripts/` claude-writable. That directory holds the
`NOPASSWD` sudo target `backup.sh`, and a writable directory on a NOPASSWD path
makes the grant equivalent to `NOPASSWD: ALL` — which is #899, a real privilege
escalation fixed on 2026-08-27. Automating the deploy would reopen it to save one
command. So the pipeline is not used here; instead `backup-script-drift` (#903)
reports when the two copies diverge.

**Why the deploy agent (`claude`) cannot do this itself**, spelled out because
without the reason someone will later try to automate it and be puzzled when it
fails: `/data/services/backup/scripts/` is `root:root drwxr-xr-x`; felix-deployer
runs as `claude`; and `claude` has no passwordless sudo. There is no credential
or grant this install could use that the pipeline itself has access to — the
repo change genuinely cannot install itself (spec C-002).

### backup-failure-cause-in-alert-01M502K3 (#1067): install completed

> Completed 2026-10-15. Installed at 17:07Z from commit
> `ca5451e2e5a516e82e52c68392b22ee0118144d9`, md5
> `fcd9ddc137488877adac2fbc4b1e67b5`. `backup-script-drift` reported `match` at
> 17:08:53Z. The first 04:00 run afterwards should write fifteen keys with
> `"failure_reason": null`. The text below is kept as the record.

The repo copy now writes `failure_reason` (fifteen keys, still
`schema_version: 2`). Install it with the steps in
[Installing an updated script](#installing-an-updated-script), using the
mission's merge commit as `<commit-sha>`. Then confirm two things:
`backup-script-drift` reports `match`, and the next 04:00 pointer has
`"failure_reason": null`.

Unlike the #934 install below, nothing reads unhealthy while this one is
pending. `failure_reason` is `diagnostic_only`, and an absent diagnostic key
is not a failure. Until the install, alerts simply lack the cause text.

### pointer-key-ledger-01M189P6 (#934): install completed

> Completed. Verified 2026-10-15: the live pointer has fourteen keys and
> `backup-script-drift` reports `match`. The text below is kept as the record
> of that install. Its key counts are as of #934; #1067 later made the repo
> producer fifteen keys.

As of this mission's merge, `scripts/office2/restic-backup.sh` writes
`schema_version: 2` (fourteen keys at #934, fifteen after #1067 — four new, see
[Health-pointer schema](#health-pointer-schema-511-schema-v2-as-of-pointer-key-ledger-01m189p6934)
above). **The mission is not complete until an operator runs the install below
and the drift comparator reports converged** (spec C-002) — follow the steps
in [Installing an updated script](#installing-an-updated-script) using the
mission's merge commit as `<commit-sha>`.

**Tier-2 pre-flight, before installing (C-006):** this is a live-host script
replacement on the Tier-2 backup producer, so confirm a Restic snapshot no
older than 24 hours exists before proceeding:

```bash
ssh office2-claude 'jq -r ".snapshot_timestamp_utc" /data/services/backup/state/last-backup.json'
```

If the timestamp is more than 24 hours old, trigger a backup first (see
[Trigger a backup manually](#trigger-a-backup-manually)) and re-check before
installing.

**Sequencing consequence — read before you install, and before you react to
an alert.** Until this install lands, the deployed producer keeps emitting
ten keys while the ledger declares fourteen (fifteen after #1067, whose added key is diagnostic only, so its absence is never unhealthy). The four keys the old producer
never wrote are absent-adjudicated keys, and absence is unconditionally
unhealthy (contract "Absence (unconditional)") — so the **live**
`restic-backup` canary component reads unhealthy from the moment this
mission's `service-inventory.json` change reaches the canary (existing
checkout pull, no deploy manifest) until the producer install below actually
happens. That gap is expected and correct — it is the mechanism proving it
notices an unmet contract, not a sign the backup itself broke. Close the gap
promptly by completing the install rather than investigating the alert as a
regression.

### Installing an updated script

**Install from GitHub, not from the office2 checkout.** `/home/claude/kg-automation`
is writable by the unprivileged `claude` account; installing from there as root
would let that account influence root-executed content. Fetching the reviewed
commit from GitHub removes it from the trust path entirely.

Two earlier versions of this procedure were wrong and are worth recording so they
are not reintroduced:

- Sourcing the install from `/home/claude/kg-automation/...` — protects the
  destination while leaving the source unverified.
- Verifying with `git -C /home/claude/kg-automation diff --quiet …` — `/home/claude`
  is mode `0750`, so `kgale` cannot traverse it. The command exits non-zero for
  *permission denied* and, wrapped in `&& … || …`, reports that as "working tree
  differs". A check that cannot distinguish "verified false" from "could not
  check" is the defect class this whole runbook exists to fix.

```bash
ssh office2-kgale
```

Fetch the exact reviewed commit into your own home (not `/tmp`, which is
world-writable and invites a swap between fetch and install):

```bash
curl -fsSL -o ~/restic-backup.sh https://raw.githubusercontent.com/kentonium3/kg-automation/<commit-sha>/scripts/office2/restic-backup.sh
```

Confirm the content hash matches the commit you reviewed. Get the expected
hash from your own clone of the repo, not from office2:

```bash
git show <commit-sha>:scripts/office2/restic-backup.sh | md5sum
```

Then compare it with the downloaded file:

```bash
md5sum ~/restic-backup.sh
```

Only then install, from the file you just verified:

```bash
sudo install -o root -g root -m 755 ~/restic-backup.sh /data/services/backup/scripts/backup.sh
```

Confirm what actually landed:

```bash
sudo md5sum /data/services/backup/scripts/backup.sh
```

It must equal the hash from the fetch. `backup-script-drift` then performs that
comparison daily without being asked, and will flip from `drift` to `match`.

### Verifying the install (pointer-key-ledger-01M189P6)

Two independent things must both be true before the mission is actually
complete — neither alone is sufficient:

1. **The drift comparator reports converged.** Check the next day's tick (or
   trigger one — `backup-script-drift` is a systemd user timer, not
   something the install itself re-runs):

   ```bash
   ssh office2-claude 'cat /data/services/backup/drift/script-drift-last-tick.json'
   ```

   `verdict` must read `match`. See [Reading the drift signal](#reading-the-drift-signal)
   below for what the other two values mean.

2. **The next real backup run emits all fourteen keys** (fifteen once the #1067 script is installed, with `failure_reason: null` on a completed run). After the following
   night's cron fire (or a manual trigger, see
   [Trigger a backup manually](#trigger-a-backup-manually)):

   ```bash
   ssh office2-claude 'jq "keys | length" /data/services/backup/state/last-backup.json'
   ```

   Must read `15` (it read `14` between the #934 and #1067 installs), and
   `schema_version` must read `2`. Until both of these
   verifications pass, treat the live `restic-backup` component's unhealthy
   reads on the four new keys as the expected, correct state described in
   the sequencing warning above — not a new incident.

### Reading the drift signal

```bash
ssh office2-claude 'cat /data/services/backup/drift/script-drift-last-tick.json'
```

| `verdict` | meaning |
|---|---|
| `match` | the deployed script is the repo script |
| `drift` | they differ — reinstall, or find out who changed the host copy |
| `inconclusive` | the comparator could not read one side: missing, unreadable, a symlink, or not a regular file. **Never treated as agreement.** A symlinked deployed copy is especially significant: it would mean the NOPASSWD sudo target points somewhere else. |

## Retention policy

GFS, applied at the end of each run via `restic forget --prune`:

- 7 daily
- 4 weekly
- 6 monthly
- 1 yearly

A weekly `restic check` runs on Sundays. Result is captured into
`integrity_check_passed` in the pointer.

## What is NOT yet automated

**Superseded by pointer-key-ledger-01M189P6 (#934):** an earlier version of
this section said the pointer was consumed by Tier-2 pre-flight alone with
"no signal-extraction-style alarm" on it. That is no longer true and would
itself be exactly the kind of stale claim this mission exists to catch:
`felix-canary` reads `health_check.key_ledger` on every 15-minute tick and
reports `restic-backup` unhealthy through the `#701` felix-alert bus when an
adjudicated key fails — see
[Key ledger: what decides health](#key-ledger-what-decides-health) above.

What genuinely remains not-yet-automated:

- The cron has not been migrated to a systemd timer. Discoverability is
  via this runbook plus `service-inventory.json`; `systemctl` queries
  will return nothing for the backup itself.
- **Both watchers share a host, a checkout and an alert channel.** If
  office2 or the ntfy topic is lost, both go quiet together
  ([#1069](https://github.com/kentonium3/kg-automation/issues/1069)). And
  **sixteen other pointer-emitting components have no key ledger** (#937) —
  see [What this does not cover](#what-this-does-not-cover) above. These
  remain true independent of everything else in this runbook.

## Cross-references

- **Recovery job**: `service-inventory.json` → `backup-drive-recover` (#1181); design in [backup-and-recovery § The backup drive at boot](<../design/architecture/backup-and-recovery.md#the-backup-drive-at-boot-1181>).
- **Service entry**: `docs/design/architecture/data/service-inventory.json` → `restic-backup` (updated_by `#511 + #159 + #208 + pointer-key-ledger-01M189P6/#934`).
- **Key ledger contract**: [`kitty-specs/pointer-key-ledger-01M189P6/contracts/key-ledger.md`](../../kitty-specs/pointer-key-ledger-01M189P6/contracts/key-ledger.md) — the authoritative predicate semantics behind `health_check.key_ledger`.
- **Pre-flight checklist**: [`docs/runbooks/governance/pre-flight-checklist.md`](<./governance/pre-flight-checklist.md>) Tier 2 § "Confirm recent backup exists".
- **Backup architecture overview**: [`docs/design/architecture/backup-and-recovery.md`](<../design/architecture/backup-and-recovery.md>).
- **Canary Registry Operations**: [`docs/runbooks/canary-registry-ops.md`](<./canary-registry-ops.md>) — how `felix-canary` evaluates `health_check` (including `key_ledger`) and alerts.
- **Issues**: [#511](https://github.com/kentonium3/kg-automation/issues/511), [#934](https://github.com/kentonium3/kg-automation/issues/934) (this mission), [#937](https://github.com/kentonium3/kg-automation/issues/937) (adoption path for the other 16 components), [#913](https://github.com/kentonium3/kg-automation/issues/913) (office4's own ledger, reusing this mechanism).
