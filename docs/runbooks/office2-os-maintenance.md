---
title: office2 OS Maintenance (Ubuntu package updates)
doc_type: runbook
audience: agents_and_humans
status: approved
level: howto
created: 2026-07-19
last_validated: '2026-11-21'
last_updated: '2026-12-07'
updated_by: '#628 + #1120 + #1122 (Node major switch belongs to the OpenClaw runbook; native-module rebuild) (first full run 2026-11-21: tailscale session-drop warning, working OpenClaw check, security-monitor rebaseline step, Ubuntu Pro + Livepatch, kernel cleanup) + #1196 (Boot without /data: what the alert and the held services look like, diagnose, recover, deliberate unmount, live drill, the bare-/data cleanup procedure with the guard installed, Tier-0 install/uninstall of the guard)'
version: v1.2
owners: [kgale]
---

# office2 OS Maintenance (Ubuntu package updates)

Keeping the office2 host (Ubuntu 24.04 LTS) patched. Like the OpenClaw ecosystem
check, the shape is **read-only detection → reminder → attended manual apply**.
Here the apply is a genuine **Tier-0 host change** that requires `sudo`, so
**Kent performs it** at the tty1 console or via `ssh office2-kgale`, never an
agent.

> **MVP.** Detection is currently driven by a **monthly recurring Vikunja task**
> ("Check office2 for OS/package updates (apt)", project **Felix-kg-automation**,
> id 16) rather than a systemd timer. The cadence is low and the apply is manual
> anyway. If this proves too easy to ignore, promote detection to an automated
> `apt list --upgradable` check with an ntfy digest (sibling to
> `felix-openclaw-updates`). That is tracked as a possible follow-up, not built
> here. Scheduled reboots after the nightly backup are tracked in #1121.

## What is automatic already

- **unattended-upgrades** is enabled. It installs packages from the
  `noble-security` pocket nightly and, since Ubuntu Pro was attached
  (2026-11-21, #1120), the ESM origins too (`UbuntuESMApps`, `UbuntuESM`). What
  it does **not** do is restart anything. A patched library or kernel sits on
  disk until a restart or reboot, which is why `/var/run/reboot-required`
  accumulates.
- **Livepatch** (`canonical-livepatch`, via Ubuntu Pro) applies most kernel
  security fixes to the running kernel. Userspace fixes (libc6, systemd,
  openssl, …) and the occasional non-livepatchable kernel fix still need a
  reboot. So reboots get rarer but do not stop.

So a manual window is mostly about the **non-security `noble-updates` set**
(Docker, systemd, firmware, tailscale, nodejs, …) and **reboots**.

## Change-control tier (READ FIRST)

Applying system package updates (`sudo apt upgrade`) is a **Tier-0 host change**
(the change-control hard lock: host/foundational, requires `sudo`). **Claude Code
never runs it.** The agent may run the unprivileged *detection* and
*verification* commands below and prepare the command list. **Kent runs the
apply.** This is absolute per `CLAUDE.md` → Change Control Guardrails → Tier 0.

## Detection (unprivileged, agent-safe)

`apt` package lists are refreshed daily by `apt-daily.timer` (~06–08 UTC), so
`apt list --upgradable` is current enough without a manual `apt update`:

```
ssh office2-claude 'apt list --upgradable 2>/dev/null'
```

Check whether a prior upgrade left a pending reboot, and what the running kernel
is:

```
ssh office2-claude 'uname -r; uptime; test -f /var/run/reboot-required && cat /var/run/reboot-required.pkgs || echo "no reboot required"'
```

Neither command needs `sudo`. Summarize the upgradable set for Kent, flagging
anything in the **blast-radius list** below. A low count of `-security`
packages is normal: unattended-upgrades has usually installed those already.
The security exposure is then the **un-rebooted** kernel and libraries, not the
pending list.

## Pre-flight (agent, read-only)

- **Backup:** `/data/services/backup/state/last-backup.json` shows a snapshot
  under 24 h old with `restic_exit_code` 0 and `failure_reason: null`.
- **Health:** no failed units (`systemctl --failed`, `systemctl --user --failed`),
  and nothing in `deploys/queued/`.
- **`/boot` headroom:** check `df -h /boot`. Each kernel's initrd is about
  **255 MB** (NVIDIA firmware), and a new kernel needs about 300 MB free on the
  2 GB `/boot`.
- **Timing:** avoid the 03:00 (security audit) and 04:00 (backup) UTC crons.

## Blast-radius awareness

office2 runs the Felix stack (OpenClaw gateway, Vikunja, inbox processor) and
Docker. Take extra care when the upgradable set includes:

- **`tailscale`**: the upgrade **restarts `tailscaled` and drops every
  Tailscale-SSH session**, including `ssh office2-kgale`. Observed 2026-11-21:
  the session died mid-upgrade. **Run the apply inside `tmux` or at the tty1
  console** so dpkg is not killed with the session. If a session does drop,
  check `dpkg --audit` (empty = clean) and the `End-Date` in
  `/var/log/apt/history.log` before going on.
- **`containerd.io`, `docker-ce`, `docker-buildx-plugin`, `docker-compose-plugin`**:
  a containerd/docker upgrade restarts the Docker daemon and bounces `vikunja`
  and `transcribe-api`. Both restart automatically; verify them afterwards.
- **`linux-*` / kernel packages**: imply a reboot (`/var/run/reboot-required`).
  New `linux-modules-nvidia-*-server-<version>` packages arrive with the kernel.
  Check they match the running driver branch (`nvidia-smi`, currently 580).
- **`openssh-server`**: a Tier-0 connectivity-sensitive package. Do not let an
  sshd restart lock you out. Keep an existing session open; Tailscale and the
  console are second paths.
- **`nodejs`**: openclaw-gateway and `obsidian-sync` keep the old binary until
  they restart, so the reboot picks it up.
  - A **patch or minor** update within the NodeSource line is routine.
  - A **major** switch is different. It means editing the apt source
    (`/etc/apt/sources.list.d/nodesource.sources`, e.g. `node_22.x` →
    `node_24.x`), which is Tier-0 and Kent runs it.
  - A major switch is driven by OpenClaw's `engines.node`. It is done as step 1b
    of [`openclaw-ecosystem-upgrade.md`](<./openclaw-ecosystem-upgrade.md>), not
    as part of a routine apt window, because it **breaks V8-ABI native modules**
    in global npm packages. On 2026-11-23 (#1122) `obsidian-sync` crash-looped
    on `better-sqlite3` until it was rebuilt with
    `cd /usr/lib/node_modules/obsidian-headless && sudo npm rebuild better-sqlite3`.

## Apply (Tier-0: Kent runs it, in tmux or at the console)

Present this sequence to Kent; **do not run it as the agent.** One command at a
time:

```
tmux new -s patch
sudo apt update
sudo apt upgrade            # review the list first; see below
```

Before answering `Y`, check the summary:

- **"to remove" must be 0.** If not, stop and review.
- **"kept back"** packages are named. A kept-back signature package for an
  old, non-running kernel is harmless.
- **NEW packages** for a kernel upgrade are expected: image, modules, headers,
  NVIDIA modules/signatures and the `linux-firmware-*` split packages.
- A **needrestart** dialog: restart nothing if a reboot follows.
- A **config-file prompt**: keep the local version (the default `N`) and note
  the file.

## Reboot (if required)

If `/var/run/reboot-required` is present, Kent reboots at a low-impact time,
from the console or `ssh office2-kgale`:

```
sudo reboot
```

Note the time, and any ntfy notifications or emails that arrive in the next
hour. That evidence feeds #1121.

## Post-reboot verification (agent, read-only)

```
ssh office2-claude 'uname -r; test -f /var/run/reboot-required && cat /var/run/reboot-required.pkgs || echo "no reboot required"; systemctl --failed --no-legend; systemctl --user --failed --no-legend; df -h /data /mnt/backups | tail -2; nvidia-smi --query-gpu=name,driver_version --format=csv,noheader'
```

```
ssh office2-claude 'for u in docker containerd tailscaled obsidian-sync ssh.socket unattended-upgrades; do printf "%s=%s " $u $(systemctl is-active $u); done; echo; sg docker -c "docker ps --format \"{{.Names}}\t{{.Status}}\""; systemctl --user is-active openclaw-gateway; systemctl --user list-timers --no-legend | wc -l'
```

```
ssh office2-claude '/home/claude/.local/bin/openclaw --version; curl -s -m 5 -o /dev/null -w "vikunja %{http_code}\n" http://100.92.197.90:3456/api/v1/info'
```

Confirm all of the following:

- the new kernel is running and nothing failed;
- `/data` and `/mnt/backups` are mounted and the GPU answers;
- the containers are up (`vikunja.service` runs `compose down`/`up`, so they are
  *recreated* at boot by design);
- the gateway is active and the user timer count matches the pre-reboot count;
- Vikunja returns 200. It binds only the Tailscale IP, so `127.0.0.1` returns
  000 by design.

`openclaw` lives in `/home/claude/.local/bin`, which is not on the
non-interactive SSH `PATH`. A bare `openclaw --version` over `ssh` fails with
`command not found`, so use the full path.

Then run the DM-reply smoke check: Kent sends a DM, then the agent runs the
awk one-liner in
[`openclaw-agent-setup.md` § Operator smoke command](<./openclaw-agent-setup.md>).
One DM is enough for a post-reboot check. Also confirm the first post-boot
`felix-canary` run succeeded and the alert-bus ledger
(`/data/services/alert-bus/ledger/<date>.jsonl`) has no new entries.

## Security-monitor rebaseline (agent)

An apply through `sudo` is **out-of-band**: felix-deployer does not see it and
will not auto-rebaseline. Any host-state change the daily 03:00 audit
fingerprints will alert. Typical causes are a new enabled service (e.g. the
Livepatch daemon) or a changed Docker image set.

1. Replicate the audit's diffs read-only, without running `audit.sh`, which
   alerts. The generation commands are in
   `scripts/office2/security-monitor/audit.sh`. Diff each against
   `/data/services/security-monitor/baselines/`.
2. If anything drifted and every line is explained, follow the **manual reset**
   in [`security-baseline-ops.md`](<./security-baseline-ops.md>). **Archive to
   `/data`, not `/tmp`**, because `/tmp` is emptied at boot:

   ```
   ssh office2-claude 'cp -a /data/services/security-monitor/baselines /data/services/security-monitor/baselines-archive-$(date -u +%Y%m%dT%H%M%SZ)'
   ```

3. After the reset, `diff -r` the archive against the new set and account for
   **every** difference in the maintenance issue. A reset silently accepts
   anything that changed, including drift unrelated to the upgrade.

## Cleanup (Kent, after a clean boot)

```
sudo apt autoremove
```

The agent can preview it first with `apt-get -s autoremove` (no `sudo`). It keeps
the running and previous kernels. Older kernels whose NVIDIA signature packages
are still installed may not be offered. Investigate before purging them by hand,
because a manual purge can pull in replacement NVIDIA metapackages.

## Ubuntu Pro + Livepatch (set up 2026-11-21, #1120)

office2 is attached to Kent's **free personal** Ubuntu Pro subscription (up to
5 machines). The credential is recorded as `ubuntu-pro-machine-token` in
`docs/design/architecture/data/credential-manifest.json`, and the daemon as
`canonical-livepatch` in `service-inventory.json`.

- **Status (agent, no sudo):**
  `ssh office2-claude 'pro status; canonical-livepatch status --verbose'`.
  Expect `esm-apps`, `esm-infra` and `livepatch` enabled. For the running kernel
  expect `supported: supported` and `patchState` applied or nothing-to-apply.
  Note `upgradeRequiredDate`: Livepatch stops covering a kernel after that date.
- **Re-attach (Kent, e.g. after a rebuild):** run `sudo pro attach` with **no
  token argument**. It prints a code to approve at ubuntu.com/pro/attach, so the
  token never reaches a command line or shell history. Livepatch is enabled by
  default on attach; otherwise `sudo pro enable livepatch`.
- **Pending ESM fixes** appear in `apt list --upgradable` as `noble-apps-security`
  / `noble-infra-security`. unattended-upgrades applies them nightly.
- **Detach** before retiring or rebuilding office2: `sudo pro detach`.

## Boot without `/data` (#1196)

On 2026-12-07 the boot-time fsck of the data disk was killed 2 s into journal
recovery, `/data` stayed unmounted, and the boot still reached multi-user.
Everything started against the bare `/data` folder on the root filesystem:
Docker auto-created a bind-mount source and transcribe-api downloaded 1.5 GB into
it, a dozen claude services failed with unrelated-looking errors, and nothing
alerted. #1196 adds three layers so that a boot without `/data` produces **one
cause, one page and no writes to the wrong disk**:

| Layer | What it does | Delivered by | State |
|---|---|---|---|
| Write guard | `chattr +i` on the **underlying** root-fs `/data` directory (the one the disk is mounted over). While the disk is unmounted nothing, root included, can create entries in it (`Operation not permitted`); mounting over it is unaffected. | `scripts/system/data-mount-guard/setup-data-mount-guard.sh` (Tier 0, Kent) | **planned** until Kent runs the installer |
| Docker hold | `/etc/systemd/system/docker.service.d/10-data-mount.conf`: `RequiresMountsFor=/data` and `BindsTo=data.mount`. Docker, and with it `vikunja.service` and `transcribe.service` (both `Requires=docker.service`), does not start without `/data`, and stops if `/data` goes away. | the same installer (Tier 0, Kent) | **planned** until Kent runs the installer |
| claude service holds | 17 claude user services carry `ExecStartPre=…/scripts/office2/require-data-mount` as their first start step; `openclaw-gateway` gets it through the drop-in `openclaw-gateway.service.d/data-mount.conf`. The three `*-onfailure` alert emitters carry `ConditionPathIsMountPoint=/data`, so they stand down instead of paging. The list is `scripts/office2/data_mount_policy.json`. | `deploys/queued/data-mount-guard-units.yaml` (felix-deployer) | applied by the pipeline after merge |
| Boot alert | `felix-data-mount-check.timer` (claude user unit, `OnStartupSec=60s`) runs `python3 -m scripts.office2.data_mount_check` once per boot. If `/data` is not a mount point it sends **one** `critical` alert through the felix-alert bus and retries until delivery is confirmed (480 s deadline). | `deploys/queued/data-mount-guard-units.yaml` | applied by the pipeline after merge |

Until Kent runs the installer, the claude-side holds and the alert work but
**Docker is not held and the bare folder is not write-protected**: the
2026-12-07 failure mode (containers writing to the root filesystem) is still
possible.

### What you will see

- **The phone alert**, on the operator-alerts ntfy topic, severity `critical`,
  source `office2/data-mount-check`, title **`office2: /data not mounted after
  boot`**. Its action names the three steps below: the `--report` diagnostic,
  `sudo journalctl -b -u 'systemd-fsck@*'`, and this section. One alert per boot;
  a second boot without the disk sends its own. A duplicate is possible only
  when a delivery attempt was sent but not confirmed and the check retried.
- **Docker inactive** (once the installer has run): `systemctl status docker`
  is inactive, and its journal shows `Dependency failed for` the Docker unit.
  `vikunja.service` and `transcribe.service` are held with it.
- **Held claude services** in `systemctl --user --failed` (as claude). The
  reason is in each unit's log, e.g. `journalctl --user -b -u felix-canary`:

  ```
  held: /data is not mounted (kentonium3/kg-automation#1196); see docs/runbooks/office2-os-maintenance.md
  ```

  Only units whose timer fired during the outage show as failed; a daily or
  weekly service that has not ticked yet is held just the same, and `--report`
  lists it.
- **`openclaw-gateway` fails one step earlier**, with `Failed to load
  environment files`: its host-side `env.conf` drop-in names
  `/data/services/openclaw/secrets/openclaw-gateway.env` as a *required*
  `EnvironmentFile=`, and systemd loads environment files before any
  `ExecStartPre`. It is held all the same (it never starts), `Restart=always`
  retries it every 10 s, and `--report` lists it. Every other held unit reaches
  the guard and shows the `held:` line: `felix-health-check` also has an
  `EnvironmentFile=` on `/data`, but it is optional (`-`-prefixed), so it does
  not stop the start.
- **No per-service pages.** `felix-canary`, `felix-habits-weekly` and
  `felix-openclaw-updates` still trigger their `OnFailure=` emitters, which
  are skipped by their `ConditionPathIsMountPoint=/data` and send nothing.
- **Still up:** sshd, tailscaled, the alert path and anything with no `/data`
  dependency, so you can diagnose remotely. The claude crontab jobs that write
  under `/data` fail with `Operation not permitted` (once the guard is
  installed) and write nothing; the crontab itself is unchanged.

### Diagnose

As claude (`ssh office2-claude`), from the repo checkout:

```
cd ~/kg-automation && python3 -m scripts.office2.data_mount_check --report
```

It prints one JSON object and never emits or writes: `mounted`, `source`,
`docker` (its `ActiveState`, `Result`, `BindsTo`, `RequiresMountsFor`, and
`guarded`: whether docker carries the `/data` dependency, i.e. whether the
installer has run), `held` (every unit in the policy's `hold` and `dropins`
lists with `ActiveState`, `SubState`, `Result`, `ExecMainStatus` and
`NRestarts`), `status_file` (this boot's decision record) and a one-line
`summary`, e.g. `/data is NOT mounted: docker and 18 claude services are held;
see docs/runbooks/office2-os-maintenance.md`.

As kgale (`ssh office2-kgale`), find out why the disk was not mounted:

```
sudo journalctl -b -u 'systemd-fsck@*'
```

```
lsblk -f
```

```
grep /data /etc/fstab
```

```
sudo smartctl -H /dev/sdX
```

The fstab line gives the data disk's UUID; `lsblk -f` maps it to a device
(`sdX`, partition `sdX1`). On 2026-12-07 the fsck journal showed `recovering
journal` and then `Main process exited, code=killed, status=15/TERM`. A SMART
result other than `PASSED` is a hardware problem: stop and take a backup-aware
decision before repairing anything.

### Recover

As kgale, at the console or over `ssh office2-kgale`:

1. **Check and repair the filesystem, only while it is NOT mounted:**
   `sudo fsck -f /dev/sdX1`. Never run fsck on a mounted filesystem.
2. **Mount it:** `sudo mount /data`, then `findmnt /data` to confirm. Mounting
   over the immutable directory works; the guard only refuses new entries in the
   bare folder.
3. **Bring the services back**, either:
   - **reboot** (cleanest): `sudo reboot`. The next boot's check finds `/data`
     mounted and sends nothing; or
   - **start what was held, without a reboot:**
     `sudo systemctl start docker vikunja transcribe`. Start all three:
     `vikunja.service` and `transcribe.service` run `docker compose down` when
     they stop, so their containers do not exist and Docker alone will not bring
     them back. (Starting docker on its own would also try to mount `/data`,
     through `data.mount`; mounting first is clearer.) The claude user services
     resume at their next timer tick, and the gateway restarts itself within
     10 s. Clear the stale failures, as claude: `systemctl --user reset-failed`.
4. **Check**, as claude: the `--report` command above shows `mounted: true` and
   no held unit `failed`; `systemctl --user --failed` is empty; then the
   post-reboot checks in [Post-reboot verification](#post-reboot-verification-agent-read-only).

### After recovery

- `felix-canary`'s crash-loop stage may page **once** for `openclaw-gateway`:
  its restart counter (`NRestarts`) jumped while it retried every 10 s during
  the outage. That is expected, not a new fault.
- The boot alert is **not** in the usual alert-bus ledger under `/data`. The
  check routes its own ledger to the root filesystem, beside its status record,
  so it never writes under the missing mountpoint: as claude, the record is
  `~/.local/state/felix/data-mount-check/last.json` and every delivery attempt
  is in `~/.local/state/felix/data-mount-check/alert-ledger/<date>.jsonl`. (An
  operator-set `FELIX_ALERT_LEDGER_DIR` is respected only when it is outside
  `/data`.)
- If anything landed in the bare `/data` folder (before the guard was
  installed), clean it with the procedure below before installing.

### Unmounting `/data` on purpose

Once the installer has run, `BindsTo=data.mount` means **`umount /data` stops
docker**, and the containers with it (live-restore is off on office2). Stop the
dependents first, deliberately, then unmount:

```
sudo systemctl stop docker.socket docker
```

```
systemctl --user stop openclaw-gateway
```

(the second as claude), then `sudo umount /data`. Stop `docker.socket` too:
otherwise a client connecting to the socket re-starts docker, and starting
docker pulls in `data.mount` and mounts `/data` again. If `umount` says `target is busy`, something still has a file open
under `/data`. Find it with `sudo fuser -vm /data` (or `sudo lsof +f -- /data`),
stop that process or service, and retry. Do **not** use `umount -l` (lazy): it
detaches the path while the holders keep writing to the disk, so the bare folder
looks unmounted when the filesystem is not, and the drill proves nothing. No boot alert is sent for
a deliberate unmount (it is not a boot). Held claude timers that fire while
`/data` is away fail with the `held:` line, which is expected; afterwards follow
**Recover** step 3 and clear them with `systemctl --user reset-failed`.

### Live drill (Kent, at a quiet time; no reboot)

This exercises every layer without a reboot. Do **not** drill by masking
`data.mount` on the kernel command line: `/data` is a hard boot dependency, so
that boot may drop to emergency mode, which is a different failure (and out of
scope, below). Run it only after the installer **and** the pipeline deploy are
in place.

1. **Stop the dependents and unmount.** As kgale:
   `sudo systemctl stop docker.socket docker`; as claude:
   `systemctl --user stop openclaw-gateway`; then, as kgale, `sudo umount /data`.
   If it says `target is busy`, run `sudo fuser -vm /data` (or
   `sudo lsof +f -- /data`) to see what holds it, stop that, and retry. Never
   `umount -l`: a lazy unmount leaves the disk in use behind the bare folder.
2. **Check each layer:**
   - **Write guard.** As kgale, `sudo touch /data/x` fails with `touch: cannot
     touch '/data/x': Operation not permitted`. It fails for root too; that is
     the point.
   - **Docker hold.** `systemctl show docker -p BindsTo,RequiresMountsFor`
     lists `data.mount` and `/data`. Do **not** `start docker` here: starting it
     pulls in `data.mount` and mounts `/data` again, which is the intended
     automatic retry, not a hold.
   - **A held claude service.** As claude, `systemctl --user start
     felix-canary` fails (`Job for felix-canary.service failed because the
     control process exited with error code`), and `journalctl --user -u
     felix-canary -n 5` shows the `held: /data is not mounted …` line. Its
     `OnFailure=` emitter runs and is skipped by its condition: no page.
   - **Diagnostic.** As claude, `cd ~/kg-automation && python3 -m
     scripts.office2.data_mount_check --report`: `mounted` is `false`, docker
     `guarded` is `true`, and `held` lists the 18 units (17 services plus the
     gateway).
   - **One page.** As claude, load the alert topic and run the check past this
     boot's record:

     ```
     cd ~/kg-automation && set -a && . ~/.config/felix/alert-bus/env && set +a && python3 -m scripts.office2.data_mount_check --ignore-boot-record
     ```

     Exactly **one** alert arrives (`office2: /data not mounted after boot`),
     and the printed record shows `"alerted": true` with `"attempts": 1`. The
     `set -a` is needed: the env file is plain `KEY=value`, read by systemd's
     `EnvironmentFile=`; without it the check finds no topic
     (`NTFY_MISSING_TOPIC`) and retries for 8 minutes. Running the unit itself
     (`systemctl --user start felix-data-mount-check`) would **not** page: this
     boot already has a decided record, and the unit does not pass
     `--ignore-boot-record`. The drill run overwrites this boot's record with
     `mounted: false`; the next boot writes a fresh one.
3. **Restore.** As kgale: `sudo mount /data`, then
   `sudo systemctl start docker vikunja transcribe`; as claude:
   `systemctl --user start openclaw-gateway` and `systemctl --user
   reset-failed`. Then the `--report` command shows `mounted: true`, and the
   checks in [Post-reboot verification](#post-reboot-verification-agent-read-only)
   pass.

A note on `--dry-run`: it decides and prints without emitting or writing, and it
reports `would_alert`. Run on a boot that already has a decided record (every
boot, once the timer has run), it prints **that old record** with
`"would_alert": false`, whatever the mount state is now. To see what the check
would decide right now, add `--ignore-boot-record`:
`python3 -m scripts.office2.data_mount_check --dry-run --ignore-boot-record`.

### Cleaning the bare `/data` folder (the 2026-12-07 procedure)

Use this when something was written into the underlying `/data` directory on
the root filesystem while the disk was absent. The installer refuses to install
while that directory is not empty, lists up to 10 entries, and points here.
The underlying directory is hidden while the disk is mounted, so reach it
through a private, non-recursive bind mount of `/`, which shows the root
filesystem only. As kgale:

```
sudo mkdir /run/rootfs
```

```
sudo mount --bind --make-private / /run/rootfs
```

```
stat -c %d / /run/rootfs/data
```

**The two numbers must be equal.** If they differ, `/run/rootfs/data` is the
data disk, not the bare folder: stop, `sudo umount /run/rootfs && sudo rmdir
/run/rootfs`, and do not change or delete anything. Every step below is gated
on this check; if you come back to it later, run the `stat` again first. Then:

```
sudo ls -la /run/rootfs/data
```

Copy anything worth keeping onto the mounted `/data` first (it was written
during the outage and may be real data).

**With the guard installed**, the bare directory is immutable and the removal
would fail with `Operation not permitted`. Lift the attribute through the same
verified bind, after the `stat` check and before removing anything (skip this
if the guard is not installed):

```
sudo chattr -i /run/rootfs/data
```

Remove each stray entry by name:

```
sudo rm -r /run/rootfs/data/<entry>
```

**With the guard installed**, put the attribute back while the bind is still
mounted (`lsattr` must show `i`):

```
sudo chattr +i /run/rootfs/data && lsattr -d /run/rootfs/data
```

Last, clean up the bind:

```
sudo umount /run/rootfs && sudo rmdir /run/rootfs
```

Alternatively run the installer's `--uninstall`, clean up, then install again;
the installer checks that the directory is empty. With the guard installed
nothing should be able to land there, so a non-empty bare folder is itself
worth an issue.

### Installing or removing the guard (Tier 0, Kent)

`setup-data-mount-guard.sh` installs the write guard and the docker drop-in.
It never restarts docker, never edits fstab and never touches the mounted data
disk; docker picks up the hold at its next start. Before changing anything it
checks: root; the tools it needs (`chattr`, `lsattr`, `findmnt`, `mount`,
`umount`, `stat`, `systemctl`, `install`); a trusted checkout (owned by root or
you, not world-writable, not group-writable except by your private group, no
ACL for another user or group, no symlinks, never under `/home/claude`); for an
install, that `/data` is mounted and the underlying directory is empty. It
proves the bind shows the root filesystem (`stat -c %d`) before any attribute
change, and reads every change back. Re-running it changes nothing.

As kgale, from a **fresh clone at the reviewed merge commit, in a directory only
you can write** (never `/home/claude/kg-automation`), with `/data` mounted:

```
sudo bash scripts/system/data-mount-guard/setup-data-mount-guard.sh --dry-run
```

```
sudo bash scripts/system/data-mount-guard/setup-data-mount-guard.sh
```

Confirm with `systemctl show docker -p BindsTo,RequiresMountsFor` (`data.mount`,
`/data`). To remove it:

```
sudo bash scripts/system/data-mount-guard/setup-data-mount-guard.sh --uninstall --dry-run
```

```
sudo bash scripts/system/data-mount-guard/setup-data-mount-guard.sh --uninstall
```

`--uninstall` works whether or not `/data` is mounted (the outage case): it
removes the drop-in, runs `daemon-reload`, checks docker no longer lists it, then
runs `chattr -i` through the verified bind.

Both are **out-of-band changes**: felix-deployer does not see them. When the
script changed something it ends by printing `MANUAL: reset the office2 security
baselines`. Archive the baselines first, then reset, per
[`security-baseline-ops.md`](<./security-baseline-ops.md>) and the
[Security-monitor rebaseline](#security-monitor-rebaseline-agent) section
above. After the install, the agent flips the docker dependency in
`service-inventory.json` from planned to installed.

### Out of scope

- **A boot that drops into emergency mode** (as a hard fstab dependency
  normally would) runs nothing: no service writes, and nothing alerts either.
  The 2026-12-07 boot reached multi-user, which is the case covered here.
- **Why the fsck was killed** on 2026-12-07 is unknown; claude cannot read the
  system journal.

## Related

- [`openclaw-ecosystem-upgrade.md`](<./openclaw-ecosystem-upgrade.md>): sibling
  update-discipline runbook for the OpenClaw layer (npm, not apt).
- [`security-baseline-ops.md`](<./security-baseline-ops.md>): baseline reset
  procedure.
- `CLAUDE.md` → Change Control Guardrails → **Tier 0 hard lock**: why the agent
  never runs the apply.
- Issues: #628 (the update-visibility work this MVP is part of); #1120 (first
  full run, 2026-11-21); #1121 (scheduled post-backup auto-reboot with alert
  mute); #1196 (the `/data` guard, holds and boot alert).
- [`backup-and-recovery.md` § Data-disk absence at boot](<../design/architecture/backup-and-recovery.md#data-disk-absence-at-boot-1196>):
  the architecture view of the `/data` guard.
