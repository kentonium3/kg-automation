---
work_package_id: WP03
title: Runbooks, architecture docs, verification-only deploy
dependencies:
- WP01
requirement_refs:
- FR-008
- C-003
- C-004
- C-005
planning_base_branch: fix/rebaseline-cutover-writer-pause
merge_target_branch: fix/rebaseline-cutover-writer-pause
branch_strategy: Planning artifacts for this mission were generated on fix/rebaseline-cutover-writer-pause. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into fix/rebaseline-cutover-writer-pause unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-rebaseline-cutover-writer-pause-01M8Q5VN
base_commit: 924f3bcd84669eb99192127e75579a7f417e3bde
created_at: '2026-11-30T22:56:37.229824+00:00'
subtasks:
- T013
- T014
- T015
- T016
- T017
phase: Polish
history:
- at: '2026-11-30T23:00:00Z'
  actor: claude-code
  action: Prompt generated via spec-kitty-tasks
agent_profile: python-pedro
authoritative_surface: docs/runbooks/
create_intent:
- scripts/deploy/verify-felix-deployer-confirmation-window.py
- tests/deploy/test_verify_felix_deployer_confirmation_window.py
- deploys/queued/felix-deployer-confirmation-window.yaml
execution_mode: code_change
owned_files:
- docs/runbooks/security-baseline-ops.md
- docs/runbooks/vikunja-release-cutover.md
- docs/design/architecture/data-flows.md
- docs/design/architecture/security-posture.md
- docs/design/architecture/service-inventory.md
- docs/design/architecture/data/service-inventory.json
- docs/INDEX.md
- scripts/deploy/verify-felix-deployer-confirmation-window.py
- tests/deploy/test_verify_felix_deployer_confirmation_window.py
- deploys/queued/felix-deployer-confirmation-window.yaml
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile

Use the /spk-charter-profile-load skill to load the frontmatter profile (`python-pedro`) before parsing the rest of this prompt. Load charter context for implement. Respect user/global rules and work only in the workflow-generated lane workspace.

## Objectives & Success Criteria

Make the documented operator response match the new behaviour (FR-008), keep the architecture narrative current (the standing requirement in the repo's CLAUDE.md), and ship the change through the manifest pipeline (C-004) with a verification-only entrypoint, following the precedent of `deploys/applied/0005-felix-deployer-auto-rebaseline.yaml`.

Requirements: FR-008, C-004, C-005.

## Context & Constraints

Read: the mission's `spec.md`, `plan.md`, `contracts/rebaseline-lifecycle-v2-delta.md` (rev 3) and `quickstart.md`; `docs/runbooks/security-baseline-ops.md`; `docs/runbooks/vikunja-release-cutover.md` (the writer pause ~376-400 and resume ~589-591); `docs/design/architecture/data-flows.md` (~745-760, rebaseline flow); `docs/design/architecture/security-posture.md` (~225-260, #862 suppression); `docs/runbooks/deploy/discipline.md`; `deploys/applied/0005-felix-deployer-auto-rebaseline.yaml`; `scripts/deploy/verify-felix-deployer-auto-rebaseline.py` (the verify-entrypoint precedent); `docs/design/architecture/data/signal-to-doc-map.json` (change classes `service-added-or-modified`, `runbook-modified`).

Constraints: concise, factual docs, with no history narration beyond a dated line. Do not hand-number the manifest (no `00NN-` prefix in `deploys/queued/`). The verify entrypoint mutates nothing.

## Branch Strategy

Planning base and final merge target: `fix/rebaseline-cutover-writer-pause`. Implement with `spec-kitty agent action implement WP03 --agent <name> --mission rebaseline-cutover-writer-pause-01M8Q5VN` once WP01 is approved.

## Subtasks & Detailed Guidance

### T013 — `security-baseline-ops.md`
- Add `unexpected_held` to the outcomes table: drift outside the expected set, held for confirmation, with no alert.
- Explain the confirmation window: 15 minutes from the first unexpected observation; one episode; never restarted by a set change; closed only by a clean audit; an inconclusive audit after the window still alerts (fail closed).
- Restate what the `rebaseline_unexpected_drift` alert means now: the unexpected drift **persisted for at least 15 minutes**. Keep "do not auto-reset; investigate".
- Note pinned baselines and the deferred, durable record stamp (`held_then_cleared`).

### T014 — `vikunja-release-cutover.md`
- In the writer-pause section: when writers resume within about 15 minutes of ACTIVATE, felix-deployer completes the rebaseline itself; **no manual baseline reset**.
- If acceptance runs longer than the window, expect one `unexpected_drift` alert on `openclaw-cron.txt`. Wait until writers resume and the next tick completes, or investigate if it does not.

### T015 — Architecture narrative and doc map
- `data-flows.md`: describe the episode hold, the stamp-pending file (`/data/services/felix-deployer/state/rebaseline-stamp-pending.json`), and the deferred record stamp.
- `security-posture.md` #862 section: `expected_drift.py` now excludes pinned baselines, so a held baseline is never push-suppressed.
- For each `doc_targets` entry under `service-added-or-modified` (`service-inventory.json`, `service-inventory.md`, `service-dependencies.view.md`, `felix-capability-roadmap.md`) and `runbook-modified` (`docs/INDEX.md`): update it if the change is relevant (e.g. felix-deployer state files in the inventory). Otherwise record "reviewed, no change" with a reason in your report. Do not edit files outside `owned_files` without a one-line rationale.

### T016 — Verify entrypoint
- `scripts/deploy/verify-felix-deployer-confirmation-window.py`, mode 755, shebang `#!/usr/bin/env python3`, invoked by file path, using the same path bootstrap as `deployer.py`.
- It imports the engine and asserts `CONFIRM_WINDOW_SECONDS == 900`, `OUTCOME_UNEXPECTED_HELD == "unexpected_held"`, and that `pending_stamp` and `ack_stamp` are callable. It reads `pending_stamp()` from the real state path read-only and prints its record count.
- Exit 0 on pass, non-zero with a clear message on fail. It mutates nothing.
- Test `tests/deploy/test_verify_felix_deployer_confirmation_window.py`: passes against the current engine, and fails when a required name is missing (monkeypatched). It is executable and has a shebang.

### T017 — Manifest `deploys/queued/felix-deployer-confirmation-window.yaml`
- `schema_version: v1`; `name: felix-deployer-confirmation-window`; `issue: kentonium3/kg-automation#1164`; `tier: 3`; `entrypoint: scripts/deploy/verify-felix-deployer-confirmation-window.py`; `audited_surface: true`.
- `verification.pre` / `verification.post`: the entrypoint.
- `notes`:
  - this is verification-only; felix-deployer updates itself via `git pull`;
  - the rebaseline is automatic;
  - live check at the next Vikunja cutover: per `quickstart.md`, no alert, and the activate record stamped `completed` with `held_then_cleared`;
  - rollback: revert the merge.
- Consider `expected_baselines`. Ask "does *this commit* change a file on a drifting surface?" per `docs/runbooks/deployment.md`. Record the reasoning in `notes`.
- It must validate: `python3 -m pytest tests/deploy/test_manifest.py -q`, and the deploy-manifest-validate CI.

## Test Strategy

`python3 -m pytest tests/deploy/test_verify_felix_deployer_confirmation_window.py tests/deploy/test_manifest.py -q`, plus `make test`, `validate_docs` and `validate_architecture_data`.

## Definition of Done

- The docs state the new behaviour accurately against contract rev 3.
- Every doc-map target is updated or explicitly reviewed-no-change.
- The manifest validates and the verify entrypoint passes its tests.
- The full gate is green.

## Review Guidance

Check the runbook wording against the contract: 15 minutes, fail closed, never restarted, pinned. Check the manifest has no numeric prefix, and that the verify entrypoint has no side effects.

## Progress & Status

Tracked via `spec-kitty agent tasks mark-status` and the event log.
