---
work_package_id: WP02
title: Tick consumes engine results; set-keyed alert dedupe; schema
dependencies:
- WP01
requirement_refs:
- FR-005
- SC-001
- SC-002
- SC-003
planning_base_branch: fix/rebaseline-cutover-writer-pause
merge_target_branch: fix/rebaseline-cutover-writer-pause
branch_strategy: Planning artifacts for this mission were generated on fix/rebaseline-cutover-writer-pause. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into fix/rebaseline-cutover-writer-pause unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-rebaseline-cutover-writer-pause-01M8Q5VN
base_commit: fcbb548d88d19963b662aac0ca30b10eafaf7d37
created_at: '2026-11-30T22:56:24.918849+00:00'
subtasks:
- T008
- T009
- T010
- T011
- T012
phase: Integration
history:
- at: '2026-11-30T23:00:00Z'
  actor: claude-code
  action: Prompt generated via spec-kitty-tasks
agent_profile: python-pedro
authoritative_surface: scripts/deploy/felix-deployer/_tick.py
create_intent:
- tests/deploy/test_tick_episode.py
execution_mode: code_change
owned_files:
- scripts/deploy/felix-deployer/_tick.py
- scripts/deploy/felix-deployer/notify.py
- scripts/deploy/lib/applied.py
- deploys/schema/manifest-v1.schema.json
- tests/deploy/test_tick_rebaseline.py
- tests/deploy/test_tick_episode.py
- tests/deploy/test_notify.py
- tests/deploy/test_applied.py
- tests/deploy/test_manifest_schema.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile

Use the /spk-charter-profile-load skill to load the frontmatter profile (`python-pedro`) before parsing the rest of this prompt. Load charter context for implement. Respect user/global rules and work only in the workflow-generated lane workspace.

## Objectives & Success Criteria

Wire felix-deployer's tick to the WP01 engine contract (`contracts/rebaseline-lifecycle-v2-delta.md`, rev 3):
- the tick **never writes** the token or the stamp-pending file directly; it passes inputs in and acts on results;
- alert dedupe is keyed per set;
- applied records are stamped once with the final outcome, durably and idempotently;
- the record schema accepts the new annotation keys.

Requirements: FR-001, FR-005, FR-006, NFR-003, SC-001, SC-003, C-004.

## Context & Constraints

Read first:
- the contract (rev 3), `data-model.md` and `plan.md` IC-02/IC-05;
- WP01's merged `rebaseline.py`: the new `reconcile(applied_record_paths=...)`, `OUTCOME_UNEXPECTED_HELD`, `stamp_targets`, `alert_key`, `pending_stamp()` and `ack_stamp()`;
- `scripts/deploy/felix-deployer/_tick.py`: reconcile dispatch ~860-900, the applied-record stamp second commit ~902-990 (crash-safe; the SHA goes into `own_commit_shas` before the watermark advances, C4), and `_maybe_dispatch_rebaseline_alert` ~1091-1150, which today does a token read-modify-write for dedupe;
- `scripts/deploy/felix-deployer/notify.py` `dispatch_rebaseline_alert` (dedupe on `event_key in alerts_emitted`, ~213);
- `scripts/deploy/lib/applied.py` `stamp_rebaseline` (~138, re-validates against the schema);
- `deploys/schema/manifest-v1.schema.json` `properties.rebaseline` (`additionalProperties: false`).

Constraints: the tick never raises (NFR-001 of v1). The watermark rule (C4) still holds for later-tick stamp commits. Use `tests/deploy/conftest.py` isolation.

## Branch Strategy

Planning base and final merge target: `fix/rebaseline-cutover-writer-pause`. The lane is from `lanes.json`; implement with `spec-kitty agent action implement WP02 --agent <name> --mission rebaseline-cutover-writer-pause-01M8Q5VN`. WP02 depends on WP01 being approved.

## Subtasks & Detailed Guidance

### T008 — Pass inputs; log held; no alert
**Steps**:
1. Collect this tick's applied record paths (repo-relative) **before** calling reconcile, and pass them as `reconcile(applied_record_paths=...)`.
2. Log `rebaseline_reconcile` with outcome `unexpected_held`, including `drifted`, `unexpected` and `episode_since_utc`.
3. `_maybe_dispatch_rebaseline_alert` maps only `unexpected_drift` (plus `failed` and `stale`, as today) to alerts. `unexpected_held` maps to nothing.
4. Remove the v1 "stamp when outcome != not_required on the apply tick" behaviour; stamping is now driven only by `stamp_targets` (T009).
**Validation**: on the tick path, an apply tick whose audit shows unexpected drift → logged `unexpected_held`, **no** notify call, record unstamped. **Control:** the same fixture past the window → exactly one notify call.

### T009 — Stamping from the engine, durable and idempotent
**Steps**:
1. **At tick start**, before pull and queue: `pending = _rebaseline.pending_stamp()`. If present, attempt to stamp those records.
2. After reconcile: if `stamp_targets` is non-empty, the engine has already merged them into the stamp-pending file. Read `pending_stamp()` and stamp **all** its records, which also picks up any left from earlier ticks.
3. For each record: if its `rebaseline:` block already equals the target annotation → treat it as stamped with no write. This is idempotent replay after a crash between commit and ack. Otherwise call `_applied.stamp_rebaseline(path, annotation)`.
4. Commit the successfully stamped files in **one** second commit, on the existing crash-safe path; append the SHA to `own_commit_shas` before the watermark advances. Then `ack_stamp(stamped_ok)` with **only** the records that were stamped and committed, plus the already-equal ones. Failures stay pending and are retried next tick.
5. Build the annotation from the outcome plus the engine-provided extra (`held_then_cleared`, `held_since_utc`).
**Validation**:
- held, then the resolving tick → record stamped `completed` with `held_then_cleared: true`, in a commit whose SHA is in `own_commit_shas`, watermark advanced past it. **Control:** an expected-only deploy stamps on its apply tick as before (no hold extra).
- simulated commit failure → targets remain pending; next tick stamps them.
- crash after commit, before ack (stamp-pending still present, records already equal) → next tick acks with no new commit.

### T010 — Set-keyed alert dedupe
**Steps**:
1. Use the engine's `alert_key` as the dedupe key for `unexpected_drift` in `_maybe_dispatch_rebaseline_alert` and `notify.dispatch_rebaseline_alert`. Parameterise the key; keep `rebaseline_failed` and `stale_ntfy` as they are.
2. A bare legacy `unexpected_drift` entry must not suppress a set-keyed alert.
3. The tick still persists the updated `alerts_emitted`. Route that write through a small engine helper (e.g. `_rebaseline.record_alert(key)`) rather than a tick-side read-modify-write; add that helper in this WP only if WP01 did not provide one, with a one-line out-of-map rationale.
**Validation**: same set twice on one token → one notify. Two different sets → two notifies. A token carrying a legacy bare marker → the new set-keyed alert still sends.

### T011 — Schema and `applied.py`
**Steps**: add the optional `held_then_cleared` (boolean) and `held_since_utc` (string, date-time format, as the sibling `at_utc` uses) to `properties.rebaseline`, keeping `additionalProperties: false`. `stamp_rebaseline` accepts and writes them.
**Validation (in `tests/deploy/test_manifest_schema.py` / `test_applied.py`)**: an annotation with the two keys validates and round-trips. **Control:** an annotation with an unknown key is still rejected.

### T012 — Tick-path tests
- Put the new tests in `tests/deploy/test_tick_episode.py`. Drive the **real tick entry point** used by `tests/deploy/test_tick_rebaseline.py`, with its fixtures (fake git, injected audit runner, temp state dir), not helpers alone.
- Amend existing tick tests only where the contract intentionally changes v1 (apply-tick stamping on non-final outcomes), with a comment naming the clause.
- Every suppression assertion gets a same-fixture positive control.

## Test Strategy

TDD, red first. Run `python3 -m pytest tests/deploy/test_tick_rebaseline.py tests/deploy/test_tick_episode.py tests/deploy/test_notify.py tests/deploy/test_applied.py tests/deploy/test_manifest_schema.py -q`, then the full `make test`, `validate_docs` and `validate_architecture_data`.

## Definition of Done

- T008-T012 validations pass, with red-before-green evidence.
- `_tick.py` contains no direct `write_token` / `read_token` read-modify-write for v2 fields.
- `make test` is green.

## Review Guidance

Check C4: every later-tick stamp commit SHA lands in `own_commit_shas` before the watermark write, so it is never re-observed as an audited change. Check that partial stamp failure never acks the failed records, and that no path alerts on `unexpected_held`.

## Progress & Status

Tracked via `spec-kitty agent tasks mark-status` and the event log.
