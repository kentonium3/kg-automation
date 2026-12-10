---
id: office4-backup-ops
doc_type: runbook
title: office4 Backup Operations
status: active
level: howto
owners: [kent]
audience: agents_and_humans
created: 2026-12-02
last_validated: '2026-12-02'
last_updated: '2026-12-10'
updated_by: '#1205 office4-backup-backoff-alert-01M9EJ9K (retry backoff, nightly missed-run page) + #1181 (real-mount check for /mnt/backups) + office4-scheduled-backup-01M8WD9P (#913)'
tags: [913, 919, 917, 1205]
---

# office4 Backup Operations

The nightly backup for office4, Kent's development machine. It backs up
`/home/kgale` with restic into a repository on office2's backup drive, and
office2's felix-canary watches it. This runbook covers setup, restore, alerts,
key and password rotation, and the known limits.

> **Current state (2026-12-10).** The nightly backup has been live since
> 2026-12-03 and is observed by office2's canary. The retry schedule takes
> effect when the installer is re-run on office4 (#1205).

Design: [office4 Backup Design](<../design/office4-backup.md>) (v0.3). Contract:
`kitty-specs/office4-scheduled-backup-01M8WD9P/contracts/office4-backup-contract.md`
(rev 2). office2's own backup is a different job: see
[Restic Backup Operations](<./restic-backup-ops.md>).

## What it is

```
office4 (kgale, systemd --user timer, 03:30 ±10 min, Persistent)
  office4-backup.service → ~/.local/lib/office4-backup/office4-backup.sh
     │
     │  restic over SFTP, LAN only: Host office2-backup = 192.168.1.158:22
     │  user office4-backup, key ~/.ssh/office4_backup_ed25519
     ▼
office2 sshd ── Match User office4-backup ── chroot /mnt/backups/office4
     ├── /repo   ← encrypted restic repository   (/mnt/backups/office4/repo)
     └── /state  ← last-backup.json, mode 0640    (/mnt/backups/office4/state)
                     │
                     ▼  read every 15 min as claude
              felix-canary (service-inventory entry office4-restic-backup)
                     │
                     ▼  failed / stale / unknown, and missed (by 09:00 ET)
              alert bus (#701) → ntfy → Kent's phone
```

- **Producer** (office4): `scripts/office4/backup/office4-backup.sh`, run as
  `kgale` with no sudo. It backs up `/home/kgale` minus
  `scripts/office4/backup/excludes.txt`, applies retention, runs a weekly
  partial integrity check, and writes a record. office4 never calls the alert
  bus: it is an unmanaged peer ([ADR-0008](<../design/architecture/adr/0008-three-machine-model.md>)).
- **Transport**: a dedicated, SFTP-only, chroot-jailed account
  `office4-backup` on office2's sshd, over the LAN. It does **not** use
  Tailscale SSH, because tailscaled ends tailnet SSH sessions itself and sshd
  rules (chroot, forced command) would never apply. The account is not in the
  Tailscale SSH ACL and has no supplementary groups.
- **Observer** (office2): the existing felix-canary reads the uploaded record
  against the `key_ledger` of the inventory entry `office4-restic-backup`. If
  office4 dies, the record goes stale and the canary still notices.

| Item | Where |
|---|---|
| Producer script (installed) | office4 `~/.local/lib/office4-backup/office4-backup.sh` |
| Exclude list (installed) | office4 `~/.local/lib/office4-backup/excludes.txt` |
| Units | office4 `~/.config/systemd/user/office4-backup.{service,timer}` |
| Local record | office4 `~/.local/state/office4-backup/last-backup.json` |
| restic password | office4 `/etc/restic/office4-password` (`root:kgale 0640`); a copy is in 1Password |
| Backup SSH key | office4 `~/.ssh/office4_backup_ed25519` (no passphrase, 0600) |
| SSH client stanza | office4 `~/.ssh/config`, between `# >>> office4-backup >>>` markers |
| Repository | office2 `/mnt/backups/office4/repo` (`sftp:office2-backup:/repo` from office4) |
| Observed record | office2 `/mnt/backups/office4/state/last-backup.json` |
| sshd drop-in | office2 `/etc/ssh/sshd_config.d/20-office4-backup.conf` |
| Account key | office2 `/home/office4-backup/.ssh/authorized_keys` (outside the jail) |

**Unit behaviour** (`office4-backup.service`): `Type=oneshot`,
`TimeoutStartSec=3h`, `Restart=on-failure` after 15 minutes, at most 3 starts in
6 hours, `Nice=10`, idle I/O class. The unit sets `PATH` and `HOME` itself. It
has **no** `network-online.target` dependency, because that target does not
exist in the user manager: a run that starts before the network is up exits 2
(`repo_unreachable`) and the restart retries it.

### Retry schedule (#1205)

The repo unit retries a failed run with growing waits. This takes effect when
the installer is re-run on office4 (#1205); until then the installed unit keeps
the single 15-minute wait and 3 starts in 6 hours described above.

- **Waits**: about 15, 25, 42, 71 and 120 minutes. systemd interpolates them
  exponentially from `RestartSec=15min` to `RestartMaxDelaySec=2h` over
  `RestartSteps=4`.
- **At most 6 attempts per night when attempts fail in under about 2.6 h**
  (the scheduled run plus 5 retries), which covers office2 being unreachable.
  systemd has no retry-count setting, so the cap is the start limit:
  `StartLimitBurst=6` within `StartLimitIntervalSec=22h30min`, a fixed window
  from the night's first start. Attempts that fail near the 3 h timeout keep
  retrying (see Known limits).
- **Why 22 h 30 min.** The window counts monotonic time and must close before
  the next night's first start. On the spring DST night consecutive starts are
  only 22 h 50 min apart (03:40 EST to 03:30 EDT); 22 h 30 min keeps a
  20-minute margin. A longer window would make systemd *refuse* the next
  night's run after a fully failed night.
  `tests/office4/backup/test_retry_schedule.py` pins this.
- When office2 is unreachable each attempt ends within about 7 minutes, so the
  sixth start is at about 08:15 typically and before about 08:50 at worst,
  ahead of office2's 09:00 check.

Install, then check the values (read-only):

```bash
bash ~/repos/kg-automation/scripts/office4/backup/install-office4-backup.sh
```

```bash
systemctl --user show office4-backup.service -p RestartUSec,RestartSteps,RestartMaxDelayUSec,StartLimitBurst,StartLimitIntervalUSec
```

Expected: `RestartUSec=15min`, `RestartSteps=4`, `RestartMaxDelayUSec=2h`,
`StartLimitBurst=6`, `StartLimitIntervalUSec=22h 30min`.

**After a fully failed night**, systemd refuses a manual start within the
window (`start-limit-hit`). Clear it first:

```bash
systemctl --user reset-failed office4-backup.service
```

**What one run does**, in order:

1. Preflight: the password file is readable; office2 answers over SFTP; stale
   restic locks are removed (`restic unlock`, never `--remove-all`); the
   repository opens. An unreadable password file, an unreachable office2 or a
   repository that will not open exits 2. An `unlock` failure is only logged;
   the repository-open check that follows then decides.
2. `restic backup /home/kgale --host Office4 --exclude-file excludes.txt
   --one-file-system --exclude-caches`. An exit code other than 0 or 3 is
   `backup_failed`. So is exit 0 or 3 when the run reports no snapshot id.
   Exit 3 means restic made the snapshot but could not read some files. The
   snapshot is kept and steps 3 to 5 still run, but the run ends
   `backup_incomplete` and exits 1, so systemd shows it failed. The record's
   `unreadable_count` says how many items restic could not read.
3. `restic forget --host Office4 --group-by host --keep-daily 7 --keep-weekly 4
   --keep-monthly 6 --keep-yearly 1 --prune`.
4. `restic check --read-data-subset=n/8` on Sundays, or when the last passing
   check is missing or older than 7 days. The subset rotates by ISO week, so
   every data pack is read once every 8 weeks. After a failed check, the next
   run reads **all** data (`restic check --read-data`), because a different
   subset could pass while the damaged pack is still there. Only that full
   check can set `integrity_check_passed` back to `true`.
5. Measure the snapshot count, the repository size and the free space on
   office2's drive.
6. On **every** exit, write the local record and upload it: `put` to
   `/state/last-backup.json.tmp`, `chmod 640`, then an atomic `rename`.

## Setup

Run once, in this order. Kent runs the office2 step (Tier 0: a new account and
an sshd change). An agent on office4 runs the rest as `kgale`. office4 needs a
`kg-automation` checkout at the merged `main`.

**1. Agent: merge to `main`.** The inventory entry lands at `status: planned`,
so the canary does not probe it yet.

**2. Agent, office4: create the backup key** (no passphrase, because the run
is unattended):

```bash
ssh-keygen -t ed25519 -N '' -C office4-backup -f ~/.ssh/office4_backup_ed25519
```

Print the public key for Kent. It is a public key, not a secret:

```bash
cat ~/.ssh/office4_backup_ed25519.pub
```

**3. Kent, office2 (`ssh office2-kgale`): create the account and the jail.**
The script and the sshd drop-in must sit in the same directory. Get them there
one of two ways:

- **A. From office2's own checkout** (Kent, on office2 as kgale):

  ```bash
  git -C ~/repos/kg-automation pull
  ```

  ```bash
  cd ~/repos/kg-automation/scripts/office2/office4-backup-access
  ```

- **B. Copied from office4.** Kent runs this on office4 (agents never use the
  `office2-kgale` alias):

  ```bash
  scp -r ~/repos/kg-automation/scripts/office2/office4-backup-access office2-kgale:
  ```

  Then, on office2 as kgale:

  ```bash
  cd ~/office4-backup-access
  ```

Either way, the commands below run from that directory, where the script and
`20-office4-backup.conf` sit side by side. Preview first. `--dry-run` prints
every step and changes nothing:

```bash
sudo bash setup-office4-backup-account.sh --dry-run "<pubkey line>"
```

Then run it for real:

```bash
sudo bash setup-office4-backup-account.sh "<pubkey line>"
```

`<pubkey line>` is the whole `ssh-ed25519 AAAA… office4-backup` line from
step 2, in double quotes as one argument. The script refuses anything other
than a single `ssh-ed25519` line, and refuses to run unless the ext4 backup
drive is really mounted at `/mnt/backups` (an automount trigger alone does not
count, #1181). Each step prints itself and checks current state first, so a re-run
is safe. It:

- creates the system account `office4-backup` (`nologin`, home
  `/home/office4-backup`, own group only);
- sets `/mnt/backups` to `root:secondbrain 0750` (sshd requires a root-owned
  chroot parent; `claude` keeps read access, and full write inside its own
  `restic-repo`);
- creates the jail `/mnt/backups/office4` (`root:root 0755`), `state/`
  (`office4-backup:claude 2750`) and `repo/` (`office4-backup:office4-backup
  0700`), moving the interim repository `/mnt/backups/office4-restic` into
  `repo/` if `repo/` does not exist yet;
- installs the sshd drop-in, checks it with `sshd -t` and
  `sshd -T -C user=office4-backup,host=office4,addr=192.168.1.97`, and
  reloads `ssh` if it is active (on Ubuntu 24.04 it is, and the script says
  `ssh.service reloaded`);
- writes the key as the account's only `authorized_keys` line, **last**, so
  the key is never authorised before the jail that confines it is checked.

If either check fails, the script puts things back and exits non-zero without
reloading `ssh`. A drop-in it replaced is restored from
`/etc/ssh/sshd_config.d/20-office4-backup.conf.prev`; an identical drop-in is
left alone; a drop-in it added is removed. The previous key stays only when a
previous drop-in was kept or restored. With no drop-in to restore, an existing
`authorized_keys` is removed, so no key is left authorised without the jail.
Fix the reported problem and re-run.

**Do not reset the security-monitor baselines** after this step. See
[What never to do](#what-never-to-do).

**4. Agent, office4: install the client side.**

```bash
bash ~/repos/kg-automation/scripts/office4/backup/install-office4-backup.sh
```

It refuses to run as root. It:

- compares office2's ed25519 host-key fingerprint in `~/.ssh/known_hosts` (for
  `192.168.1.158`) with the one office2 reports over the tailnet, and stops on a
  mismatch;
- keeps the existing backup key (it only creates one if none exists);
- writes the `Host office2-backup` stanza at the **top** of `~/.ssh/config`
  between marker comments, replacing any earlier copy wherever it is. OpenSSH
  uses the first value it finds, so a stanza after an existing `Host *` would
  lose to it. The block ends with `Host *`, so whatever follows it, including
  global settings and `Include` lines that used to open the file, still
  applies to every host. Before changing the file it saves a copy as
  `~/.ssh/config.bak-office4-backup-<UTC time>`. It refuses, changing nothing,
  if the file has a `# >>> office4-backup >>>` line with no matching
  `# <<< office4-backup <<<` line;
- checks the effective settings with `ssh -G office2-backup` (host
  `192.168.1.158`, user `office4-backup`, the backup key only, strict host-key
  checking, batch mode). On a mismatch it puts the saved copy back and stops;
- installs the script, the exclude list and the two units, and runs
  `systemctl --user daemon-reload`;
- creates `~/.local/state/office4-backup` (0700);
- **does not enable the timer.**

If it reports no `ED25519` entry for `192.168.1.158`, add one and re-run. The
installer then checks it against the tailnet value, so a wrong key is still
caught:

```bash
ssh-keyscan -t ed25519 192.168.1.158 >> ~/.ssh/known_hosts
```

**5. Agent, office4: verify the access.**

```bash
bash ~/repos/kg-automation/scripts/office2/office4-backup-access/verify-office4-backup-access.sh
```

All 8 checks must print `PASS`:

1. the jail root lists exactly `repo` and `state`;
2. `ssh office2-backup <command>` runs nothing: it tries to create a marker
   at both `/state/<name>` (inside the jail) and
   `/mnt/backups/office4/state/<name>` (outside it), and checks as `claude`
   that neither file exists;
3. `ssh -tt office2-backup` gives no shell;
4. `cd /..` stays inside the jail;
5. `ls /mnt` fails;
6. a port forward is refused by the server: the output must say
   `administratively prohibited`. An authentication or connection failure, or
   a forward that was allowed but could not connect, is a `FAIL`;
7. a file uploaded to `/state` is `0640` and readable as `claude`;
8. `claude` can still write `/mnt/backups/restic-repo` (office2's own backup).

If the jail is unreachable, every check fails. Fix the reachability first.

**6. Agent, office4: run the first backup through the unit.**

```bash
systemctl --user start office4-backup.service
```

The command returns when the run ends. Then check:

```bash
systemctl --user status office4-backup.service
```

```bash
journalctl --user -u office4-backup.service -n 50
```

```bash
jq . ~/.local/state/office4-backup/last-backup.json
```

The run should exit 0, and the record should show `failure_reason: null`,
`upload_ok: true`, `restic_exit_code` 0 and `prune_exit_code` 0.

**Check `snapshot_count` before going on.** It can be 1 after this run. The
script runs `forget --keep-daily 7` before it counts, and that keeps one
snapshot per local calendar day, so a run on 2026-12-02 (the interim
snapshot's own day) removes `dcea691c` and leaves only the new snapshot. With a
count of 1 the canary reads the `snapshot_count` rule as failed. **Do not
activate (step 7) until a record shows `snapshot_count` of 2 or more.** That
normally means the second night's run, or the first run on a later day than
2026-12-02. Re-run the checks in this step on that record.

On office2:

```bash
ssh office2-claude 'stat -c "%a %U:%G" /mnt/backups/office4/state/last-backup.json'
```

Expect `640 office4-backup:claude`.

While the entry is `planned` the canary skips it, so `scripts.canary.run
--dry-run` does not judge it. To get the canary's verdict before activation,
run the activation verifier against a temporary inventory copy with the entry
set to `active`. In an `ssh office2-claude` session:

```bash
cd /home/claude/kg-automation
```

```bash
jq '.services |= map(if .name == "office4-restic-backup" then .status = "active" else . end)' docs/design/architecture/data/service-inventory.json > /tmp/inventory-office4-active.json
```

```bash
python3 scripts/deploy/verify-office4-backup-observed.py --apply --inventory /tmp/inventory-office4-active.json
```

Expect `APPLY: OK office4-restic-backup: active, targeted, record readable,
canary outcome 'healthy'`. Delete the temporary file afterwards.

**7. Lead agent: activate.** Only after step 6 passes with `snapshot_count` of
2 or more. In **one** small commit to `main`:

- flip the inventory entry `office4-restic-backup` from `planned` to `active`;
- queue the verification manifest `deploys/queued/office4-backup-observed.yaml`.
  It does not exist until then; the lead writes it in this commit. Its job is
  verification only: it runs `scripts/deploy/verify-office4-backup-observed.py
  --apply` on office2 and changes nothing. Nothing queues it automatically.

Then, on office4:

```bash
systemctl --user enable --now office4-backup.timer
```

```bash
systemctl --user list-timers office4-backup.timer
```

Once the commit is on `main`, felix-deployer applies the queued manifest
within about 5 minutes. The verifier checks that the entry is active, that the
canary has a target for it, that `claude` can read the record, and that the
canary reads it healthy. Confirm it applied: the manifest moves to
`deploys/applied/` (as `<NNNN>-office4-backup-observed.yaml`) after the
deployer's next pull. If it stays in `deploys/queued/` or the deployer sends a
failure alert, read the verifier's one-line output in the deployer's record and
fix the cause before relying on the canary.

**8. Agent: restore test.** Restore a known file from the step-6 snapshot to
scratch and compare it with the original. See [Restore](#restore).

**9. Agent: alert proof.** Per-rule fixtures run in CI. On office2, a canary
check against a **copied and mutated** record proves the live path. Never break
the production backup to prove an alert.

**10. Three nights later:** confirm three new timer-driven snapshots, and that
nothing on office4 sends backup traffic as `claude`: the SSH config and the
units name only `office2-backup`.

## Restore

The repository is encrypted. Every restore needs the restic password, from
`/etc/restic/office4-password` on office4 or from 1Password.

### From office4

List the snapshots:

```bash
restic -r sftp:office2-backup:/repo --password-file /etc/restic/office4-password snapshots --host Office4
```

Pick a snapshot id from the list. Use the id, not `latest`: the interim
snapshot is in a different path group.

Browse one:

```bash
restic -r sftp:office2-backup:/repo --password-file /etc/restic/office4-password ls <id> /home/kgale/<dir>
```

Restore one path to scratch (never straight over the original):

```bash
restic -r sftp:office2-backup:/repo --password-file /etc/restic/office4-password restore <id> --target ~/restore-scratch --include /home/kgale/<path>
```

The file lands at `~/restore-scratch/home/kgale/<path>`. Compare it, then copy
it into place by hand:

```bash
cmp ~/restore-scratch/home/kgale/<path> /home/kgale/<path>
```

### Everything, to a new disk

Mount the new disk (for example at `/mnt/newhome`), then:

```bash
restic -r sftp:office2-backup:/repo --password-file /etc/restic/office4-password restore <id> --target /mnt/newhome
```

The tree lands under `/mnt/newhome/home/kgale/`. Excluded paths (caches,
`node_modules`, `.venv`, models, Downloads and the rest of `excludes.txt`) are
not in the backup and must be rebuilt.

### If office4 is gone

The password is in 1Password. There are two ways in.

**A. From another machine.** Install restic and put the password in a file
with mode 0600, outside any synced or backed-up folder. The account accepts
only the key in its `authorized_keys`, which was office4's. Kent re-runs the
setup script on office2 with the new machine's public key; this replaces the
old key, which is what you want when office4 is lost. Then add a stanza like
office4's to the new machine's `~/.ssh/config` (`Host office2-backup`,
`HostName 192.168.1.158`, `User office4-backup`, the new key) and use the same
commands as above. This path needs the LAN; the account is not reachable over
the tailnet. Delete the password file when you are done.

**B. On office2 directly, as kgale.** The repository is `0700
office4-backup`, so this needs sudo:

```bash
sudo restic -r /mnt/backups/office4/repo snapshots --host Office4
```

```bash
sudo restic -r /mnt/backups/office4/repo restore <id> --target /data/restore-office4 --include /home/kgale/<path>
```

restic prompts for the password. Only read and restore as root: never run
`backup`, `forget`, `prune` or `check` as root here. Afterwards, make sure root
left nothing behind in the repository that `office4-backup` cannot write:

```bash
sudo find /mnt/backups/office4/repo ! -user office4-backup -print -quit
```

If it prints a path, re-run the setup script (it fixes ownership), or run
`sudo chown -R office4-backup:office4-backup /mnt/backups/office4/repo`.

## Alert meanings

The canary reads the record every 15 minutes. Outcomes:

- **Unhealthy** (ledger outcome `failed`, or `stale` when the snapshot time ages
  out): an ERROR page on the next tick, repeated every 6 hours while it lasts.
- **Unknown**: recorded at once, but a WARN page only after it persists past the
  canary's 6-hour window.

| Rule (record key) | Fires when | What it means | What to do |
|---|---|---|---|
| `snapshot_timestamp_utc` (freshness anchor, 28 h) | no new snapshot for more than 28 hours | office4 is off or asleep, the timer is disabled, the run keeps failing before upload, or office2 cannot be reached. When office2 is unreachable nothing new can arrive, so this is the only signal, and it is bounded at 28 hours after the last good snapshot. | On office4: `systemctl --user list-timers office4-backup.timer`, `journalctl --user -u office4-backup.service -n 100`, and the local record's `failure_reason` and `upload_ok`. |
| `restic_exit_code` (good: 0) | the backup failed, could not read some files (3), or was never reached (127) | Read `failure_reason` (table below). office4 accepts only 0, unlike office2's backup: office4's backup set has no expected unreadable files, so exit 3 means a real gap in the snapshot. | Follow the cause code. |
| `prune_exit_code` (good: 0) | retention failed, or never ran (127) | The backup may be fine, but old snapshots are not being removed. Exit 3 is **not** good here. | Check the journal. A stale lock clears on the next run. Run the `forget` line from [What it is](#what-it-is) by hand on office4 to see the error. |
| `integrity_check_passed` (good: true, null) | `restic check` failed | Some repository data is damaged or missing. The value stays `false` until a check passes. | On office4: `restic -r sftp:office2-backup:/repo --password-file /etc/restic/office4-password check --read-data`. Look at office2's drive health (`dmesg`, SMART). Do not prune by hand until it passes. |
| `last_integrity_check_utc` (9 days) | no passing check for more than 9 days | The weekly check has stopped running or keeps failing. | Check the journal for `restic check` lines. A Sunday run, or any run after a failed check, retries it. |
| `snapshot_count` (at least 2) | fewer than 2 `Office4` snapshots | The repository was wiped or re-created. | Stop and investigate before the next run. List snapshots; check `/mnt/backups/office4/repo` on office2. `null` (could not count) reads **unknown**, not unhealthy. |
| `files_processed` (at least 1) | the snapshot holds no files | The source path or the exclude list is wrong. | Check `excludes.txt` and the installed copy. |
| `source_roots_present` (true) | `/home/kgale` is not in the snapshot | The script backed up the wrong path. | Check `OFFICE4_BACKUP_SOURCE` and the unit's environment. |
| `repo_fs_free_bytes` (at least 50 GiB) | office2's backup drive has under 50 GiB free, or free space could not be measured | The drive is filling. `null` is **unhealthy** on purpose: it means office2 could not be reached for the measurement. | `ssh office2-claude df -h /mnt/backups`. Look at both repositories' sizes. |
| `producer`, `schema_version` | the record is not from this producer, or its schema changed | The record and the inventory disagree. | Compare the installed script with the repo copy; re-run the installer. |
| record missing, unreadable or not JSON | — | **unknown**. Usually a permissions or upload fault: the record must be `0640` with group `claude`. | On office2: `ls -l /mnt/backups/office4/state/`. Re-run the access verifier. |

The cause code in `failure_reason` is added to the alert text. It never decides
health on its own.

### The missed-run page (`office4-restic-backup-nightly`, #1205)

**"office4-restic-backup-nightly health: missed"** (ERROR) means no record at
all has arrived from office4 since 03:20 ET that day, judged at 09:00 ET (the
canary's next 15-minute tick after it). It pages once per night, under its own
dedup key, separate from the component's own `failed` and `stale` alerts.

- **How it differs.** `failed` means a record arrived and reports a failure:
  office4 reached office2, and the cause code says why. `stale` means the last
  good snapshot is more than 28 hours old. `missed` means nothing arrived, so
  office4 either could not reach office2 or was off. A night whose record
  arrived but reports a failure does not page `missed`; the `failed` alert owns
  it.
- **Check first**:
  1. office2 is reachable over the LAN from office4: `sftp office2-backup`.
  2. office2's LAN address is still the `.158` reservation (#1202): `ssh
     office2-claude 'ip -4 addr show enp3s0'`. If not, see Known limits below.
  3. office4 was awake overnight: `journalctl --user -u office4-backup.service
     --since today` shows the attempts.
- **Recovered.** When a record for that night arrives (a late retry, a manual
  run, or the next night's run), the canary sends the standard INFO
  "office4-restic-backup-nightly health: recovered".
- A record that exists but cannot be read does not change this page; the
  component's own check reports it as unknown.

| `failure_reason` | Plain meaning | What to do |
|---|---|---|
| `password_unreadable` | the restic password file could not be read | `ls -l /etc/restic/office4-password` should show `root:kgale 0640`. |
| `repo_unreachable` | office2's backup account or repository could not be reached | `sftp office2-backup` from office4. Check the LAN, office2's sshd, the key, and that the backup drive is really mounted on office2: `ssh office2-claude 'stat /mnt/backups/. >/dev/null; findmnt -n -t ext4 --mountpoint /mnt/backups'` must print a line (an automount trigger alone shows nothing here; #1181). If it is empty, see [restic-backup-ops § Backup drive missing](<./restic-backup-ops.md#backup-drive-missing-mntbackups-not-mounted>). A run that starts before the network is up hits this and is retried after 15 minutes. |
| `repo_inaccessible` | the repository was reached but would not open | Wrong password, or a missing or damaged repository. Check `/mnt/backups/office4/repo` on office2, and that the password matches 1Password. |
| `backup_failed` | `restic backup` failed, or exited 0 or 3 without naming a snapshot | Read the journal for restic's error. |
| `backup_incomplete` | some files could not be read; the snapshot is incomplete (restic exit 3). The record's `unreadable_count` gives how many. | Run the backup by hand (`systemctl --user start office4-backup.service`), then read restic's `error` lines in `journalctl --user -u office4-backup.service -n 100`. Each names a path. Fix its permissions, or add it to `excludes.txt` if it should not be backed up. |
| `unclassified` | the script stopped early for another reason, including being stopped or timing out | Read the journal. A run killed with `SIGKILL` writes no record; the freshness rule catches that. |

## Rotate the restic password

Run on office4. Changing the password file needs sudo, which Kent runs.

1. Write the new password to a temporary file with mode 0600 (for example
   `~/new-restic-password`). Never echo it on a command line.
2. Add it as a new key:

   ```bash
   restic -r sftp:office2-backup:/repo --password-file /etc/restic/office4-password key add --new-password-file ~/new-restic-password
   ```

3. Check that the new password opens the repository:

   ```bash
   restic -r sftp:office2-backup:/repo --password-file ~/new-restic-password snapshots --host Office4
   ```

4. Kent replaces the password file, keeping `root:kgale 0640`:

   ```bash
   sudo install -o root -g kgale -m 0640 ~/new-restic-password /etc/restic/office4-password
   ```

5. Update the 1Password item.
6. Remove the old key. List the keys with the new password; the one in use is
   marked `*`. Remove the other one:

   ```bash
   restic -r sftp:office2-backup:/repo --password-file /etc/restic/office4-password key list
   ```

   ```bash
   restic -r sftp:office2-backup:/repo --password-file /etc/restic/office4-password key remove <old-key-id>
   ```

7. Delete `~/new-restic-password`, and run `systemctl --user start
   office4-backup.service` to confirm a clean run.

## Rotate the SSH key

1. On office4, move the old key aside (`~/.ssh/office4_backup_ed25519` and
   `.pub`). Backups fail with `repo_unreachable` until step 3, so do the steps
   in one sitting.
2. Re-run the installer. With no key present, it creates a new one and prints
   the public key:

   ```bash
   bash ~/repos/kg-automation/scripts/office4/backup/install-office4-backup.sh
   ```

3. Kent re-runs the setup script on office2 with the new public key
   ([Setup](#setup) step 3). It replaces the `authorized_keys` line.
4. Run the access verifier, then a backup through the unit (setup steps 5
   and 6).
5. Delete the old key files.

## Change the exclude list

Edit `scripts/office4/backup/excludes.txt` and the matching `backup_excludes`
list in the `office4-restic-backup` inventory entry (a test checks that they
match, and another fails if the list excludes a protected path such as
`.ssh`, `.config/secrets`, `.claude` or `repos`). Merge, pull on office4, and
re-run the installer to copy the new list into place.

This is safe. Retention groups snapshots by host (`--group-by host`), not by
host and path set, so a changed source set never strands old snapshots outside
retention. See design D3.

## Known limits

- **office4 can delete its own backups.** The account can delete anything it
  can write, so a compromised office4 could remove the repository. An
  append-only server (restic rest-server) is the upgrade path; it was not
  chosen for now because it adds an office2 service and port.
- **The backup is not off-site.** The repository is on office2's USB drive in
  the same house as office4. Off-site copies are #919.
- **Nothing monitors the sshd drop-in or the account's key.** The security
  monitor does not fingerprint `/etc/ssh/sshd_config.d/`, `/etc/passwd` or the
  `office4-backup` `authorized_keys`. A change to any of them raises no drift.
  This gap is recorded in
  [security-posture](<../design/architecture/security-posture.md>).
- **Wired to the LAN.** The backup only runs when office4 can reach
  `192.168.1.158`. Away from the LAN, runs fail with `repo_unreachable` and the
  freshness rule pages after 28 hours.
- **office2's `.158` is a router DHCP reservation**, not set on office2 (Fios
  G1100 entry `office2-ethernet`, MAC `34:17:eb:ca:86:99`). If it is lost (router
  swap or reset, new NIC), office2 takes another lease and every run fails with
  `cannot reach office2-backup over SFTP`. Seen 2026-12-08/09 (#1202). To
  recover: check office2's wired address (`ssh office2-claude 'ip -4 addr show
  enp3s0'`). If it is not `.158`, re-create the reservation, then on office2 run
  `sudo networkctl reconfigure enp3s0`; `networkctl renew` kept the old address.
  Then run the backup once by hand (`systemctl --user start
  office4-backup.service`) so the canary clears before the nightly run. Do not
  point `office2-backup` at the new address: the reservation is the fix.

- **Retry schedule limits (#1205):**
  - A late boot catch-up run (office4 off at 03:30, catch-up after about
    05:00) starts its window late. If the catch-up uses all six attempts,
    systemd *refuses* the next night's scheduled run (`start-limit-hit`); the
    night after runs normally. office2 pages each missed morning. To recover,
    run `systemctl --user reset-failed office4-backup.service`.
  - Slow failures (a backup that starts and then dies) can push retries past
    09:00. The missed page still fires if no record has arrived since 03:20
    ET; if an earlier failed attempt already uploaded tonight's record, the
    nightly key reads healthy and the component's `failed` alert covers it.
  - Runs that fail just before the 3 h timeout (over about 2.65 h each time)
    outrun the window, so retries continue about every 5 h until a run
    succeeds or Kent intervenes. office2 pages at 09:00 if no record has
    arrived since 03:20 ET; otherwise the `failed` alert covers it.
  - Suspend during backoff pauses the restart timer, so retries finish later.
  - A retry still running at 09:00 gets the missed page if no record has
    arrived since 03:20 ET, then a recovered notice when it succeeds. If an
    earlier failed attempt already uploaded tonight's record, there is no
    missed page; the `failed` alert covers it.

## What never to do

- **Never reset the security-monitor baselines for this change.** The account,
  the drop-in and the key change nothing the monitor fingerprints, so there is
  no drift to clear. A reset would only destroy evidence. The mission's merge
  records `Rebaseline: not required`.
- **Never run `restic unlock --remove-all`** while a backup might be running
  (`systemctl --user is-active office4-backup.service`). The script already
  removes stale locks on every run.
- **Never point office4 at office2's own repository**
  (`/mnt/backups/restic-repo`). The two repositories stay separate: separate
  passwords, separate retention, no shared damage.
- **Never add `office4-backup` to the Tailscale SSH ACL or to any group.** Over
  the tailnet, sshd's jail does not apply.
- **Never run the producer with sudo or as root.**
