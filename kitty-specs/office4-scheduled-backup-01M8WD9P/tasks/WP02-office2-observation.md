---
work_package_id: WP02
title: office2 observation — inventory, ledger, verification
dependencies:
- WP01
requirement_refs:
- FR-007
- FR-008
- FR-009
- FR-013
- NFR-001
- C-004
- SC-002
planning_base_branch: feat/office4-scheduled-backup
merge_target_branch: feat/office4-scheduled-backup
branch_strategy: Planning artifacts for this mission were generated on feat/office4-scheduled-backup. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/office4-scheduled-backup unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-office4-scheduled-backup-01M8WD9P
base_commit: 6709ac17578da35e2655f05642dcfbb35b280a0f
created_at: '2026-12-02T23:14:35.278841+00:00'
subtasks:
- T007
- T008
- T009
- T010
- T011
phase: Observation
history:
- at: '2026-12-02T22:40:00Z'
  actor: claude-code
  action: Prompt generated via spec-kitty-tasks
agent_profile: python-pedro
authoritative_surface: tests/office4/backup/
create_intent:
- tests/office4/backup/test_ledger_reconciliation.py
- tests/office4/backup/test_observer_rules.py
- tests/office4/backup/test_observer_targets.py
- scripts/deploy/verify-office4-backup-observed.py
- tests/deploy/test_verify_office4_backup_observed.py
execution_mode: code_change
owned_files:
- docs/design/architecture/data/service-inventory.json
- tests/office4/backup/test_ledger_reconciliation.py
- tests/office4/backup/test_observer_rules.py
- tests/office4/backup/test_observer_targets.py
- scripts/deploy/verify-office4-backup-observed.py
- tests/deploy/test_verify_office4_backup_observed.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile

Use the /spk-charter-profile-load skill to load the frontmatter profile (`python-pedro`) before parsing the rest of this prompt. Load charter context for implement. Respect user/global rules and work only in the workflow-generated lane workspace.

## Objectives & Success Criteria

Make office2's existing felix-canary able to judge office4's backup record, with **no canary code change** (C-004):
- register the inventory component at `status: planned`;
- prove its `key_ledger` reconciles with the real producer from WP01;
- prove every unhealthy rule fires, each with a healthy control;
- prove the planned/active gate;
- author the verification-only deploy entrypoint used at activation.

**Authoritative design**: contract rev 2 §3, and `data-model.md` rev 2 ("Entity: inventory component" and the record table). The key-ledger contract is `kitty-specs/pointer-key-ledger-01M189P6/contracts/key-ledger.md`. Its 8 + 1 structural rules are enforced by `tooling/scripts/validate_architecture_data.py`.

Done when the tests below are green, `make test` is green, `validate_architecture_data` reports 0 findings, and ruff is clean (diff-scoped).

## Context

- **Reuse these; do not copy them:**
  - `scripts/canary/ledger.py` (`evaluate`, `cause_text`);
  - `scripts/canary/probes.py` (`_probe_freshness_with_ledger`, the global 5-minute future-skew guard);
  - `scripts/canary/registry.py` (`load_targets`, `ALERT_ELIGIBLE_STATUSES`; unknown `type` is skipped silently, so the type spelling matters: **`systemd_user_timer`**);
  - `tests/canary/ledger_reconcile.py` (`load_ledgers`, `assert_reconciles`, `assert_selection_matches`, `assert_harness_paths_exist`, `EmissionResult`).
- **Worked example to mirror:** `tests/office2/restic_backup/test_ledger_reconciliation.py`. Its selection floor derives the ledger set from the inventory, so adding a second ledgered component must keep it green. Run it.
- **Outcome classes** (contract §3 table): adjudicated failure or stale anchor → `unhealthy`; missing, unreadable or malformed record → `unknown`; `snapshot_count: null` → `unknown`; `repo_fs_free_bytes: null` → `unhealthy`.

## Subtasks

### T007 — Inventory entry

Add a `services[]` entry to `docs/design/architecture/data/service-inventory.json`:
- `name: office4-restic-backup`, `type: systemd_user_timer`, `schedule: "OnCalendar=*-*-* 03:30:00 (Persistent, ±10 min)"`, `host: office4`, `observed_on: office2`;
- `repository: sftp:office2-backup:/repo (office2 /mnt/backups/office4/repo)`, `password_file: /etc/restic/office4-password (office4)`;
- `backup_sources: ["/home/kgale"]`, `backup_excludes` (mirror WP01's `excludes.txt`; add a test that they are equal);
- `deployed_by: manual`, `status: planned`, `risk_tier: 2`, `purpose`, `updated_by: "#913 office4-scheduled-backup-01M8WD9P"`;
- dependencies: office2 LAN sshd, `/mnt/backups` mounted.
- `health_check`:
  - `method: state-file`, `state_path: /mnt/backups/office4/state/last-backup.json`, `max_age_seconds: 100800`, `timeout_seconds: 5`;
  - an `expected` prose field explaining the two good-sets (#902), the true-UTC anchor, the sticky integrity, and why there is no suppress window;
  - `key_ledger` exactly per the data-model table: adjudicated predicates, `diagnostic_only` reasons, `reconciliation_harness: tests/office4/backup/test_ledger_reconciliation.py`, and `cause{key: failure_reason, codes:{…5 codes…}}`.

Update the top-level `updated_by`, and run the validator.

### T008 — Reconciliation harness (`tests/office4/backup/test_ledger_reconciliation.py`)

- Execute the **real** `scripts/office4/backup/office4-backup.sh` under WP01's fake-command harness. Import WP01's `conftest.py` fixtures; do not duplicate them. If a fixture you need is missing, add it to a new helper module in your owned paths, or ask the lead to amend WP01.
- `assert_reconciles(emitted, ledger, "office4-restic-backup")` on the happy, preflight-failure and backup-failure paths.
- Assert the declared harness path is this file.
- Assert `assert_selection_matches` still holds with two ledgered components.

### T009 — Per-rule observer tests (`test_observer_rules.py`)

Through `evaluate` plus the probe freshness path, with the real inventory ledger and a fixed `now`. Each case is an unhealthy fixture **and** a same-fixture healthy control:
1. `restic_exit_code` 1 (and 127) → unhealthy; 3 → ok.
2. `prune_exit_code` 3 → **unhealthy** (never merged with the restic set); 0 → ok.
3. Anchor 28 h + 1 s old → unhealthy; 27 h 59 m → ok. Future-dated beyond 5 min → unhealthy.
4. `files_processed` 0 → unhealthy; 1 → ok.
5. `source_roots_present` false → unhealthy.
6. `repo_fs_free_bytes` below 50 GiB, and `null` → unhealthy; above → ok.
7. `integrity_check_passed` false → unhealthy; true or null → ok. `last_integrity_check_utc` older than 9 days → unhealthy.
8. `snapshot_count` 1 → unhealthy; 2 → ok; null → unknown.
9. Wrong `producer` or `schema_version` → unhealthy.
10. **Bounded failed-upload delay (C7):** a healthy record whose anchor ages across 28 hours (the office2 copy frozen) → ok just before, unhealthy just after.
11. Missing file, unreadable file (mode 000, skip when running as root) and malformed JSON → `unknown`, through the probe path. Assert the class.
12. `cause_text` for each of the 5 codes renders the plain-words text.

### T010 — Target gate (`test_observer_targets.py`)

`load_targets` against the real inventory:
- `status: planned` yields **no** target for `office4-restic-backup`;
- a fixture copy with `status: active` yields a target whose pointer path is the `state_path` and whose ledger is attached;
- a fixture with the wrong type spelling `systemd-user-timer` is rejected by `validate_architecture_data` (the guard the review found).

### T011 — Verification-only deploy entrypoint

`scripts/deploy/verify-office4-backup-observed.py`, mode 755 (and `git update-index --chmod=+x`; `git add` clobbers chmod). Run on office2 by felix-deployer as `claude` when the lead queues `deploys/queued/office4-backup-observed.yaml` at activation. **Do not create the manifest in this WP; it would apply at merge, while the entry is still planned.** It:
- loads the inventory;
- asserts the entry is `active` and that `load_targets` includes it;
- asserts the state file exists and is readable;
- runs `evaluate` and asserts `ok`;
- exits 0 or non-zero with one plain line, never printing record values beyond keys and outcome.

Follow the existing verify-entrypoint pattern (for example `scripts/deploy/verify-felix-deployer-confirmation-window.py` and its test). Test it with fixture inventories and records: active plus healthy gives 0; planned, missing or unhealthy gives non-zero.

## Definition of Done

- T007–T011 done, red then green, with paired controls.
- `tests/office2/restic_backup` and `tests/canary` stay green.
- The validator reports 0 findings.
- The entrypoint is executable in git.
- Scoped commits.

## Risks

- `load_targets` may need office2 paths to exist. Use its injection points or `tmp_path` copies; never touch `/data` or `/mnt` (see #933).
- The inventory's `expected` prose is read by humans. Keep it accurate to the contract.

## Reviewer Guidance

- Ledger equals the data-model.
- Type spelling is `systemd_user_timer`.
- Status is `planned`.
- No canary code changed.
- Every rule is paired.
- The manifest is **not** present.
- The entrypoint is executable.
