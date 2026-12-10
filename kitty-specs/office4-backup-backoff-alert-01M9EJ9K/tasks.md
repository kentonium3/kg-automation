# Tasks: office4 backup: backoff retries and early missed-run alert

**Mission**: `office4-backup-backoff-alert-01M9EJ9K` (kentonium3/kg-automation#1205)
**Planning base / merge target**: `feat/office4-backup-backoff-alert`
**Inputs**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/deadline-rule.md](contracts/deadline-rule.md), [quickstart.md](quickstart.md)
**Delivery posture**: lean-delivery@1. The resolved block is in plan.md, and every WP prompt quotes it verbatim.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | `scripts/canary/deadline.py` pure evaluator + `tests/canary/test_deadline.py` | WP01 | [P] |
| T002 | Nightly-key stage in `scripts/canary/run.py` + multi-night `run_pass` scenario | WP01 | |
| T003 | `check_deadline` in the architecture-data validator + test | WP01 | [P] |
| T004 | `deadline` block on `office4-restic-backup` in service-inventory.json (+ schedule text) | WP01 | |
| T005 | Exponential restart backoff and start limit in `office4-backup.service` | WP02 | [P] |
| T006 | `tests/office4/backup/test_retry_schedule.py` (schedule, cap, never-block-next-night) | WP02 | [P] |
| T007 | `scripts/deploy/verify-office4-backup-deadline.py` + test | WP02 | |
| T008 | `deploys/queued/office4-backup-deadline.yaml` verification-only manifest | WP02 | |
| T009 | `docs/runbooks/office4-backup-ops.md`: retry schedule, missed page, reset-failed, installer re-run | WP02 | [P] |
| T010 | Architecture docs per the spec's Architecture Impact list | WP02 | [P] |

**Why two WPs (2026-12-10):** a first draft had three: office4 retry, canary rule, deploy and docs. finalize-tasks' validate-only reported it would settle a 3-code-lane mission to `lanes_with_coord`. That topology carries several open defects on the installed build (spec-kitty#7919, #7927, #7916 and #7885, recorded in the spec-kitty-qa workaround registry), while ≤2 WPs settle to `single_branch`. The office4 unit change is small and needs no ordering against the docs, so it joins the deploy-and-docs WP. The content is unchanged.

## WP01 — office2 deadline rule in felix-canary

**Prompt**: [tasks/WP01-canary-deadline-rule.md](tasks/WP01-canary-deadline-rule.md)
**Goal**: one page by 09:15 ET when no record arrived from office4 since 03:20 ET; a recovered notice when one arrives; no interference with the component's stale/failed alerts. Priority P1.
**Independent test**: `pytest tests/canary/test_deadline.py tests/canary/test_run.py tests/tooling/test_validate_architecture_data_deadline.py`.
**Requirements**: FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-009, NFR-001, NFR-002, NFR-004, C-003, C-006.
**Dependencies**: none.

T001 `scripts/canary/deadline.py` pure evaluator + `tests/canary/test_deadline.py` (WP01)
T002 Nightly-key stage in `scripts/canary/run.py` + multi-night `run_pass` scenario (WP01)
T003 `check_deadline` in `tooling/scripts/validate_architecture_data.py` + test (WP01)
T004 `deadline` block on `office4-restic-backup` in `service-inventory.json` (WP01)

Sketch: evaluator first (contract §1), then wiring (§2, rulings 7–8), then the validator and the inventory, so the real inventory passes the new check.
Risks: midnight flip-back (judged-night rule); DST (use `ET_ZONE`, never bare `astimezone()`); suppressed recovery (route with `emit_on_first_seen=True`).

## WP02 — office4 retry schedule, deploy verification and docs

**Prompt**: [tasks/WP02-office4-retry-deploy-and-docs.md](tasks/WP02-office4-retry-deploy-and-docs.md)
**Goal**:
- Part A: a failed nightly run retries after waits of about 15, 25, 42, 71 and 120 minutes, with at most 6 attempts, and a failed night can never block the next night's run.
- Part B: ship WP01 through the manifest pipeline with a read-only verifier, and bring the runbook and architecture docs in line.

Priority P1.
**Independent test**: `pytest tests/office4/backup/test_retry_schedule.py tests/deploy/test_verify_office4_backup_deadline.py tests/deploy/test_manifest_schema.py`; `python3 tooling/scripts/validate_architecture_data.py`; `python3 tooling/scripts/validate_docs.py`.
**Requirements**: FR-001, FR-002, NFR-003, C-001, C-002, C-004, C-005, SC-001, SC-002.
**Dependencies**: WP01 (the verifier imports `scripts.canary.deadline`).

T005 Exponential restart backoff and start limit in `office4-backup.service` (WP02)
T006 `tests/office4/backup/test_retry_schedule.py` (WP02)
T007 `scripts/deploy/verify-office4-backup-deadline.py` + test (WP02)
T008 `deploys/queued/office4-backup-deadline.yaml` (WP02)
T009 `docs/runbooks/office4-backup-ops.md` updates (WP02)
T010 Architecture docs per the spec's Architecture Impact list (WP02)

Sketch: unit directives and their test first (independent of WP01); then the verifier and manifest (after WP01 is approved); then docs.
Risks:
- systemd ignores a mistyped directive, so the test asserts exact names.
- The start-limit window must stay strictly under 23 h 50 min (the safety case).
- The verifier must mutate nothing and must not page.
- The docs must not claim the office4 change is live until Kent re-runs the installer.

## Parallelization

WP02 depends on WP01. Within WP02, Part A (T005–T006) does not need WP01's code, but the WP is claimed as a unit once WP01 is approved.
