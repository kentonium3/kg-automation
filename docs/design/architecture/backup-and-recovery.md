---
title: Backup and Recovery
doc_type: reference
status: approved
---

# Backup and Recovery

## Restic Backup

| Attribute | Value |
|-----------|-------|
| Schedule | 4AM daily (claude's crontab, runs via `sudo`) |
| Script | `/data/services/backup/scripts/backup.sh` |
| Repository | `/mnt/backups/restic-repo` (916 GB drive) |
| Password | `/etc/restic/password` |
| Retention | GFS (grandfathered) |
| Effective user | `root` (cron runs `sudo backup.sh`, so snapshots are `root:root`) |
| Log | `/data/services/backup/logs/backup-YYYY-MM-DD.log` |

### Triggers

`backup.sh` runs from two places, both via the single-command NOPASSWD sudoers
grant (`claude ALL=(root) NOPASSWD: /data/services/backup/scripts/backup.sh`):

1. **Daily cron** — `claude`'s crontab, `0 4 * * *` (04:00 UTC).
2. **Pre-deploy trigger (felix-deployer, #784)** — before applying a **Tier-2**
   manifest, the applier runs `lib.snapshot.ensure_recent_backup`: it verifies a
   successful snapshot within 24h and, if stale/failed, triggers `sudo
   backup.sh`, waits, and re-verifies before the destructive change lands. If the
   trigger or re-verify fails, the manifest is **not applied** (one ntfy alert;
   manifest stays queued). This closes the gap where a Tier-2 deploy >24h after
   the last backup could land without a fresh safety net.

### The backup drive at boot (#1181, #1242)

The repository lives on a USB drive (WD easystore 2625, USB `1058:2625`) on the
SuperSpeed port `usb4-port3` of office2's xHCI. After some boots it attaches at
**0 bytes**: its USB-SATA bridge answers TEST UNIT READY with
`HARDWARE ERROR 44h/81h`, the kernel never sends START STOP UNIT, READ CAPACITY
times out, and `sdX` appears empty. Nothing is mounted and every backup fails
with `backup_mount_missing` until someone replugs the drive. A replug works
because removing VBUS resets the bridge. office2's xHCI has **no port power
control**, so no software path on this machine can cut VBUS.

| Layer | What it does |
|-------|--------------|
| fstab | `LABEL=backups /mnt/backups ext4 defaults,nofail,x-systemd.automount,x-systemd.device-timeout=10s 0 2`. Boot never waits for the drive; the first access mounts it; an access while it is absent fails after 10 s. |
| Mount check | `backup.sh` touches `/mnt/backups`, then requires `findmnt -n -t ext4 --mountpoint /mnt/backups`. Under automount an autofs trigger is always there, and `mountpoint -q` would pass on it. |
| Boot quirk (#1242) | A GRUB drop-in, `/etc/default/grub.d/99-backup-drive-boot-quirk.cfg`, appends `usb-storage.quirks=1058:2625:ui` to the default kernel command line. `i` is `US_FL_IGNORE_DEVICE` (usb-storage refuses the device) and `u` is `US_FL_IGNORE_UAS` (uas does too), so neither driver binds the drive while the kernel boots and no SCSI scan of it starts. This is the only layer that acts in the kernel phase: on 2026-12-17 a wedged scan blocked pid 1 in `init_module_from_file` → `async_synchronize_full` for about 6 minutes, until the drive was unplugged. Recovery-mode GRUB entries do not get the token (accepted: unattended boots use the default entry). Installed and removed transactionally by `setup-backup-drive-recovery.sh` (snapshot, `update-grub`, verify, roll back). |
| Release (rung 0, #1242) | First step of every `backup-drive-recover` run, before the checks below. Once startup has finished (the gate: `multi-user.target` is active and the systemd job queue holds no job but this unit's own start job; `is-system-running` is not used, because it reads `starting` while this oneshot's own job is queued), polled for at most 20 min of wall-clock time (otherwise `release_deferred_not_ready`, nothing touched, the next run retries) it removes only its own entry from `/sys/module/usb_storage/parameters/quirks` (read back; a mismatch is `release_failed`) and writes every unbound interface of the drive to `/sys/bus/usb/drivers_probe`. It never toggles `authorized` and never unbinds. With no drive present it still clears its quirk entry (`drive_absent`, `quirk_cleared: true`), so a drive plugged in later binds normally. It runs only when there is something to do (our entry present, or an unbound interface); with the quirk absent and the drive bound it is `already_released`, a no-op that does not even consult the readiness gate. It logs `release: held_released` to the journal immediately before its first `drivers_probe` write; kernel attach times are compared against that line. Result: the `release` object in `last.json`. |
| Mitigation | `backup-drive-recover.timer` (system unit), 5 min after systemd starts and at 03:45 daily, runs `/usr/local/sbin/backup-drive-recover`. After rung 0 (above), when the drive is not mounted and shows the 0-byte signature, it tries software resets: rung A `usbreset` plus `authorized` 0→1; rung B a disable/enable of the SuperSpeed port and its USB2 peer. Guards: exactly one matching device, nothing of it mounted (fail closed if `/proc/mounts` is unreadable), still the 0-byte signature, ports derived from sysfs, and positive evidence of an idle disk (a registered `sdX`, nothing in flight, SCSI host running), re-checked immediately before every disruptive write. Every changed attribute is put back if the job is stopped. Rung 0's wait (up to 20 min) and its bounded writes are not charged to the 25 min budget of the rungs; both sit inside the unit's 55 min timeout. It never uses the USB `remove` attribute, an xHCI unbind, or a hub reset. |
| Status | `/var/lib/backup-drive-recover/last.json` (world-readable, rewritten every run): `outcome`, `rung`, `usb2_fallback`, the before/after `evidence`, `smart_health`, `boot_id`, and (#1242) the `release` object: `outcome`, `quirks_before`/`quirks_after`, `quirk_cleared`, `interfaces_probed`, `sd_registered`, `multi_user_active`, `other_jobs`, `docker_active`, `tailscaled_active`, `uptime_seconds`. Not yet probed by the canary (follow-up). |
| Structural fix | A powered USB3 hub with per-port power switching (uhubctl), so VBUS itself can be cycled. Tracked as a follow-up. |

**Residual risk of the boot quirk (#1242).** The quirk keeps the drive out of the
*boot*; it cannot make a wedged drive safe once it is probed. After rung 0
re-probes, a wedged scan is kernel work that no timeout cancels, and until its
SCSI timeouts expire it can stall later module loads system-wide
(`kernel/module/main.c`, `async_synchronize_full`). That is limited to a running
system after startup and is accepted: the boot itself can no longer hang on the
drive. If the release never runs or fails, the drive stays unbound, `/mnt/backups`
fails after 10 s, the nightly backup records `backup_mount_missing` and the canary
alerts. Uninstalling the quirk removes the GRUB drop-in and the recover script, but the running kernel keeps the token on its command line until the next reboot: reboot after an uninstall. (Amendment to design requirement R6, decided by the lead on 2026-12-17: a full uninstall removes the recover script too, rather than leaving it in place; the reboot instruction covers the module-reload exposure in the meantime.) Fallback while nobody is there: unplug the drive. The GRUB section adds
no unit and no audited surface (the security audit fingerprints enabled
services, not timers, and does not hash GRUB or `/proc/cmdline`), so it needs no
baseline reset. Operations and the test-reboot checklist: [restic-backup-ops §
Backup-drive boot quirk](<../../runbooks/restic-backup-ops.md#backup-drive-boot-quirk-1242>).

**The recovery job is a mitigation, not the fix.** Whether its rungs cure the
wedge is unproven until the next real recurrence; when they do not, the outcome
is `needs_physical_replug`. Operations: [restic-backup-ops § Backup drive
missing](<../../runbooks/restic-backup-ops.md#backup-drive-missing-mntbackups-not-mounted>).

### Data-disk absence at boot (#1196)

`/data` is the data disk (fstab `UUID=2debdf21-… /data ext4 defaults 0 2`, no
`nofail`). On 2026-12-07 its boot-time fsck was killed, `/data` stayed
unmounted, the boot still reached multi-user, and services wrote into the bare
`/data` folder on the root filesystem. Data written there is hidden, and
effectively lost, once the disk is mounted over it. Three layers now guard that
boot:

| Layer | Mechanism | Delivery | State |
|-------|-----------|----------|-------|
| Write guard | `chattr +i` on the underlying root-fs `/data` directory, set through a private bind mount of `/`. Every create in the bare folder fails (`Operation not permitted`), root and Docker included; mounting over it is unaffected. | Tier 0: `scripts/system/data-mount-guard/setup-data-mount-guard.sh`, run by Kent (`--dry-run`, `--uninstall`) | installed 2026-12-08 |
| Holds | Docker: drop-in `docker.service.d/10-data-mount.conf` (`RequiresMountsFor=/data`, `BindsTo=data.mount`); vikunja and transcribe are held through `Requires=docker.service`. claude user services: a failing `ExecStartPre` guard (`scripts/office2/require-data-mount`) on 17 units plus an `openclaw-gateway` drop-in, so each shows `failed` with one named cause. | Docker drop-in: the same Tier-0 installer. User units: `deploys/queued/data-mount-guard-units.yaml` (Tier 3, felix-deployer) | Docker: installed 2026-12-08. User units: active (deploy 0051, 2026-12-08). |
| One alert | `felix-data-mount-check` (claude user timer, once per boot, 60 s after the user manager starts) sends one `critical` felix-alert page when `/data` is not a mount point; the three `*-onfailure` emitters stand down (`ConditionPathIsMountPoint=/data`) so the held units do not page as well. | `deploys/queued/data-mount-guard-units.yaml` | on merge |

The Tier-0 parts are out-of-band host changes: felix-deployer does not see
them, and the installer prints the manual baseline reset. The pipeline parts
rebaseline automatically. Recovery (fsck, mount, then reboot or start the held
services), the live drill and the bare-folder cleanup procedure are in
[office2-os-maintenance § Boot without `/data`](<../../runbooks/office2-os-maintenance.md#boot-without-data-1196>).
A boot that drops into emergency mode instead is out of scope: nothing runs, so
nothing writes and nothing alerts.

### Backup Sources

| Path | Contents |
|------|----------|
| `/data/services` | All service data (Vikunja, transcribe, security monitor, backup logs) |
| `/data/transcripts` | Transcription outputs |
| `/home/claude` | Claude user home (configs, scripts) |
| `/home/kgale` | Kgale user home (second-brain notes, configs) |

### Exclusions

- `/data/services/transcribe/models` (large ML models, re-downloadable)
- `*.tmp`, `__pycache__`, `.cache`

### What's Covered

| Service | Data Path | Backed Up? |
|---------|-----------|------------|
| Vikunja | `/data/services/vikunja/data` | Yes (under `/data/services`) |
| Obsidian Vault | `/home/kgale/second-brain/notes` | Yes (under `/home/kgale`) |
| Transcribe | `/data/services/transcribe` | Yes (excluding models) |
| Security Baselines | `/data/services/security-monitor/baselines` | Yes |

### Verification

**Agent-accessible verification (claude user):**

The `claude` user cannot run `restic snapshots` directly because snapshot files
are owned by `root:root` with mode `400` (the backup script runs via `sudo`).
Use the backup log or directory listing instead:

```bash
# Method 1 (preferred): Check today's backup log
cat /data/services/backup/logs/backup-$(date +%Y-%m-%d).log | tail -5
# Look for: "=== Backup complete ===" and snapshot count

# Method 2: Check snapshot directory mtime
ls -laht /mnt/backups/restic-repo/snapshots/ | head -5
# Most recent file's mtime confirms when the last backup ran
```

Deploy scripts use the `--backup-confirmed` operator-attestation flag for
Tier 2 pre-flight. The operator verifies via one of the above methods and
passes the flag to confirm a backup exists within 24 hours.

**Full verification (requires kgale/root access):**

```bash
# List recent snapshots (must run as root or kgale with sudo):
sudo RESTIC_REPOSITORY="/mnt/backups/restic-repo" \
     RESTIC_PASSWORD_FILE="/etc/restic/password" \
     restic snapshots --latest 3

# Check specific path in latest snapshot:
sudo RESTIC_REPOSITORY="/mnt/backups/restic-repo" \
     RESTIC_PASSWORD_FILE="/etc/restic/password" \
     restic ls latest /data/services/vikunja/data/
```

### Recovery

```bash
# Restore a specific file:
restic restore latest --target /tmp/restore --include /data/services/vikunja/data/vikunja.db

# Restore entire service directory:
restic restore latest --target /tmp/restore --include /data/services/vikunja/
```

## office4 Backup (#913, live since 2026-12-03)

office4 has its own, separate restic job and repository. It is not part of office2's backup.

| Attribute | Value |
|-----------|-------|
| Schedule | 03:30 daily ±10 min, `systemd --user` timer on office4 (`Persistent=true`) |
| Source | office4 `/home/kgale`, minus `scripts/office4/backup/excludes.txt` |
| Repository | office2 `/mnt/backups/office4/repo`, reached over the LAN as the chroot-jailed SFTP account `office4-backup` |
| Password | office4 `/etc/restic/office4-password`; copy in 1Password |
| Retention | `--group-by host`, 7 daily / 4 weekly / 6 monthly / 1 yearly |
| Retries (#1205) | On failure, waits of about 15/25/42/71/120 min; at most 6 attempts per night when attempts fail in under about 2.6 h, which covers office2 being unreachable (`StartLimitBurst=6` in a fixed `StartLimitIntervalSec=22h30min` window, kept under the 22 h 50 min spring DST night so a failed night never blocks the next). Takes effect when the installer is re-run on office4 (#1205). |
| Health | office2's felix-canary reads the uploaded record `/mnt/backups/office4/state/last-backup.json` (inventory entry `office4-restic-backup`) |
| Missed-run page (#1205) | If no record has arrived since 03:20 ET by 09:00 ET, the canary pages `office4-restic-backup-nightly health: missed` (ERROR) once per night, under its own dedup key; a late record sends the standard "recovered" notice |

Setup, restore (including when office4 is lost), alerts and rotation:
[office4-backup-ops](<../../runbooks/office4-backup-ops.md>). Design:
[office4 Backup Design](<../office4-backup.md>).

## Obsidian Sync (Additional Redundancy)

The Obsidian vault is synced to Mac and iPhone via Obsidian Sync (cloud service). This provides an additional copy beyond Restic, though it is not a formal backup — it's a sync mechanism.
