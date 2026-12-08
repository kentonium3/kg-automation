# Research: data-mount-guard-01M99713

All findings were measured on office2 on 2026-12-07 unless marked otherwise.

## R1 — What happened on the 2026-12-07 boot

- fstab: `UUID=2debdf21-… /data ext4 defaults 0 2`. **No `nofail`**, so `data.mount` is a hard `local-fs.target` dependency.
- Journal (pasted by Kent): `systemd-fsck@…2debdf21….service` started 18:15:23, `recovering journal`, then `Main process exited, code=killed, status=15/TERM` → `Stopped` at 18:15:25. `/data` was never mounted.
- The boot nonetheless reached multi-user, and every service started. The reason emergency mode did not engage is unknown; claude cannot read the system journal. That question is out of scope (C-006). **The design must not rely on emergency mode or on `local-fs.target` failing loudly.**
- Writers that hit the bare `/data`: Docker created transcribe-api's bind-mount source as root, and the container downloaded 1.5 GB into it. Vikunja failed on permissions. Several user units failed with PermissionError (`/data/services` did not exist, and claude cannot create it under root-owned `/data`).

## R2 — Write guard mechanism

- **Decision**: `chattr +i` on the underlying root-fs `/data` directory, applied through a private bind mount of `/` while the data disk is mounted.
- **Rationale**: an immutable directory refuses new entries for every process, root included (EPERM). Mounting onto it is unaffected, because mount does not modify the mountpoint directory, and once mounted the data disk's own root is used. It covers every writer at once: Docker's auto-create, cron, anything missed. It is the "guardrail over per-call-site checks" principle.
- **Alternatives considered**: (a) `chmod 000 /data`: root ignores mode bits, so Docker (root) would still create sources. Rejected. (b) Per-writer checks in every script: unbounded, and misses Docker and future writers. Rejected as the safety layer, though kept for clarity in R3. (c) `nofail` plus a `ConditionPathIsMountPoint` everywhere: changes boot semantics (C-002) and misses non-systemd writers. Rejected.
- **Verification**: `lsattr -d <bindmount>/data` shows `i`. `stat -c %d <bind>/data` must equal `stat -c %d /`, which proves we are on the root fs, not the data disk.

## R3 — claude user units and their `/data` dependence

21 user `.service` files in `~claude/.config/systemd/user`. All but `openclaw-gateway.service` run repo code from `/home/claude/kg-automation` and read or write `/data/services/*`.

**Hold (`ExecStartPre=` start guard; see R8):** agent-prompt-sync, agent-skill-sync, backup-script-drift, credential-health-check, credential-liveness-probe, crontab-capture, felix-canary, felix-core-digest, felix-deployer, felix-doc-auditor, felix-habits-weekly, felix-habit-sweeper, felix-health-check, felix-heartbeat-gate (its venv is on `/data`), felix-openclaw-updates, felix-trust-scan, felix-vikunja-sync. That is 17 repo units, plus **openclaw-gateway** through a drop-in: its unit is installed by OpenClaw itself, as the #656 PYTHONPATH drop-in precedent did.

**Stand down (ConditionPathIsMountPoint=/data):** felix-canary-onfailure, felix-habits-weekly-onfailure, felix-openclaw-updates-onfailure. They run `alert_bus.sh emit` and are triggered by `OnFailure=` of a held unit. A failing start guard (`ExecStartPre`) puts the held unit in `failed`, so `OnFailure=` fires. Without the Condition, one missing disk would page three extra times.

**Exempt, no directive:** the new `felix-data-mount-check` (it is the alert).

**Not claude user units (excluded):** `scripts/vikunja/vikunja.service` and `services/transcribe/transcribe.service` are system units that already `Requires=docker.service`, so they inherit the docker hold. `backup-drive-recover` is a system unit with no `/data` use. The office4 units run on office4.

- **Decision (revised after the post-plan review; see R8)**: a failing `ExecStartPre` guard, not Assert. A failed Condition is silent, which suits only the emitters.
- **Healthy-boot race check**: every default-dependency service is `After=basic.target`, which is after `sysinit.target`, which is after `local-fs.target`. `data.mount` (no `nofail`) is `Before=local-fs.target`. `user@1001.service` is a default-dependency service, so on a healthy boot `/data` is mounted before any user unit starts. There is no race (NFR-004).

## R4 — Docker hold

- `docker.service` today: `After=network-online.target … containerd.service`, `Requires=docker.socket`, with no `/data` dependency. Data root is `/var/lib/docker` (root fs).
- **Decision**: a drop-in `/etc/systemd/system/docker.service.d/10-data-mount.conf` with `[Unit]`, `RequiresMountsFor=/data` and `BindsTo=data.mount`. `BindsTo` also stops docker if `/data` disappears at runtime; live-restore is off on office2 (`docker info` → `false`), so the containers stop with it. This adds `Requires=` and `After=data.mount`. If `data.mount` has failed, starting docker fails with `Dependency failed`, and `vikunja.service` and `transcribe.service` cascade. Starting docker later re-attempts `data.mount`, which is a benign retry.
- **Consequence**: `umount /data` while running stops docker. That is documented in the runbook and acceptable.
- Containers with `restart: unless-stopped` are started by dockerd itself, so holding docker is the only lever that holds them.

## R5 — Alert path without `/data`

- The topic env is at `/home/claude/.config/felix/alert-bus/env` (root fs).
- `scripts/common/alert_bus.emit()` delivers, then records to the ledger as a best-effort side effect that "never changes the returned" result. The ledger dir `/data/services/alert-bus/ledger` is unwritable under the guard (EPERM), and the write is swallowed.
- Severity vocabulary: `info < warn < error < critical`. The boot alert uses `critical`.
- **Decision**: the boot check calls the Python `emit()` API directly, not the shell wrapper, and loads the topic through the same env-file convention the systemd callers use (`EnvironmentFile=`).
- **Delivery retry**: the timer fires 60 s after the user manager starts (`AccuracySec=1s`). The check retries `emit` until `result.ok` within a 480 s deadline (45 s between attempts, at most 15 s per attempt), rechecking the mount before each retry. Worst case: 60 + 480 + 15 s, under 10 min (NFR-001).
- **Dedupe**: the status file records `boot_id` and `alerted: true`. A rerun within the same boot does not re-page.

## R6 — Crontab

- The claude crontab runs `summarize.py`, `drift_check.py` and `sync-heartbeat.py` from the repo; they write under `/data`. `audit.sh` and `backup.sh` live on `/data` themselves, so they cannot run without it.
- **Decision**: leave the crontab unchanged. Under the guard those jobs fail with EPERM, writing nothing. Editing the crontab is an out-of-band change that drifts the `crontabs.txt` baseline, and the clarity gain is small (C-006).

## R7 — Installer precedent

`scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh` (#1181, PR #1188) gives:
- the root requirement;
- checkout trust checks (owner, group-write, ACL, ancestors, symlinks);
- `--dry-run` and `--uninstall`;
- the preflight tool check;
- the "MANUAL: reset baselines" footer.

Reuse its structure and test approach (`tests/system/backup_drive_recovery/`).

## R8 — Codex post-plan review (2026-12-07, `codex exec -s read-only`) and dispositions

| # | Sev | Finding | Disposition |
|---|---|---|---|
| 1 | BLOCKER | An unmet Assert fails the start job without making the unit `failed` and without firing `OnFailure=` | **Confirmed by probe** on systemd 255.4 (transient user unit: `Result=success`, `ActiveState=inactive`, absent from `--failed`; `ExecStartPre` failure → `failed`). **Fixed**: held units use an `ExecStartPre` start guard; emitters keep the Condition. |
| 2 | MAJOR | Scheduled units that have not ticked cannot appear failed | **Fixed**: `--report` diagnostic lists the whole held set; SC-003, User Story 2 and the alert action now name it. |
| 3 | MAJOR | Local status cannot guarantee exactly-once delivery (ambiguous POST, crash after send) | **Accepted and spec revised**: NFR-003 now states that duplicates are possible only on unconfirmed delivery, and that a missed alert is worse than a duplicate. |
| 4 | MAJOR | 2 min + 8×60 s retries overshoot 10 min | **Fixed**: `OnStartupSec=60s`, `AccuracySec=1s`, 480 s deadline with remaining-budget bounding; tests cover slow failure then late success. |
| 5 | MAJOR | Masking `data.mount` at boot may hit emergency mode, a different failure | **Fixed**: the drill is now a live unmount drill without a reboot. Emergency-mode boots are recorded as out of scope in the spec's edge cases. |
| 6 | MAJOR | `RequiresMountsFor` does not stop docker on an external unmount | **Fixed**: added `BindsTo=data.mount`. Live-restore verified off. The runbook says to stop `docker.socket` and docker before a deliberate unmount. |
| 7 | MINOR | A healthy decision was not terminal; no recheck before retry | **Fixed**: `decided` is terminal per boot; the mount is rechecked before each retry. |
| 8 | MINOR | Uninstall wrongly required `/data` mounted | **Fixed**: preconditions split; uninstall works during the outage. |
