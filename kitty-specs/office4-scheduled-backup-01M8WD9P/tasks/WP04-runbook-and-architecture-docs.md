---
work_package_id: WP04
title: Runbook and architecture documentation
dependencies:
- WP02
- WP03
requirement_refs:
- FR-011
- FR-014
- NFR-004
- SC-001
- SC-003
planning_base_branch: feat/office4-scheduled-backup
merge_target_branch: feat/office4-scheduled-backup
branch_strategy: Planning artifacts for this mission were generated on feat/office4-scheduled-backup. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/office4-scheduled-backup unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-office4-scheduled-backup-01M8WD9P
base_commit: df78645f536dde968b20814144aefc10f311cb96
created_at: '2026-12-02T23:32:16.085890+00:00'
subtasks:
- T017
- T018
- T019
- T020
phase: Documentation
history:
- at: '2026-12-02T22:40:00Z'
  actor: claude-code
  action: Prompt generated via spec-kitty-tasks
agent_profile: curator-carla
authoritative_surface: docs/
create_intent:
- docs/runbooks/office4-backup-ops.md
- docs/design/office4-backup.md
execution_mode: code_change
owned_files:
- docs/runbooks/office4-backup-ops.md
- docs/design/office4-backup.md
- docs/design/architecture/security-posture.md
- docs/design/architecture/data/credential-manifest.json
- docs/design/architecture/data/data-flows.json
- docs/design/architecture/data/network-topology.json
- docs/design/architecture/data-flows.md
- docs/design/architecture/physical-topology.md
- docs/design/architecture/adr/0008-three-machine-model.md
- docs/INDEX.md
- docs/DEVELOPER_PORTAL.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile

Use the /spk-charter-profile-load skill to load the frontmatter profile (`curator-carla`) before parsing the rest of this prompt. Load charter context for implement. Respect user/global rules and work only in the workflow-generated lane workspace.

## Objectives & Success Criteria

Write the operator runbook (FR-014), and apply the standing architecture-update directive for a new data flow, credential, network path and account.

Done when:
- the docs below are accurate to the merged code of WP01–WP03 (read their diffs; do not restate the plan from memory);
- `python3 tooling/scripts/validate_docs.py` and `python3 tooling/scripts/validate_architecture_data.py` are clean;
- `make test` is green (the broken-link gate lives in pytest).

## Context

- **Authoritative design:** contract rev 2, data-model rev 2, quickstart rev 2, spec rev 3.
- **Change classes** in `docs/design/architecture/data/signal-to-doc-map.json`: `runbook-added`, `data-flow-added-or-modified`, `credential-added-or-modified`, `network-topology-changed`, `architecture-doc-added`. Review **every** `doc_targets` entry for those classes. If a target is outside `owned_files`, add it with a one-line rationale in the commit, or ask the lead (#492 precedent: navigation docs get missed).
- **Writing rules:** plain language, concrete commands, no secret values, no `@mentions`. Never claim Kent approved specific copy.

## Subtasks

### T017 — Runbook `docs/runbooks/office4-backup-ops.md`

Sections:
1. **What it is.** office4 → office2 jailed SFTP → office4 repository; office2's canary watches; ASCII or Mermaid flow.
2. **Setup.** Follow quickstart rev 2 steps 1–8 exactly, naming who runs each. Include Kent's two ways to get the setup script onto office2 (`git pull` as kgale, or `scp` from office4), and the exact `sudo bash … "<pubkey>"` line.
3. **Restore.** List snapshots (`--host Office4`), restore a path to scratch, restore everything to a new disk, and what to do if office4 is gone: from any machine, with the password from 1Password plus a key authorised for the account, or via office2 directly as kgale with `sudo restic -r /mnt/backups/office4/repo`.
4. **Alert meanings.** One row per ledger rule and cause code: what it means, and what to do. Include the outcome classes (unhealthy vs unknown with its 6-hour delay), and the bounded 28-hour delay when office2 is unreachable.
5. **Rotate the restic password** (`restic key add`/`remove`; update 1Password and `/etc/restic/office4-password`) and **rotate the SSH key** (installer, then Kent re-runs setup with the new pubkey).
6. **Change the exclude list.** This is safe because retention groups by host; the reason is in design D3.
7. **Known limits.** office4 can delete its own backups (append-only is the upgrade path); the repository is not off-site (#919); nothing monitors the sshd drop-in or the account key (security-posture gap).
8. **What never to do.** No baseline reset for this change (contract §5); never `restic unlock --remove-all` while a run is active; never point office4 at office2's `restic-repo`.

### T018 — Design doc `docs/design/office4-backup.md` v0.3

Bring the v0.2 text from `git show origin/feat/913-office4-restic-backup:docs/design/office4-backup.md`, then amend it to **v0.3** with a dated "What changed in v0.3 (2026-12-02)" section. **Add; do not rewrite history.**
- D1 is superseded: the target is office2 over jailed SFTP, not local.
- D10 is superseded: the source set is home minus excludes; `/data` is absent on office4.
- D6 is superseded: the alert bus runs on office2, through the canary.
- The pointer location: local plus the uploaded copy.
- `probe_last_tick_utc` is dropped (the canary is watched by felix-health-check).
- The interim snapshot.

Update the frontmatter `revision`, `last_updated` and `status: active`. The design branch also carries a `.vscode/settings.json` change and a `restic-backup-ops.md` one-line fix. **Do not** bring those; note in the commit that they were left on the branch.

### T019 — Architecture data and narrative

- **`security-posture.md`:** add `office4-backup` to the Agent Access Model / accounts tables. It is not an agent; it is a service account: SFTP-only jail, LAN only, not in the Tailscale ACL, no groups. Add `/mnt/backups` → `root:secondbrain 0750`. Add the monitoring gap (the drop-in and the key are not fingerprinted).
- **`data/credential-manifest.json`:** the office4 restic password (office4 `/etc/restic/office4-password`, copy in 1Password) and the office4 backup SSH key (office4 `~/.ssh/office4_backup_ed25519`, authorised for `office4-backup` on office2). Follow the existing entries' fields, including rotation and workspace where the schema has them.
- **`data/data-flows.json`, plus `data-flows.md` if it narrates flows:** office4 `/home/kgale` → office2 `/mnt/backups/office4/repo` (encrypted, nightly); office4 record → office2 `state/` → felix-canary → alert bus.
- **`data/network-topology.json`, plus `physical-topology.md` if relevant:** the LAN SFTP path office4 (192.168.1.97) → office2 (192.168.1.158:22, sshd, `office4-backup` only), distinct from Tailscale SSH.

### T020 — Navigation

- `docs/INDEX.md`: the runbook and the design doc.
- `docs/DEVELOPER_PORTAL.md`, if it lists runbooks or backups.
- ADR-0008: a short dated note that office4 now has a hand-installed backup observed from office2, consistent with "unmanaged peer". Add; do not rewrite the decision.

## Definition of Done

- T017–T020 done.
- The validators are clean, and `make test` is green.
- Every `signal-to-doc-map` target is reviewed and listed in the commit body.
- Scoped commits.

## Reviewer Guidance

- Facts match the merged code.
- No secret values appear.
- The restore section works without office4.
- The design doc history is preserved.
- No baseline-reset instruction appears.
