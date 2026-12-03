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

## office4 Backup (#913, planned)

office4 has its own, separate restic job and repository. It is not part of office2's backup.

| Attribute | Value |
|-----------|-------|
| Schedule | 03:30 daily ±10 min, `systemd --user` timer on office4 (`Persistent=true`) |
| Source | office4 `/home/kgale`, minus `scripts/office4/backup/excludes.txt` |
| Repository | office2 `/mnt/backups/office4/repo`, reached over the LAN as the chroot-jailed SFTP account `office4-backup` |
| Password | office4 `/etc/restic/office4-password`; copy in 1Password |
| Retention | `--group-by host`, 7 daily / 4 weekly / 6 monthly / 1 yearly |
| Health | office2's felix-canary reads the uploaded record `/mnt/backups/office4/state/last-backup.json` (inventory entry `office4-restic-backup`) |

Setup, restore (including when office4 is lost), alerts and rotation:
[office4-backup-ops](<../../runbooks/office4-backup-ops.md>). Design:
[office4 Backup Design](<../office4-backup.md>).

## Obsidian Sync (Additional Redundancy)

The Obsidian vault is synced to Mac and iPhone via Obsidian Sync (cloud service). This provides an additional copy beyond Restic, though it is not a formal backup — it's a sync mechanism.
