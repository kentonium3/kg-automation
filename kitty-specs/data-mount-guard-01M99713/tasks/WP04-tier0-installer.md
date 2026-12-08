---
work_package_id: WP04
title: Tier-0 installer (write guard + docker hold)
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-008
- NFR-002
- C-001
- C-002
- C-005
- SC-001
- SC-005
planning_base_branch: feat/data-mount-guard
merge_target_branch: feat/data-mount-guard
branch_strategy: Planning artifacts for this mission were generated on feat/data-mount-guard. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/data-mount-guard unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-data-mount-guard-01M99713
base_commit: f3c4617e545dcde2131371ef01edcf3b3821fbf7
created_at: '2026-12-07T23:23:05.192088+00:00'
subtasks:
- T017
- T018
- T019
- T020
- T021
- T022
phase: Phase 1 - Foundation
agent: claude
history: []
agent_profile: implementer-ivan
authoritative_surface: scripts/system/data-mount-guard/
create_intent:
- scripts/system/data-mount-guard/setup-data-mount-guard.sh
- scripts/system/data-mount-guard/docker-data-mount.conf
- tests/system/data_mount_guard/__init__.py
- tests/system/data_mount_guard/conftest.py
- tests/system/data_mount_guard/test_setup_data_mount_guard.py
execution_mode: code_change
owned_files:
- scripts/system/data-mount-guard/setup-data-mount-guard.sh
- scripts/system/data-mount-guard/docker-data-mount.conf
- tests/system/data_mount_guard/__init__.py
- tests/system/data_mount_guard/conftest.py
- tests/system/data_mount_guard/test_setup_data_mount_guard.py
role: implementer
tags: []
tracker_refs: []
---

# Work Package Prompt: WP04 — Tier-0 installer (write guard + docker hold)

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile via the `/spk-charter-profile-load`
skill (profile named in this file's `agent_profile` frontmatter: `implementer-ivan`). Adopt its
identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/data-mount-guard`
- **Final merge target**: `feat/data-mount-guard`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement`
  populates the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP04 --agent <name> --mission data-mount-guard-01M99713`

## ⛔ Tier 0 — you author and test; you never run it on a real host

This script changes a file attribute on the system disk and installs a system drop-in for
`docker.service`. Per CLAUDE.md change-control, **no agent executes it on office2 or office4**,
with or without sudo. You write it and test it against a fake root with stubbed privileged tools.
Kent runs it.

## Objective

`scripts/system/data-mount-guard/setup-data-mount-guard.sh` installs and removes:
1. **Write guard**: `chattr +i` on the **underlying** root-fs `/data` directory (the one the data
   disk is mounted over). Once immutable, nothing — root included — can create entries in it
   while the disk is unmounted (EPERM). Mounting over it is unaffected.
2. **Docker hold**: `/etc/systemd/system/docker.service.d/10-data-mount.conf`.

Read first:
- `kitty-specs/data-mount-guard-01M99713/contracts/setup-installer.md` — **authoritative**.
- `research.md` R2 (mechanism + verification), R4 (docker), R7 (precedent), R8 rows 6 and 8.
- Precedent to copy structure, trust checks and test style from:
  `scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh` (#1181, PR #1188) and
  `tests/system/backup_drive_recovery/` (`conftest.py`, `test_setup.py`). Reuse its
  `check_trusted`/`check_checkout`/`check_acl`/`private_group` logic and its test-seam pattern
  (`BDR_TEST_MODE=1` + `BDR_ROOT`, refused without test mode). Copy, don't source: each Tier-0
  script must stand alone for Kent to read. (Rule of three: if a third installer appears, extract.)

## Subtasks

### T017 — `docker-data-mount.conf`  [P]

```ini
# kentonium3/kg-automation#1196 — installed by setup-data-mount-guard.sh (Tier 0).
# Docker starts only with /data mounted, and stops if /data goes away (live-restore is off
# on office2, so containers stop with it). vikunja.service and transcribe.service
# Require=docker.service and are held with it.
[Unit]
RequiresMountsFor=/data
BindsTo=data.mount
```
(`RequiresMountsFor` adds `Requires=`+`After=data.mount`; `BindsTo` adds the runtime stop.)

### T018 — Installer skeleton

- `#!/usr/bin/env bash`, `set -euo pipefail`; header comment in the #1181 style stating: Tier 0,
  who runs it, from where (a checkout only Kent can write, never `/home/claude/kg-automation`),
  what it changes, `--dry-run`, `--uninstall`, the test seam, and "Agents never run this script".
- Args: none (install), `--dry-run`, `--uninstall`, `--uninstall --dry-run`, `-h/--help`;
  anything else → usage, exit 2.
- Test seam: `DMG_TEST_MODE=1` enables `DMG_ROOT` (re-roots every path: `/etc/systemd/system`,
  `/run`, `/data`, `/`) ; either set without test mode → refuse (copy the #1181 wording).
- Common preconditions before **any** change (contract): root (`id -u` = 0; in test mode allow a
  `DMG_FAKE_EUID` or skip with the seam the precedent uses — mirror it), trusted checkout (owner =
  `SUDO_USER` or root, no group/other write unless the precedent's private-group rule, no foreign
  ACLs, no symlinked ancestors, **refuse any path under `/home/claude`**), tools present:
  `chattr lsattr findmnt mount umount stat systemctl install`.

### T019 — Private bind of `/` and device verification

- `BIND=$(mktemp -d /run/data-mount-guard.XXXXXX)` (re-rooted in test mode).
- `mount --bind --make-private / "$BIND"` — a non-recursive bind of `/` shows the **root fs only**,
  so `$BIND/data` is the underlying directory even while the data disk is mounted at `/data`.
  (Use `mount --bind` then `mount --make-private "$BIND"` if the combined form is not supported by
  util-linux 2.39; check `man mount` on office4 — do not run it.)
- `trap cleanup EXIT INT TERM` where `cleanup` does `umount "$BIND"` (if mounted, checked with
  `findmnt --mountpoint`) and `rmdir "$BIND"`; failures in cleanup are reported but never mask
  the original exit status.
- **Verify before any attribute change**: `stat -c %d "$BIND/data"` equals `stat -c %d /`, and
  `$BIND/data` is a directory and not a symlink. If not, die — it would mean we are about to
  `chattr` the data disk.
- In `--dry-run`, print the bind and verification steps; do not mount. (The empty-dir check below
  needs the bind; in dry-run, say "would check".)

### T020 — Install path

Install-only preconditions (contract): `/data` is currently a mount point
(`findmnt --mountpoint /data`), and `$BIND/data` is empty (`find "$BIND/data" -mindepth 1
-maxdepth 1 | head -1` empty). If not empty, die listing up to 10 entries and pointing at the
2026-12-07 cleanup procedure in `docs/runbooks/office2-os-maintenance.md`.

Steps, each printed first and guarded on current state (re-run changes nothing):
1. If `lsattr -d "$BIND/data"` lacks `i`: `chattr +i "$BIND/data"`; read back, must show `i`.
2. If the drop-in differs or is missing: `install -D -o root -g root -m 0644
   docker-data-mount.conf /etc/systemd/system/docker.service.d/10-data-mount.conf`.
3. `systemctl daemon-reload` (always), then read back `systemctl show docker.service -p
   RequiresMountsFor -p BindsTo` — must contain `/data` and `data.mount`.
4. **Never** restart docker, never edit `/etc/fstab`, never touch the mounted disk.
5. Print the MANUAL footer: the drop-in and attribute are out-of-band changes; archive then reset
   security baselines per `docs/runbooks/security-baseline-ops.md` (copy the #1181 footer's
   archive-first wording and command).

### T021 — Uninstall and dry-run

- Uninstall works **whether or not `/data` is mounted** (the outage case — R8 row 8).
- Steps: remove the drop-in if present; `daemon-reload`; read back that `docker.service` has no
  `/data` in `RequiresMountsFor` and no `data.mount` in `BindsTo` **from our drop-in** (other
  sources could legitimately add them; check `DropInPaths` no longer lists ours); then via the
  verified bind, `chattr -i "$BIND/data"` if set; read back no `i`. Idempotent.
- `--dry-run` (both modes): print every step, change nothing, exit 0 if preconditions hold.

### T022 — Tests `tests/system/data_mount_guard/`

Mirror `tests/system/backup_drive_recovery/conftest.py`: a `FakeEnv` that builds a fake root in
`tmp_path`, a trusted checkout copy owned by the test user, and stub executables on `PATH` for
`mount umount chattr lsattr findmnt systemctl stat install` that **record argv to a log** and
simulate state (e.g. `chattr` toggles a marker file, `lsattr` reads it; `findmnt` answers from a
fixture set of mount points; `stat -c %d` answers from a fixture device map so you can simulate
"bind shows the data disk"). Every refusal paired with a positive control on the same fixture:
- install happy path: log shows bind → verify → chattr +i → install drop-in → daemon-reload →
  show; second run changes nothing (no chattr, no install).
- refuses when `/data` not mounted (install), but uninstall succeeds when not mounted.
- refuses when underlying dir not empty, listing the entry; nothing changed.
- refuses when the bind's device ≠ `/`'s device (simulated) — **no chattr in the log**.
- refuses untrusted checkout: group-writable, owned by another user, under a fake
  `/home/claude`, symlinked ancestor.
- refuses `DMG_ROOT` without `DMG_TEST_MODE=1`.
- trap: when a step fails after the bind, `umount` of the bind still appears in the log.
- `--dry-run`: log contains no mutating command (no `mount`, `chattr`, `install`, `daemon-reload`).
- never: no `systemctl restart`, no write to `etc/fstab` (assert across all tests' logs).
- `shellcheck -x` passes (skip if not installed locally; CI runs shellcheck — check
  `.github/workflows/` to confirm the script is covered by the existing glob).

## Definition of Done

- [ ] `make test` green; `tests/system/data_mount_guard/` passes; shellcheck clean.
- [ ] Script mode 100755 in git.
- [ ] Nothing executed against the real host (state this in the handoff note).
- [ ] Contract § "Never" each has a test.

## Risks / reviewer guidance

- The device-id check is the line between "guard the bare folder" and "make the real data disk's
  root immutable" (which would break every `/data` writer on a healthy system). Reviewer: verify
  it runs before every `chattr` call, in both install and uninstall, and that dry-run skips both.
- A leaked bind under `/run` is harmless but untidy; the trap must cover `set -e` exits.
- `BindsTo=data.mount` means `umount /data` stops docker — expected; documented in WP05.
