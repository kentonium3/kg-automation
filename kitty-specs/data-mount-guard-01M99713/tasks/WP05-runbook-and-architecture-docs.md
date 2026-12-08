---
work_package_id: WP05
title: Recovery runbook and architecture records
dependencies:
- WP01
- WP02
- WP03
- WP04
requirement_refs:
- FR-010
- FR-011
- C-006
planning_base_branch: feat/data-mount-guard
merge_target_branch: feat/data-mount-guard
branch_strategy: Planning artifacts for this mission were generated on feat/data-mount-guard. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/data-mount-guard unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-data-mount-guard-01M99713
base_commit: 947860c1932369836dd3ea29d47669660b128f4c
created_at: '2026-12-08T00:33:30.148803+00:00'
subtasks:
- T023
- T024
- T025
- T026
phase: Phase 4 - Records
agent: claude
history: []
agent_profile: curator-carla
authoritative_surface: docs/
execution_mode: code_change
owned_files:
- docs/runbooks/office2-os-maintenance.md
- docs/design/architecture/data/service-inventory.json
- docs/design/architecture/service-inventory.md
- docs/design/architecture/service-dependencies.view.md
- docs/design/architecture/data/audited-surfaces.json
- docs/design/architecture/backup-and-recovery.md
- docs/design/architecture/observability-and-alerting.md
- docs/INDEX.md
role: implementer
tags: []
tracker_refs: []
---

# Work Package Prompt: WP05 — Recovery runbook and architecture records

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile via the `/spk-charter-profile-load`
skill (profile named in this file's `agent_profile` frontmatter: `curator-carla`). Adopt its
identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/data-mount-guard`
- **Final merge target**: `feat/data-mount-guard`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement`
  populates the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP05 --agent <name> --mission data-mount-guard-01M99713`
- Depends on WP01–WP04: document what they actually shipped. **Read their merged code first** —
  names, paths, flags and messages in the docs must match the code, not this prompt.

## Objective

Give Kent a written procedure for a boot without `/data` (FR-010), and bring the architecture
records in line with the host (FR-011). Docs only; no code.

Read first: `kitty-specs/data-mount-guard-01M99713/quickstart.md` (agent verification, Kent's
Tier-0 steps, the live drill — it is the source for the runbook text), `spec.md` edge cases,
`research.md` R1/R4/R6, `docs/design/architecture/change-control.md`, and the
`signal-to-doc-map.json` mappings for `systemd-unit-added-or-modified`,
`service-added-or-modified` and `runbook-modified` (targets listed in `owned_files`).

## Subtasks

### T023 — Runbook section in `docs/runbooks/office2-os-maintenance.md`

Add a section "**Boot without `/data` (#1196)**" — the file the alert, the guard script message
and `--report` all point to. Contents:
1. **What you will see**: the phone alert (title as in WP01), docker inactive with
   `Dependency failed`, held claude services in `systemctl --user --failed` with
   `held: /data is not mounted`. Note the two units whose `EnvironmentFile=` is on `/data`
   (`felix-health-check`, the gateway) fail earlier with `Failed to load environment files` —
   still held, the `--report` lists them.
2. **Diagnose**: `cd ~/kg-automation && python3 -m scripts.office2.data_mount_check --report`
   (as claude); `sudo journalctl -b -u 'systemd-fsck@*'` (as kgale); `lsblk -f`; `sudo smartctl
   -H /dev/sdX`.
3. **Recover**: check/repair the disk (fsck only on an unmounted disk), `sudo mount /data`, then
   either reboot (cleanest) or `sudo systemctl start docker` (vikunja and transcribe follow) — the
   claude user services resume on their next timer tick; the gateway restarts itself within 10 s.
4. **After recovery**: felix-canary's crash-loop stage may report the gateway's restart count jump
   once (it restarted every 10 s while held) — expected, not a new fault.
5. **Deliberate unmount**: `BindsTo=data.mount` means `umount /data` stops docker. Stop
   `docker.socket` and `docker` first, and the gateway; see the drill.
6. **Live drill** (from `quickstart.md`, verbatim steps, with expected results): stop
   docker.socket/docker/gateway → `sudo umount /data` → `touch /data/x` fails `Operation not
   permitted` (as kgale with sudo too) → `systemctl show docker` shows the dependency → start a
   held unit, it fails with the held message → `--report` → `python3 -m
   scripts.office2.data_mount_check --ignore-boot-record` sends exactly one alert → `sudo mount
   /data` → start docker, gateway → `--report` healthy.
7. **Update the existing 2026-12-07 cleanup procedure** (bind mount of `/`, remove stray files):
   once the guard is installed the bare folder is immutable, so cleanup needs `sudo chattr -i
   <bind>/data` first and `sudo chattr +i <bind>/data` after — or run the installer's
   `--uninstall`, clean, then install again. (Spec edge case "The cleanup procedure".)
8. **Install / uninstall** (Tier 0, Kent): fresh clone at the reviewed commit in a directory only
   kgale can write; `sudo bash scripts/system/data-mount-guard/setup-data-mount-guard.sh
   --dry-run`, then without `--dry-run`; uninstall with `--uninstall`; then archive-and-reset
   baselines per `security-baseline-ops.md`.
9. **Out of scope** note: a boot that drops into emergency mode alerts nothing (nothing runs).

### T024 — Service inventory

`docs/design/architecture/data/service-inventory.json` + `service-inventory.md` (+
`service-dependencies.view.md` if it draws docker/vikunja/transcribe or the claude user units):
- New entry for `felix-data-mount-check` (claude user oneshot + timer, `OnStartupSec=60s`,
  alerts via felix-alert bus, status file path, issue #1196). Copy the shape of a neighbouring
  claude user timer entry; every required field per the schema
  (`docs/design/architecture/data/schemas/` — check which schema governs the inventory).
- Docker (and through it vikunja, transcription): record the `/data` dependency (`RequiresMountsFor`
  + `BindsTo=data.mount`, installed by the Tier-0 script; status `planned` until Kent installs —
  follow how #1181's backup-drive-recover entry recorded a not-yet-installed Tier-0 unit).
- The held claude services: a dependency note (field or description, whichever the schema
  supports) that they are held while `/data` is unmounted. Do not rewrite unrelated entries.
- Extend `updated_by` (append, never rewrite the chain) and bump `last_updated`.

### T025 — Architecture narrative + audited surfaces + index

- `backup-and-recovery.md`: a short "Data-disk absence at boot (#1196)" subsection: the three
  layers (write guard, holds, one alert), what is Tier 0 vs pipeline, link the runbook section.
- `observability-and-alerting.md`: add the new alert source `office2/data-mount-check`
  (`critical`, once per boot) and that the three `*-onfailure` emitters stand down while `/data`
  is unmounted.
- `audited-surfaces.json`: confirm the new files are covered (`scripts/office2/*.service|*.timer`
  and `scripts/openclaw/*.service.d/*.conf` already are). If coverage needs no change, still
  append `updated_by` only if you changed something — **do not touch it otherwise**. Note the
  docker drop-in and the immutable attribute are host-level, out-of-band changes (Tier 0) that
  need a manual rebaseline; if the file has a place for system-scope notes (`system_scope_units`),
  follow the #1181 precedent.
- `docs/INDEX.md`: update the `office2-os-maintenance.md` line to mention the new section.

### T026 — Sweep and validators

- Run `python3 tooling/scripts/validate_docs.py` and `python3 tooling/scripts/validate_architecture_data.py`;
  both must pass (the architecture validator is a blocking Docs-CI gate).
- Run `pytest tests/docs tests/tooling -q` — the broken-link gate lives in pytest, not Docs CI.
- Re-read every doc you changed against the merged code of WP01–WP04: command names, flags,
  paths, the held message text, unit names. Fix mismatches in the docs; report code-side ones.

## Definition of Done

- [ ] Both validators and the doc tests pass; `make test` green.
- [ ] Runbook section exists at the path every message points to.
- [ ] Inventory updated with an appended `updated_by`.
- [ ] No file outside `owned_files` changed.

## Risks / reviewer guidance

- Reviewer: run the drill steps mentally against the code (flag names, message text).
- The inventory `updated_by` chain must be appended, never rewritten.
- Do not claim the Tier-0 parts are installed: they are `planned` until Kent runs the installer.
