# Quickstart: office4 scheduled backup

**Rev 2, 2026-12-02**, reordered after the post-plan review (C1, C9, P4). Activation and acceptance are separate steps: the mission is accepted only after the live evidence in steps 9–11.

The rollout order. Each step names who runs it.

1. **Agent: merge the code to `main`.** The inventory entry lands at `status: planned`, so the canary does not probe it yet. The verification-only manifest is queued (plan rev 2).
2. **Agent, office4:** generate the backup key with no passphrase:
   `ssh-keygen -t ed25519 -N '' -C office4-backup -f ~/.ssh/office4_backup_ed25519`
3. **Kent, office2 (`ssh office2-kgale`):** fetch the setup script, either with `git -C ~/repos/kg-automation pull` or by copying it from office4 (both are in the runbook), and run:
   `sudo bash setup-office4-backup-account.sh "<pubkey line>"`
   It:
   - creates the account and `authorized_keys`;
   - sets `/mnt/backups` to `root:secondbrain 0750`;
   - creates the jail and moves the interim repository into `repo/`;
   - installs the sshd drop-in, runs `sshd -t` and `sshd -T -C …`, and reloads `ssh` if it is active.
4. **Agent, office4:** run `install-office4-backup.sh`. It:
   - checks office2's LAN host-key fingerprint against the tailnet-read value;
   - installs the `office2-backup` client stanza, the units and the excludes;
   - **does not enable the timer yet**.
5. **Agent, office4:** run `verify-office4-backup-access.sh`. All 8 checks must pass (SC-004, plus readability and `claude`'s office2 backup path).
6. **Agent, office4:** trigger the first scheduled-path run, `systemctl --user start office4-backup.service`. Confirm exit 0 and that the record on office2 is `0640`, fresh and evaluates `ok` (canary dry-run as `claude`).
7. **Agent: activate.** Flip the inventory entry to `status: active` in a small commit to `main`, then enable the timer: `systemctl --user enable --now office4-backup.timer`. The deployer applies the verification manifest, which asserts that the canary's `load_targets` now includes `office4-restic-backup` with its ledger.
8. **Agent:** restore test. Restore a known file from the step-6 snapshot to scratch and `cmp` it with the original (SC-003).
9. **Agent:** alert proof. Per-rule fixtures in CI (SC-002), plus a canary dry-run against a copied and mutated record on office2. Production is never broken to prove alerting.
10. **Three nights later:** confirm three new timer-driven snapshots (SC-001). Confirm that no `claude` login carries backup traffic: the office4 SSH config and units reference only `office2-backup` (SC-005).
11. **Accept** the mission with that evidence.

**Restore (operator)**: in the runbook. In short:
```
restic -r sftp:office2-backup:/repo --password-file /etc/restic/office4-password snapshots --host Office4
restic … restore <id> --target ~/restore-scratch --include <path>
```
