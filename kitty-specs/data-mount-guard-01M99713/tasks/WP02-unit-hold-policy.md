---
work_package_id: WP02
title: User-unit hold policy
dependencies:
- WP01
requirement_refs:
- FR-003
- FR-004
- FR-006
- NFR-004
- C-007
- SC-004
planning_base_branch: feat/data-mount-guard
merge_target_branch: feat/data-mount-guard
branch_strategy: Planning artifacts for this mission were generated on feat/data-mount-guard. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/data-mount-guard unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-data-mount-guard-01M99713
base_commit: 92a1b5d9f23d72bf74aa80a257e2197f6880ef23
created_at: '2026-12-07T23:39:25.307826+00:00'
subtasks:
- T007
- T008
- T009
- T010
- T011
- T012
phase: Phase 2 - Holds
agent: claude
history: []
agent_profile: python-pedro
authoritative_surface: scripts/office2/
create_intent:
- scripts/office2/require-data-mount
- scripts/office2/data_mount_policy.json
- scripts/openclaw/openclaw-gateway.service.d/data-mount.conf
- tests/office2/test_data_mount_unit_policy.py
- tests/office2/test_require_data_mount.py
execution_mode: code_change
owned_files:
- scripts/office2/require-data-mount
- scripts/office2/data_mount_policy.json
- scripts/office2/backup-script-drift.service
- scripts/office2/credential-health-check.service
- scripts/office2/credential-liveness-probe.service
- scripts/office2/crontab-capture.service
- scripts/office2/felix-canary.service
- scripts/office2/felix-canary-onfailure.service
- scripts/office2/felix-core-digest.service
- scripts/office2/felix-doc-auditor.service
- scripts/office2/felix-habits-weekly.service
- scripts/office2/felix-habits-weekly-onfailure.service
- scripts/office2/felix-habit-sweeper.service
- scripts/office2/felix-health-check.service
- scripts/office2/felix-heartbeat-gate.service
- scripts/office2/felix-openclaw-updates.service
- scripts/office2/felix-openclaw-updates-onfailure.service
- scripts/office2/felix-trust-scan.service
- scripts/openclaw/deploy/agent-prompt-sync.service
- scripts/openclaw/deploy/agent-skill-sync.service
- scripts/deploy/felix-deployer/felix-deployer.service
- scripts/sync/systemd/felix-vikunja-sync.service
- scripts/openclaw/openclaw-gateway.service.d/data-mount.conf
- tests/office2/test_data_mount_unit_policy.py
- tests/office2/test_require_data_mount.py
role: implementer
tags: []
tracker_refs: []
---

# Work Package Prompt: WP02 — User-unit hold policy

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile via the `/spk-charter-profile-load`
skill (profile named in this file's `agent_profile` frontmatter: `python-pedro`). Adopt its
identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/data-mount-guard`
- **Final merge target**: `feat/data-mount-guard`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement`
  populates the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP02 --agent <name> --mission data-mount-guard-01M99713`
- Depends on WP01 (`felix-data-mount-check.service` must exist for the policy's exempt set, and
  WP01's `--report` reads the policy file this WP creates).

## Objective

Make every claude user service that touches `/data` **refuse to start** while `/data` is not a
mount point, with a failure that names `/data`; make the three `*-onfailure` alert emitters
**stand down silently** in that state (one cause, one page); and add a ratchet so a future unit
cannot be silently left out.

Read before coding (in `kitty-specs/data-mount-guard-01M99713/`):
- `contracts/unit-policy.md` — **authoritative.**
- `data-model.md` § UnitPolicy.
- `research.md` R3 (classification and the healthy-boot race check) and R8 row 1 (why not Assert).

## Key fact (measured, do not re-litigate)

On systemd 255 (office2 and office4), a failed `AssertPathIsMountPoint=` leaves the unit
`inactive` with `Result=success`: it is **not** in `systemctl --failed` and does **not** fire
`OnFailure=`. A failing `ExecStartPre=` makes the unit `failed`. So held units use an
`ExecStartPre=` start guard. A failed `Condition…=` is silent, which is exactly what the emitters
need.

## Subtasks

### T007 — `scripts/office2/require-data-mount` start guard

**Steps**:
1. POSIX `sh`, executable (`chmod +x`, and make sure git records mode 100755 — `git add` re-reads
   the working-tree mode, so set it before adding).
   ```sh
   #!/bin/sh
   # require-data-mount — ExecStartPre start guard (kentonium3/kg-automation#1196).
   # Exits 1 with a message naming /data when the mount point is not mounted, so the
   # unit enters `failed` and `systemctl --user --failed` points at one cause.
   # Writes nothing. Optional $1 overrides the mount point (tests only).
   mp=${1:-/data}
   if mountpoint -q "$mp"; then exit 0; fi
   printf 'held: %s is not mounted (kentonium3/kg-automation#1196); see docs/runbooks/office2-os-maintenance.md\n' "$mp" >&2
   exit 1
   ```
   `mountpoint` is util-linux, present on Ubuntu 24.04. If you prefer zero dependencies, compare
   `stat -c %d "$mp"` with `stat -c %d "$mp/.."` — but `mountpoint -q` is clearer; keep it unless
   a test shows a problem. Absent mountpoint path (`/data` missing entirely) must also exit 1.
2. `tests/office2/test_require_data_mount.py`: run it via `subprocess` with `/` (a mount point →
   exit 0, empty stderr) and `tmp_path` (not a mount point → exit 1, stderr contains
   `held: <path> is not mounted` and `#1196`), and a non-existent path → exit 1. Assert the file
   is executable in the git index (`git ls-files -s` mode `100755`). Run `shellcheck` on it in a
   test if `shellcheck` is on PATH (skip otherwise; CI has it — check `.github/workflows/`).

### T008 — `scripts/office2/data_mount_policy.json`

Shape per `data-model.md`:
```json
{
  "schema_version": 1,
  "issue": "kentonium3/kg-automation#1196",
  "guard": "/home/claude/kg-automation/scripts/office2/require-data-mount",
  "hold": ["agent-prompt-sync.service", "agent-skill-sync.service", "backup-script-drift.service",
           "credential-health-check.service", "credential-liveness-probe.service",
           "crontab-capture.service", "felix-canary.service", "felix-core-digest.service",
           "felix-deployer.service", "felix-doc-auditor.service", "felix-habits-weekly.service",
           "felix-habit-sweeper.service", "felix-health-check.service",
           "felix-heartbeat-gate.service", "felix-openclaw-updates.service",
           "felix-trust-scan.service", "felix-vikunja-sync.service"],
  "stand_down": ["felix-canary-onfailure.service", "felix-habits-weekly-onfailure.service",
                 "felix-openclaw-updates-onfailure.service"],
  "exempt": {"felix-data-mount-check.service": "it is the /data alert; must run without /data"},
  "dropins": {"openclaw-gateway.service": "scripts/openclaw/openclaw-gateway.service.d/data-mount.conf"},
  "not_user_units": {
    "scripts/vikunja/vikunja.service": "system unit; Requires=docker.service, held by the docker drop-in",
    "services/transcribe/transcribe.service": "system unit; Requires=docker.service, held by the docker drop-in",
    "scripts/system/backup-drive-recovery/backup-drive-recover.service": "system unit; no /data use",
    "scripts/office4/backup/office4-backup.service": "office4 unit (ADR-0008)",
    "scripts/office2/obsidian-sync.service": "kgale user unit; vault under /home/kgale, no /data use",
    "scripts/office2/vault-snapshot.service": "kgale user unit; vault under /home/kgale, no /data use"
  }
}
```
`exempt` is an object (name → reason) because the data model says "each with a reason". Before
committing, **re-verify** obsidian-sync and vault-snapshot really are kgale units with no `/data`
use (read the files; `ssh office2-claude systemctl list-unit-files obsidian-sync.service` showed
it is not a claude user unit). If any classification looks wrong, stop and report rather than
guess.

### T009 — Start guard in the 17 held units

For each held unit file (paths: `scripts/office2/<name>`, except `agent-prompt-sync` and
`agent-skill-sync` → `scripts/openclaw/deploy/`, `felix-deployer` →
`scripts/deploy/felix-deployer/`, `felix-vikunja-sync` → `scripts/sync/systemd/`):

1. Insert, as the **first** line after `[Service]` (none of them has an `ExecStartPre` today —
   verified 2026-12-07; re-check), a two-line block:
   ```ini
   # #1196: refuse to start while /data is not mounted (see data_mount_policy.json).
   ExecStartPre=/home/claude/kg-automation/scripts/office2/require-data-mount
   ```
2. Do not change anything else in these files.
3. Known limitation to **record in the handoff note and as a comment in the policy test**, not to
   fix: units whose `EnvironmentFile=` (no leading `-`) points under `/data` fail at environment
   loading *before* `ExecStartPre` runs, with `Failed to load environment files` (result
   `resources`). They are still held and still `failed`; the reason just does not name `/data`.
   Today that is `felix-health-check.service` (repo) and the gateway's host-side `env.conf`
   drop-in. The `--report` diagnostic (WP01) lists them as held regardless. Do **not** add `-` to
   those `EnvironmentFile=` lines (that would let the unit start without its secrets — out of
   scope).

### T010 — Condition on the 3 emitters  [P]

In each of `felix-canary-onfailure.service`, `felix-habits-weekly-onfailure.service`,
`felix-openclaw-updates-onfailure.service`, add to `[Unit]`:
```ini
# #1196: stand down while /data is not mounted; the boot check sends the one page.
ConditionPathIsMountPoint=/data
```

### T011 — Gateway drop-in  [P]

Create `scripts/openclaw/openclaw-gateway.service.d/data-mount.conf` (beside the existing
`pythonpath.conf`; the audited-surface pattern `scripts/openclaw/*.service.d/*.conf` already
covers it):
```ini
# #1196: the OpenClaw gateway is /data-dependent (agent workspaces under /data/services/openclaw).
# Held while /data is not mounted; Restart=always retries every 10 s, so it recovers on its own
# once /data is mounted. The base unit is installed by OpenClaw itself, hence a drop-in.
[Service]
ExecStartPre=/home/claude/kg-automation/scripts/office2/require-data-mount
```

### T012 — Ratchet test `tests/office2/test_data_mount_unit_policy.py`

Parse every git-tracked `*.service` (`git ls-files '*.service'` from the repo root, or a glob that
matches the same set — the test must fail if a new unit appears anywhere). Use a small INI-ish
parser that tolerates repeated keys (systemd allows them; `configparser` does not by default).
Fail when:
- a unit is in none of `hold`, `stand_down`, `exempt`, `dropins`, `not_user_units`, or in more
  than one (match `hold`/`stand_down`/`exempt`/`dropins` by basename, `not_user_units` by path);
- a policy entry names a unit that does not exist (stale entry);
- a `hold` unit's **first** `ExecStartPre=` in `[Service]` is not exactly the policy `guard`;
- a `stand_down` unit lacks `ConditionPathIsMountPoint=/data` in `[Unit]`;
- an `exempt` unit carries either directive;
- a `dropins` entry's file lacks the guard as its first `ExecStartPre=`;
- any `hold` unit's `OnFailure=` target is not in `stand_down`;
- the guard path in the policy does not correspond to the repo file `scripts/office2/require-data-mount`.

Pair each refusal with a positive control: build small fixture units in `tmp_path` and run the
checker function (factor the checks into a function that takes a unit-file mapping and the
policy) so you can prove each rule fails on a bad fixture and passes on a good one.

## Definition of Done

- [ ] `make test` passes (the whole suite: other tests may pin unit-file content; fix only within
      `owned_files`, and report anything outside).
- [ ] The ratchet test fails if you temporarily remove one guard (prove it, then restore).
- [ ] `require-data-mount` is mode 100755 in git; shellcheck clean.
- [ ] `systemd-analyze verify` on a couple of edited units if available locally (office4 has
      systemd 255; use `--user` and expect noise about missing ExecStart binaries — only syntax
      errors matter).
- [ ] Handoff note lists the EnvironmentFile limitation (T009 step 3).

## Risks / reviewer guidance

- The guard must be the **first** `ExecStartPre=` so no other pre-step can write `/data` first.
- Reviewer: confirm no held unit was missed against the live list (21 user units on office2:
  the 17 held + 3 emitters + gateway), and that no unit content other than the inserted lines
  changed (`git diff --stat` and `git diff -U0`).
- Healthy boots: `data.mount` is ordered before `local-fs.target`, so the guard always passes on a
  healthy boot (research R3). No new failed units (NFR-004).
