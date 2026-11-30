# Tasks: Rebaseline survives the cutover writer pause

**Mission**: `rebaseline-cutover-writer-pause-01M8Q5VN` · **Issue**: kentonium3/kg-automation#1164
**Planning base and merge target**: `fix/rebaseline-cutover-writer-pause`
**Authoritative design**: `contracts/rebaseline-lifecycle-v2-delta.md` (revision 3) and `data-model.md` (revision 2). Where a prompt and the contract disagree, the contract wins; report the conflict.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | Token v2 fields, preserved by `observe` and `fold_manifest_baselines` | WP01 | |
| T002 | Episode window in `reconcile`: open, hold, escalate, close, pin | WP01 | |
| T003 | Fail-closed escalation on an inconclusive audit after the window | WP01 | |
| T004 | Awaiting-stamp queue and the stamp-pending file (merge, ordering, `pending_stamp`, `ack_stamp`) | WP01 | |
| T005 | Set-keyed alert key in reconcile results; legacy marker handling | WP01 | |
| T006 | `expected_drift.py` subtracts `pinned_unexpected` from the fresh expected set | WP01 | [P] |
| T007 | Engine tests, each paired with a same-fixture positive control | WP01 | |
| T008 | Tick passes `applied_record_paths`, logs `unexpected_held`, no alert | WP02 | |
| T009 | Tick-start retry of the stamp-pending file; stamp `stamp_targets`; idempotent replay; per-record `ack_stamp` | WP02 | |
| T010 | Alert dedupe on the engine's set key (`notify.py` + `_maybe_dispatch_rebaseline_alert`) | WP02 | |
| T011 | Schema: optional `rebaseline.held_then_cleared` / `held_since_utc`; `applied.py` passes them through | WP02 | [P] |
| T012 | Tick-path tests on the real `run_tick` path, with paired controls | WP02 | |
| T013 | `security-baseline-ops.md`: `unexpected_held`, window, alert meaning, no reset for a cutover pause | WP03 | [P] |
| T014 | `vikunja-release-cutover.md`: writer pause needs no manual reset when resumed within the window | WP03 | [P] |
| T015 | Architecture narrative: `data-flows.md`, `security-posture.md` (#862 section), and the signal-to-doc-map targets reviewed | WP03 | [P] |
| T016 | Verification-only deploy entrypoint and its test | WP03 | |
| T017 | `deploys/queued/felix-deployer-confirmation-window.yaml` manifest | WP03 | |

## WP01 — Engine: episode window and engine-owned state

**Goal**: implement contract C1/C2/C5 revision 3 in `rebaseline.py`, plus the pinned subtraction in `expected_drift.py`, test-first.
**Priority**: P1 (MVP). **Dependencies**: none.
**Independent test**: `python3 -m pytest tests/deploy/test_rebaseline.py tests/deploy/test_rebaseline_episode.py tests/deploy/test_expected_drift.py -q`.
**Prompt**: [tasks/WP01-engine-episode-window.md](tasks/WP01-engine-episode-window.md)

T001 Token v2 fields, preserved by `observe` and `fold_manifest_baselines` (WP01)
T002 Episode window in `reconcile`: open, hold, escalate, close, pin (WP01)
T003 Fail-closed escalation on an inconclusive audit after the window (WP01)
T004 Awaiting-stamp queue and the stamp-pending file (WP01)
T005 Set-keyed alert key in reconcile results; legacy marker handling (WP01)
T006 `expected_drift.py` subtracts `pinned_unexpected` (WP01)
T007 Engine tests with paired positive controls (WP01)

**Risks**: the security property. A persisting unexpected drift must escalate within one window whatever the set does.

## WP02 — Tick consumes engine results; alert dedupe; schema

**Goal**: wire the tick to the engine's new contract (no token writes in the tick), set-keyed alert dedupe, durable and idempotent record stamping, and the schema extension.
**Priority**: P1. **Dependencies**: WP01.
**Independent test**: `python3 -m pytest tests/deploy/test_tick_rebaseline.py tests/deploy/test_tick_episode.py tests/deploy/test_notify.py tests/deploy/test_applied.py tests/deploy/test_manifest_schema.py -q`.
**Prompt**: [tasks/WP02-tick-wiring-dedupe-schema.md](tasks/WP02-tick-wiring-dedupe-schema.md)

T008 Tick passes `applied_record_paths`, logs `unexpected_held`, no alert (WP02)
T009 Tick-start retry; stamp `stamp_targets`; idempotent replay; per-record ack (WP02)
T010 Alert dedupe on the engine's set key (WP02)
T011 Schema and `applied.py` pass-through (WP02)
T012 Tick-path tests with paired controls (WP02)

**Risks**: watermark (C4). The later-tick stamp commit must join `own_commit_shas` before the watermark advances.

## WP03 — Runbooks, architecture docs, deploy manifest

**Goal**: documentation that matches the new behaviour (FR-008), plus the verification-only deploy that ships it (C-004).
**Priority**: P2. **Dependencies**: WP01 (the verifier imports the engine constants).
**Independent test**: `python3 -m pytest tests/deploy/test_verify_felix_deployer_confirmation_window.py -q` plus `validate_docs` and `validate_architecture_data`.
**Prompt**: [tasks/WP03-docs-and-deploy.md](tasks/WP03-docs-and-deploy.md)

T013 `security-baseline-ops.md` (WP03)
T014 `vikunja-release-cutover.md` (WP03)
T015 Architecture narrative and doc-map targets (WP03)
T016 Verification-only deploy entrypoint and test (WP03)
T017 Deploy manifest (WP03)

## Sequencing

WP01, then WP02 and WP03 in parallel (both depend only on WP01).
