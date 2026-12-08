---
work_package_id: WP03
title: User-scope deploy through the manifest pipeline
dependencies:
- WP01
- WP02
requirement_refs:
- FR-009
- C-004
planning_base_branch: feat/data-mount-guard
merge_target_branch: feat/data-mount-guard
branch_strategy: Planning artifacts for this mission were generated on feat/data-mount-guard. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/data-mount-guard unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-data-mount-guard-01M99713
base_commit: d8d2dd70036a9d1d277d0cf94d307b382d55b953
created_at: '2026-12-08T00:13:00.150001+00:00'
subtasks:
- T013
- T014
- T015
- T016
phase: Phase 3 - Delivery
agent: claude
history: []
agent_profile: python-pedro
authoritative_surface: scripts/deploy/
create_intent:
- scripts/deploy/deploy-data-mount-guard-units.py
- deploys/queued/data-mount-guard-units.yaml
- tests/deploy/test_deploy_data_mount_guard_units.py
execution_mode: code_change
owned_files:
- scripts/deploy/deploy-data-mount-guard-units.py
- deploys/queued/data-mount-guard-units.yaml
- tests/deploy/test_deploy_data_mount_guard_units.py
role: implementer
tags: []
tracker_refs: []
---

# Work Package Prompt: WP03 — User-scope deploy through the manifest pipeline

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile via the `/spk-charter-profile-load`
skill (profile named in this file's `agent_profile` frontmatter: `python-pedro`). Adopt its
identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/data-mount-guard`
- **Final merge target**: `feat/data-mount-guard`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement`
  populates the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP03 --agent <name> --mission data-mount-guard-01M99713`
- Depends on WP01 (boot-check units) and WP02 (held units, emitters, gateway drop-in).

## Objective

Write the felix-deployer entrypoint and queued manifest that put WP01's and WP02's user-scope
changes onto office2 **without bouncing any running service**, then prove the loaded systemd
configuration matches. Nothing here runs on office2 during the mission: the manifest is applied by
felix-deployer after the feature branch merges to `main` (FR-009, C-004).

Read first:
- `docs/runbooks/deploy/discipline.md` and `docs/runbooks/deployment.md` (especially
  "Manifest `expected_baselines` declaration").
- `scripts/deploy/lib/userunits.py` — `apply_units`, `install_units`, `converged`,
  `verify_unit`, `preflight_user`, `parse_show`. **Use these; do not re-implement unit
  installation** (`tests/deploy/test_unit_install_uses_userunits.py` enforces it).
- Precedents: `scripts/deploy/deploy-monotonic-timer-units.py` (the canonical units deploy) and
  `scripts/deploy/install-gateway-pythonpath-dropin.py` (gateway drop-in, #656).
- `deploys/applied/0031-monotonic-timer-units.yaml` (manifest shape) and
  `tests/deploy/test_manifest_schema.py`.
- Mission: `plan.md` IC-03, `contracts/unit-policy.md`, `contracts/boot-check.md`.

## Subtasks

### T013 — `scripts/deploy/deploy-data-mount-guard-units.py`

CLI contract per the discipline runbook: `--dry-run` (no side effects), `--apply`; exit 0 ok,
1 failure, 2 usage. Runs **on office2 as claude**; never wrap a command in `ssh office2-…`
(loopback SSH fails). Executable, `#!/usr/bin/env python3`, the `sys.path` shim used by other
entrypoints (felix-deployer invokes by file path).

Source sets — **derive them from `scripts/office2/data_mount_policy.json`** (WP02) rather than a
second hard-coded list, so the deploy and the ratchet cannot disagree:
- **services, action `none`**: every `hold` and `stand_down` unit (repo path resolved by finding
  the tracked `*.service` with that basename; fail clearly if not exactly one match) plus
  `felix-data-mount-check.service`. `none` because: oneshots take the new definition at their
  next timer start; restarting `felix-deployer.service` from inside its own run would kill this
  deploy; restarting long-running units is not needed.
- **gateway drop-in, action `none`**: `scripts/openclaw/openclaw-gateway.service.d/data-mount.conf`
  → `~/.config/systemd/user/openclaw-gateway.service.d/` (`install_units` with that `unit_dir`;
  create the directory if missing — it exists on office2 today with `env.conf` and
  `pythonpath.conf`). **Never restart the gateway**: that is a Felix outage; the drop-in applies at
  its next start, and `daemon-reload` is enough for `systemctl show` to reflect it.
- **new timer, action `enable-now`**: `scripts/office2/felix-data-mount-check.timer`.

Order: preflight (`preflight_user(expected_user="claude", expected_home=Path("/home/claude"))`)
→ validate sources (every hold source's first `[Service]` `ExecStartPre=` is the guard; every
stand-down source has the Condition — import the checker from WP02's test? No: tests are not
importable runtime code. Re-check with a few lines here, or better, if WP02 factored the checker
into a runtime module, reuse it; otherwise a minimal local check) → `apply_units` for services
(`none`) → `apply_units` for the drop-in (`none`) → `apply_units` for the timer (`enable-now`).
Each `apply_units` does its own `daemon-reload`; that is fine.

`--dry-run` prints the plan (`plan_install` per set: which files differ) and the verification
it would run, and changes nothing.

### T014 — Post-apply verification

After applying, verify the **loaded** state, each check reported individually, fail at the end if
any failed:
1. `converged(...)` for every source set (deployed bytes equal repo bytes).
2. For each held unit and the gateway: `systemctl --user show <unit> -p ExecStartPre -p
   NeedDaemonReload -p DropInPaths` → `ExecStartPre` mentions
   `/home/claude/kg-automation/scripts/office2/require-data-mount`; `NeedDaemonReload=no`; for the
   gateway, `DropInPaths` includes `data-mount.conf`.
3. For each stand-down unit: the loaded fragment (`FragmentPath`) contains
   `ConditionPathIsMountPoint=/data` and `NeedDaemonReload=no`. (systemd has no `show` property
   per condition; reading the loaded fragment after confirming `NeedDaemonReload=no` is the
   deterministic check. If `systemctl --user show -p Conditions` exists on 255, you may use it
   instead — verify on office4 first.)
4. Timer: `UnitFileState=enabled`, `ActiveState=active`. Note: `OnStartupSec=60s` has long passed
   on a running host, so starting the timer **fires the service at once** (observed for monotonic
   timers in #1062: "A timer whose service never ran would fire at once"). Use that as the live
   proof: poll (bounded, e.g. 120 s, via `verify_unit`'s `sleep`/`monotonic` injection pattern)
   for the status file `~/.local/state/felix/data-mount-check/last.json` to contain the current
   `boot_id` with `mounted: true, decided: true, attempts: 0, alerted: false`. If the timer did
   not fire, start `felix-data-mount-check.service` once (it is a oneshot; `/data` is mounted, so
   it records and exits 0 without alerting) and re-check. **A deploy must never cause a page**:
   if the status file shows `mounted: false`, fail loudly (that would mean `/data` is genuinely
   absent and the check is doing its job — the deploy should report, not mask).
5. The held services still have `ActiveState` they had before (record before/after for the
   gateway: it must still be `active` with the same `MainPID`).

### T015 — `deploys/queued/data-mount-guard-units.yaml`

```yaml
schema_version: v1
name: data-mount-guard-units
issue: kentonium3/kg-automation#1196
tier: 3
entrypoint: scripts/deploy/deploy-data-mount-guard-units.py
audited_surface: true
verification:
  pre:
  - scripts/deploy/deploy-data-mount-guard-units.py --dry-run
  post:
  - <a couple of independent shell checks, e.g. is-enabled on the timer and
    `systemctl --user show felix-canary.service -p ExecStartPre | grep -q require-data-mount`>
created_at: '<UTC now>'
created_by: claude-opus-5-5
notes: '...'
```
`notes` must state: what is installed; that nothing is restarted (gateway explicitly); the
Rebaseline line. **Decide `expected_baselines` from the runbook, not by assumption**: units
installed through `userunits` are reported automatically (#1072), and this commit range changes
the unit files, so observe also sees them. State the conclusion and the reasoning in `notes`
("Rebaseline: automatic — …"). Validate against `tests/deploy/test_manifest_schema.py`.
Rollback in `notes`: revert the commit; the deployer re-installs prior unit bytes on the next
manifest, or manually `systemctl --user disable --now felix-data-mount-check.timer`, remove the
drop-in, `daemon-reload`.

### T016 — Tests `tests/deploy/test_deploy_data_mount_guard_units.py`

Follow `tests/deploy/test_deploy_monotonic_timer_units*.py` style: inject `run`, `sleep`,
`monotonic`, a temp `HOME`/unit dir. Cover: dry-run changes nothing and lists the sets; apply
calls `apply_units` with `none` for services and drop-in and `enable-now` for the timer only; no
`restart` is ever issued for the gateway or felix-deployer (assert on the recorded argv);
verification fails when a held unit's loaded `ExecStartPre` lacks the guard, when
`NeedDaemonReload=yes`, when the status file says `mounted: false`, and passes on a good fake;
sources derived from the policy (adding a hold entry adds a source); wrong user → refuse.
Also run `tests/deploy/test_unit_install_uses_userunits.py`, `test_manifest_schema.py`,
`test_audited_surface_unit_coverage.py`.

## Definition of Done

- [ ] `make test` green; the three deploy guard tests above pass.
- [ ] `--dry-run` runs from the repo root on office4 without touching anything (it will fail
      preflight as non-claude user — that refusal must be clean, exit 1, with a clear message).
- [ ] Entrypoint is mode 100755 in git.
- [ ] Lint clean on changed `.py` files; paste command + exit code in the handoff.

## Risks / reviewer guidance

- The single most important property: **no restart of the gateway or the deployer.** Reviewer
  checks the argv recorded in tests.
- A deploy that pages Kent is a defect: the live check must run only with `/data` mounted.
- Watch for the policy-derived source resolution picking a non-user unit (e.g. a basename clash
  with `not_user_units`).
