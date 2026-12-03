# Tasks: office4 scheduled backup

**Mission**: `office4-scheduled-backup-01M8WD9P` · **Issue**: kentonium3/kg-automation#913
**Planning base and merge target**: `feat/office4-scheduled-backup`
**Authoritative design**: `contracts/office4-backup-contract.md` (rev 2) and `data-model.md` (rev 2). Where a prompt and the contract disagree, the contract wins; report the conflict.
**Out of WP scope**: the live rollout (`quickstart.md` steps 2–11). The lead and Kent run it after the mission merges: Kent's Tier 0 setup, install, activation, restore test, and three nights.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | `excludes.txt` and the path-safety test: repository and password outside the source root (FR-003, FR-004) | WP01 | [P] |
| T002 | Producer core: EXIT trap, 127 sentinels, preflight with cause codes, stale-only unlock, `backup --host Office4 --json`, facts from this run's summary, true-UTC conversion | WP01 | |
| T003 | Retention (`forget --host Office4 --group-by host` 7/4/6/1 `--prune`) and integrity: rotating `--read-data-subset`, sticky failure, retry-after-failure, carry-forward guards | WP01 | |
| T004 | Measurements (`sftp df`, `stats`, host snapshot count across groups), atomic local record, upload batch (`put` → `chmod 640` → atomic `rename`), `upload_ok` | WP01 | |
| T005 | systemd user units (timeouts, bounded restart, `Persistent=true`), and the `non_office2_units` exemption class in the unit-coverage test | WP01 | [P] |
| T006 | Producer harness tests with fake `restic`/`sftp`/`date`: offsets −05:00 and −04:00, two path groups, sticky integrity, upload failure, early-exit records | WP01 | |
| T007 | Inventory entry `office4-restic-backup` (`systemd_user_timer`, `host: office4`, `observed_on: office2`, `status: planned`) with `key_ledger` and `cause` codes | WP02 | |
| T008 | Reconciliation harness `tests/office4/backup/test_ledger_reconciliation.py`, which runs the real producer | WP02 | |
| T009 | Per-rule tests through the real evaluator and probe freshness: 8 unhealthy conditions, healthy control, the 28-hour boundary, and the bounded failed-upload delay | WP02 | |
| T010 | `load_targets` test: planned is not a target; active yields the target with `pointer_path` and ledger | WP02 | [P] |
| T011 | Verification-only deploy entrypoint `scripts/deploy/verify-office4-backup-observed.py` and its test (the manifest itself is queued at activation) | WP02 | |
| T012 | sshd drop-in `20-office4-backup.conf` and its static directive test | WP03 | [P] |
| T013 | `setup-office4-backup-account.sh` (Tier 0, Kent-run): idempotent; refuses without a mountpoint; jail layout; repository move only if the destination is absent; `sshd -t`, `sshd -T -C`, conditional reload | WP03 | |
| T014 | `verify-office4-backup-access.sh`: the 8 checks of contract §4 | WP03 | |
| T015 | `install-office4-backup.sh` (office4, kgale): host-key fingerprint check, idempotent client stanza, units and excludes installed, timer **not** enabled | WP03 | |
| T016 | Tests for T013–T015 against fake `sshd`/`systemctl`/`ssh`/`sftp` (no real host touched) | WP03 | |
| T017 | Runbook `docs/runbooks/office4-backup-ops.md` (FR-014) | WP04 | [P] |
| T018 | Merge `docs/design/office4-backup.md` from the design branch and amend it to v0.3 (supersessions noted) | WP04 | [P] |
| T019 | Architecture data and narrative: `security-posture.md` (account plus monitoring gap), `credential-manifest.json`, `data-flows.json`, `network-topology.json` | WP04 | |
| T020 | Navigation per `signal-to-doc-map.json`: `docs/INDEX.md`, `DEVELOPER_PORTAL.md`, the ADR-0008 note | WP04 | |

## WP01 — office4 producer: backup script, record, units

**Goal**: implement contract §1, §2 and §6 test-first. **Priority**: P1 (MVP). **Dependencies**: none.
**Independent test**: `python3 -m pytest tests/office4/backup -q` and `python3 -m pytest tests/deploy/test_audited_surface_unit_coverage.py -q`.
**Prompt**: [tasks/WP01-office4-producer.md](tasks/WP01-office4-producer.md)

T001 `excludes.txt` and the path-safety test (WP01)
T002 Producer core (WP01)
T003 Retention and integrity (WP01)
T004 Measurements, record and upload (WP01)
T005 Units and the `non_office2_units` exemption (WP01)
T006 Producer harness tests (WP01)

## WP02 — office2 observation: inventory, ledger, verification

**Goal**: implement contract §3. Register the component at `planned`, prove the ledger reconciles with the real producer, and prove every rule. **Priority**: P1. **Dependencies**: WP01 (the emitted key set).
**Independent test**: `python3 -m pytest tests/office4/backup/test_ledger_reconciliation.py tests/office4/backup/test_observer_rules.py tests/canary -q`, and `python3 tooling/scripts/validate_architecture_data.py`.
**Prompt**: [tasks/WP02-office2-observation.md](tasks/WP02-office2-observation.md)

T007 Inventory entry and ledger (WP02)
T008 Reconciliation harness (WP02)
T009 Per-rule observer tests (WP02)
T010 `load_targets` test (WP02)
T011 Verification-only deploy entrypoint (WP02)

## WP03 — Access account, install and verify scripts

**Goal**: implement contract §4. Author everything Kent and the lead run during rollout. **No script is executed against a real host in this WP.** **Priority**: P1. **Dependencies**: none.
**Independent test**: `python3 -m pytest tests/office2/office4_backup_access -q`.
**Prompt**: [tasks/WP03-access-and-install.md](tasks/WP03-access-and-install.md)

T012 sshd drop-in (WP03)
T013 Account setup script (WP03)
T014 Access verifier (WP03)
T015 office4 installer (WP03)
T016 Script tests (WP03)

## WP04 — Runbook and architecture documentation

**Goal**: FR-014, plus the standing architecture-update directive. **Priority**: P2. **Dependencies**: WP02, WP03 (facts).
**Independent test**: `python3 tooling/scripts/validate_docs.py` and `python3 tooling/scripts/validate_architecture_data.py`.
**Prompt**: [tasks/WP04-runbook-and-architecture-docs.md](tasks/WP04-runbook-and-architecture-docs.md)

T017 Runbook (WP04)
T018 Design doc v0.3 (WP04)
T019 Architecture data and narrative (WP04)
T020 Navigation docs (WP04)

## Parallelism

WP01 and WP03 run in parallel. WP02 follows WP01. WP04 follows WP02 and WP03.
