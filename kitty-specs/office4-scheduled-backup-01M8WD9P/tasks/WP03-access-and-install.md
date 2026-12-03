---
work_package_id: WP03
title: Access account, install and verify scripts
dependencies: []
requirement_refs:
- FR-002
- FR-010
- C-003
- SC-004
- SC-005
planning_base_branch: feat/office4-scheduled-backup
merge_target_branch: feat/office4-scheduled-backup
branch_strategy: Planning artifacts for this mission were generated on feat/office4-scheduled-backup. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/office4-scheduled-backup unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-office4-scheduled-backup-01M8WD9P
base_commit: f3951df9f662a79d46a1234da32f3d9dbfee5948
created_at: '2026-12-02T22:40:13.052631+00:00'
subtasks:
- T012
- T013
- T014
- T015
- T016
phase: Access
history:
- at: '2026-12-02T22:40:00Z'
  actor: claude-code
  action: Prompt generated via spec-kitty-tasks
agent_profile: python-pedro
authoritative_surface: scripts/office2/office4-backup-access/
create_intent:
- scripts/office2/office4-backup-access/20-office4-backup.conf
- scripts/office2/office4-backup-access/setup-office4-backup-account.sh
- scripts/office2/office4-backup-access/verify-office4-backup-access.sh
- scripts/office4/backup/install-office4-backup.sh
- tests/office2/office4_backup_access/__init__.py
- tests/office2/office4_backup_access/conftest.py
- tests/office2/office4_backup_access/test_sshd_dropin.py
- tests/office2/office4_backup_access/test_setup_account.py
- tests/office2/office4_backup_access/test_verify_access.py
- tests/office2/office4_backup_access/test_install_office4.py
execution_mode: code_change
owned_files:
- scripts/office2/office4-backup-access/20-office4-backup.conf
- scripts/office2/office4-backup-access/setup-office4-backup-account.sh
- scripts/office2/office4-backup-access/verify-office4-backup-access.sh
- scripts/office4/backup/install-office4-backup.sh
- tests/office2/office4_backup_access/__init__.py
- tests/office2/office4_backup_access/conftest.py
- tests/office2/office4_backup_access/test_sshd_dropin.py
- tests/office2/office4_backup_access/test_setup_account.py
- tests/office2/office4_backup_access/test_verify_access.py
- tests/office2/office4_backup_access/test_install_office4.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile

Use the /spk-charter-profile-load skill to load the frontmatter profile (`python-pedro`) before parsing the rest of this prompt. Load charter context for implement. Respect user/global rules and work only in the workflow-generated lane workspace.

## Objectives & Success Criteria

Author every script the rollout needs:
- the Tier 0 account setup **Kent** runs on office2;
- the sshd drop-in it installs;
- the access verifier the lead runs from office4;
- the office4 installer the lead runs as kgale.

All of them are tested against **fake** system commands.

⛔ **Never execute any of these scripts against a real host, and never run `sudo`, `ssh office2-*` or `systemctl` for real in this WP.** Tier 0 belongs to Kent (CLAUDE.md, C-003). Tests drive the scripts with fakes on PATH and `tmp_path` roots.

**Authoritative design**: contract rev 2 §4, plus `data-model.md` rev 2 ("access account", "office4 SSH client stanza").

Done when `python3 -m pytest tests/office2/office4_backup_access -q`, `make test`, `bash -n` and `shellcheck` (if installed) are clean on all three shell scripts, and diff-scoped ruff is clean.

## Context

- office2's sshd: OpenSSH 9.6p1. `ssh.service` is active and socket-started on Ubuntu 24.04. Port 22 is reachable on the LAN at `192.168.1.158`. `PasswordAuthentication no`. Drop-ins live in `/etc/ssh/sshd_config.d/` (today: `10-felix-hardening.conf`, `50-cloud-init.conf`), and a `Match` block in `20-*.conf` does not swallow `50-cloud-init.conf` (verified in review with `sshd -T`).
- The jail parents must be root-owned and not group- or world-writable. Today `/mnt/backups` is `claude:secondbrain 0770`; it becomes `root:secondbrain 0750`. office2's own backup writes only inside `/mnt/backups/restic-repo` (`claude`, 0700).
- The interim repository is at `/mnt/backups/office4-restic` (`claude`-owned); it moves to `/mnt/backups/office4/repo`.
- **Scripts are made executable in git:** `git update-index --chmod=+x`, because `git add` clobbers chmod.

## Subtasks

### T012 — sshd drop-in

`scripts/office2/office4-backup-access/20-office4-backup.conf`, exactly the contract §4 block. Test `test_sshd_dropin.py`:
- every required directive is present with the exact value;
- `Match User office4-backup` is the only Match;
- no directive appears before the `Match` (it would apply globally).

If `sshd` is installed locally, also run `sshd -t -f <tmp main config including the drop-in>` as a skip-if-absent test. Skip it when not root, since sshd needs host keys; use `-T` with a temp host key if feasible.

### T013 — `setup-office4-backup-account.sh` (Tier 0, Kent-run)

Usage: `sudo bash setup-office4-backup-account.sh "<ssh-ed25519 public key line>"`. It is idempotent and prints every step before doing it. With `--dry-run` it prints the steps and changes nothing; tests use this, plus fakes. Root paths are overridable through environment variables for tests (`O4B_ROOT=/` by default; tests point it at `tmp_path`).

Steps:
1. Refuse unless running as root, or under the test override.
2. Refuse unless `mountpoint -q /mnt/backups`.
3. Validate that the argument is a single `ssh-ed25519` public key line, with no options prefix.
4. `useradd --system --create-home --home-dir /home/office4-backup --shell /usr/sbin/nologin --user-group office4-backup`, if absent.
5. `/home/office4-backup/.ssh` mode 0700 and `authorized_keys` 0600, both owned by `office4-backup`. Write the key line, replacing any previous content (idempotent).
6. `chown root:secondbrain /mnt/backups; chmod 0750 /mnt/backups`.
7. `install -d -o root -g root -m 0755 /mnt/backups/office4`; `install -d -o office4-backup -g claude -m 2750 /mnt/backups/office4/state`.
8. If `/mnt/backups/office4/repo` is absent and `/mnt/backups/office4-restic` exists: `mv` it. Otherwise create an empty `repo` (`install -d -o office4-backup -g office4-backup -m 0700`). Never overwrite an existing `repo`. Then `chown -R office4-backup:office4-backup /mnt/backups/office4/repo`.
9. `install -m 0644 -o root -g root 20-office4-backup.conf /etc/ssh/sshd_config.d/`.
10. Run `sshd -t`. On failure, **remove the drop-in** and exit non-zero.
11. Run `sshd -T -C user=office4-backup,host=office4,addr=192.168.1.97`. Assert the output contains `chrootdirectory /mnt/backups/office4` and `forcecommand internal-sftp -u 0027`; on failure, remove the drop-in and exit non-zero.
12. If `systemctl is-active --quiet ssh`, run `systemctl reload ssh`.
13. Print the next step: run the verifier from office4.

Every step guards on state, so a re-run is safe.

### T014 — `verify-office4-backup-access.sh` (run from office4)

Run the 8 checks of contract §4, each printing PASS or FAIL; exit non-zero if any fails. Hosts come from environment variables (`O4B_SFTP_HOST=office2-backup`, `O4B_AGENT_HOST=office2-claude`).

- **Check 2** must assert that no command ran. Use a remote marker, for example `ssh office2-backup 'touch /state/pwned'`, and assert that the file does not appear and that the connection was refused or forced into sftp. Clean up.
- **Check 7** uploads a uniquely named file to `/state`, then reads it as `claude` through `ssh office2-claude cat /mnt/backups/office4/state/<name>` and checks mode 0640 with `stat -c %a`. Remove it with `sftp rm`.

### T015 — `install-office4-backup.sh` (office4, kgale; no sudo)

Idempotent:
1. Refuse as root.
2. Read office2's ed25519 host-key fingerprint over the tailnet (`ssh office2-claude ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`) and compare it with `ssh-keygen -F 192.168.1.158 -l` from `~/.ssh/known_hosts`. Refuse on mismatch or absence. Print both fingerprints; they are public.
3. Ensure `~/.ssh/office4_backup_ed25519` exists. If absent, generate it with `-N ''`, and print the public key for Kent's step.
4. Add or replace the `Host office2-backup` stanza (data-model, with timeouts) between marker comments `# >>> office4-backup >>>` and `# <<< office4-backup <<<`, so a re-run replaces it rather than duplicating it.
5. Install the script and `excludes.txt` to `~/.local/lib/office4-backup/` (mode 0755 and 0644), and the units to `~/.config/systemd/user/`. Then `systemctl --user daemon-reload`.
6. **Do not enable the timer.** Print the activation command.
7. Create `~/.local/state/office4-backup` with mode 0700.

### T016 — Tests

Use fakes on PATH for `useradd`, `id`, `mountpoint`, `chown`, `chmod`, `install`, `mv`, `sshd`, `systemctl`, `ssh`, `sftp` and `ssh-keygen`. Each fake records its argv. Use `tmp_path` roots. The cases are pairs:
- setup refuses with no mountpoint (control: proceeds with one);
- setup refuses a malformed key (control: accepts a valid line);
- `sshd -t` failure removes the drop-in (control: success keeps it);
- `sshd -T` output missing the chroot removes the drop-in;
- reload runs only when `is-active` succeeds;
- an existing `repo` is never overwritten (the move happens only when the destination is absent);
- a re-run is idempotent: the second run's recorded mutations are empty, or no-ops;
- the installer refuses a fingerprint mismatch (control: match proceeds);
- the stanza is not duplicated on re-run;
- the timer is never enabled;
- the verifier exits non-zero when any one fake check fails, and 0 when all pass.

## Definition of Done

- T012–T016 done, red then green, with paired controls.
- No real host is touched.
- The scripts are executable in git.
- `bash -n` and `shellcheck` are clean.
- Scoped commits.

## Risks

- `useradd --system` may not create the home on some distros. The script uses `--create-home` explicitly.
- `internal-sftp` in a chroot: `/mnt/backups/office4` must contain only `repo` and `state` (verifier check 1).

## Reviewer Guidance

- Tier 0 safety: dry-run exists, the drop-in rolls back on validation failure, nothing destructive is unguarded, and `repo` is never overwritten.
- The installer never enables the timer and never needs sudo.
- The verifier actually proves "no command ran".
