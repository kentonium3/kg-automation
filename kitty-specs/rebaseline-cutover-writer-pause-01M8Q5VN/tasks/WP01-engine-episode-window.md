---
work_package_id: WP01
title: Engine — episode window and engine-owned state
dependencies: []
requirement_refs:
- FR-001
- FR-002
- FR-003a
- FR-004
- FR-006
- FR-007
- FR-009
- NFR-001
- NFR-002
- NFR-003
- C-001
- C-002
- FR-003
planning_base_branch: fix/rebaseline-cutover-writer-pause
merge_target_branch: fix/rebaseline-cutover-writer-pause
branch_strategy: Planning artifacts for this mission were generated on fix/rebaseline-cutover-writer-pause. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into fix/rebaseline-cutover-writer-pause unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-rebaseline-cutover-writer-pause-01M8Q5VN
base_commit: 54537fd6cedfdbc1cf17295a9d0183f76a13f8b5
created_at: '2026-11-30T22:29:11.883264+00:00'
subtasks:
- T001
- T002
- T003
- T004
- T005
- T006
- T007
phase: Foundation
history:
- at: '2026-11-30T23:00:00Z'
  actor: claude-code
  action: Prompt generated via spec-kitty-tasks
agent_profile: python-pedro
authoritative_surface: scripts/deploy/felix-deployer/
create_intent:
- tests/deploy/test_rebaseline_episode.py
execution_mode: code_change
owned_files:
- scripts/deploy/felix-deployer/rebaseline.py
- scripts/deploy/felix-deployer/expected_drift.py
- tests/deploy/test_rebaseline.py
- tests/deploy/test_rebaseline_episode.py
- tests/deploy/test_expected_drift.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

## ⚡ Do This First: Load Agent Profile

Use the /spk-charter-profile-load skill to load the frontmatter profile (`python-pedro`) before parsing the rest of this prompt. Load charter context for implement. Respect user/global rules and work only in the workflow-generated lane workspace.

## Objectives & Success Criteria

Implement revision 3 of `kitty-specs/rebaseline-cutover-writer-pause-01M8Q5VN/contracts/rebaseline-lifecycle-v2-delta.md` in the rebaseline **engine**, test-first. The engine owns every field of the pending token and the new stamp-pending file. `_tick.py` is **not** yours (WP02); do not edit it.

Success means:
- a persisting unexpected drift escalates to `unexpected_drift` on the first reconcile at or after `CONFIRM_WINDOW_SECONDS` (900) from the episode start, whatever the unexpected set does (alternating, growing, or overlapping with folds), and whether the audit is conclusive or not;
- an unexpected drift that clears inside the window never produces `unexpected_drift`;
- no deferred stamp target is ever lost across `observe`, intermediate outcomes, token deletion or a crash.

Requirements: FR-001, FR-002, FR-003a, FR-004, FR-006, FR-007, FR-009, NFR-001, NFR-002, NFR-003, C-001, C-002.

## Context & Constraints

Read first:
- `kitty-specs/rebaseline-cutover-writer-pause-01M8Q5VN/{spec.md,plan.md,data-model.md,research.md}` and `contracts/rebaseline-lifecycle-v2-delta.md` (rev 3 is authoritative);
- the v1 contract `kitty-specs/auto-rebaseline-on-deploy-01KVAYJN/contracts/rebaseline-lifecycle-v1.md`;
- `scripts/deploy/felix-deployer/rebaseline.py` in full. Key sites: `observe` ~256-380 (the merge rebuild at ~343-366 **drops unknown fields today**), `fold_manifest_baselines` ~467-560, `reconcile` ~779-906, `_within_grace` ~992, `_maybe_stale` ~1021, `rebaseline_and_verify` ~1063 (deletes the token on success, ~1157);
- `scripts/deploy/felix-deployer/expected_drift.py` (the #862 push-suppression reader of `expected_baselines`);
- `tests/deploy/conftest.py` (host-state isolation: never touch `/data`; use the injectable `token_path`, `audit_runner` and `baselines_dir`).

Constraints:
- Standard library only. Python 3.12 compatible. Atomic writes (`.tmp` + `os.replace`), as `write_token` already does.
- `schema_version` stays 1. All new fields are optional; malformed or partial fields are treated as absent, which opens a fresh episode at `now` (NFR-002). Never raise into the caller.
- Keep v1 behaviour for every path the contract does not amend (expected-only drift, clean audit, grace, stale, failed rebaseline).

## Branch Strategy

Planning base and final merge target: `fix/rebaseline-cutover-writer-pause`. Execution worktrees are allocated per computed lane from `lanes.json`. Implement with `spec-kitty agent action implement WP01 --agent <name> --mission rebaseline-cutover-writer-pause-01M8Q5VN`. Never pick a base branch by hand.

## Subtasks & Detailed Guidance

### T001 — Token v2 fields survive every write site
**Purpose**: today `observe`'s merge path rebuilds the token from scratch and keeps only a few fields, so a routine audited pull mid-hold would erase the episode and the awaiting-stamp queue (review finding, both reviewers).
**Steps**:
1. Define the v2 field names as module constants: `episode_since_utc`, `episode_unexpected`, `pinned_unexpected`, `episode_provenance`, `awaiting_stamp`.
2. In `observe`'s merge branch (~343-366), carry all v2 fields and every `alerts_emitted` entry from `existing` into the rebuilt token. Prefer a single helper, e.g. `_carry_v2(existing, new)`, used everywhere a token is rebuilt.
3. Audit every `write_token` / `clear_token` call site (`observe`, `fold_manifest_baselines`, `reconcile`, `_maybe_stale`, `rebaseline_and_verify`) and confirm each preserves the v2 fields or deliberately clears them per the contract. List the sites and their disposition in your final report.
**Validation**: a test runs `observe` (merge path) on a token holding an open episode, and asserts `episode_since_utc`, `pinned_unexpected` and `awaiting_stamp` are unchanged. **Positive control**, same fixture: a token without v2 fields stays without them, so the test can see presence and absence.

### T002 — Episode window in `reconcile`
**Purpose**: FR-001, FR-002, FR-003a, FR-009.
**Steps**:
1. Add `CONFIRM_WINDOW_SECONDS: int = 900` and `OUTCOME_UNEXPECTED_HELD = "unexpected_held"`; export both in `__all__`.
2. Add the keyword `applied_record_paths: Sequence[str] = ()` to `reconcile`.
3. Compute `E_eff = expected − pinned_unexpected` and `U = D − E_eff`. Use `E_eff` everywhere `expected` drives classification, including the `D ⊆ E` rebaseline branch, so a pinned baseline can never become "expected" (FR-009).
4. With `U ≠ ∅`:
   - no valid episode → open one: `episode_since_utc = now`, `episode_unexpected = sorted(U)`, pin U;
   - an episode is open → keep `episode_since_utc`, union U into `episode_unexpected` and `pinned_unexpected`;
   - then if `now − t0 < W`, return `unexpected_held` (token kept, no reset). Otherwise return `unexpected_drift`.
5. With `U = ∅`: if an episode existed, close it (remove `episode_since_utc` and `episode_unexpected`) and record `episode_provenance = {held_since_utc: t0, held_unexpected: [...]}`. Then proceed with the v1 classification against `E_eff`.
6. Result dicts keep their v1 keys (`drifted`, `expected`, `unexpected`), with `expected` reported as `E_eff`, and add `episode_since_utc` on held and alerted outcomes.
**Edge cases**: unparseable `episode_since_utc` → treat as no episode and open a fresh one at `now`. A clock skew where now < t0 → treat as within the window but never extend t0. The window must close only on `U = ∅` from a **conclusive** audit.
**Validation (all in `tests/deploy/test_rebaseline_episode.py`, driving the real `reconcile` with an injected `audit_runner` and a controllable clock)**:
- held then cleared: `{docker, cron}` then `{docker}` → `unexpected_held`, then `completed`, with no `unexpected_drift`. **Control:** the same `{docker, cron}` at t=0, 6, 12 and 18 minutes → `unexpected_drift` at 18.
- alternating `{X}` / `{X,Y}` every 6 minutes → `unexpected_drift` by 18 minutes.
- growing A, A+B, A+B+C → `unexpected_drift` by 18 minutes.
- fold mid-episode adding the held baseline to `expected_baselines` → still `unexpected_drift` at 18 minutes. **Control:** the same fold without a prior hold → expected drift → `completed`.
- an overdue tick, first observation then 40 minutes later → `unexpected_drift` at once.

### T003 — Fail closed on an inconclusive audit
**Purpose**: rev 3 of the contract. An audit that keeps failing must not suppress an expired episode.
**Steps**: in the inconclusive branch (~842-851): queue `applied_record_paths`, leave the episode untouched, and if an episode is open with `now − t0 ≥ W`, return `unexpected_drift` for `episode_unexpected`. Otherwise return `inconclusive`. Keep `last_check_utc` and the stale handling as v1.
**Validation**: open episode, then inconclusive audits at 6, 12 and 18 minutes → `inconclusive`, `inconclusive`, then `unexpected_drift`. **Control:** inconclusive audits with no episode → always `inconclusive`.

### T004 — Awaiting-stamp queue and the stamp-pending file
**Purpose**: FR-005 support, plus durability (rev 3 of the contract).
**Steps**:
1. Non-final outcomes (`unexpected_held`, `pending_clean`, `inconclusive`): append `applied_record_paths` to `awaiting_stamp` (de-duplicated, order kept) and return `stamp_targets: []`.
2. Final outcomes (`completed`, `cleared_clean`, `unexpected_drift`, `failed`):
   - `stamp_targets = awaiting_stamp ∪ applied_record_paths`;
   - the annotation extra `{held_then_cleared: True, held_since_utc}` goes in only when `episode_provenance` exists and the outcome is not `unexpected_drift`.
   - **First** merge-write the stamp-pending file `DEFAULT_STATE_DIR / "rebaseline-stamp-pending.json"`, with an injectable `stamp_pending_path`, as `{outcome, records: {path: annotation_extra_and_outcome}}`. A path present in both batches keeps the latest entry.
   - **Then** delete the token, or clear its `awaiting_stamp` if the token survives.
   - `rebaseline_and_verify` deletes the token today; restructure it so the stamp-pending write happens before that deletion.
3. Add `pending_stamp(path=None) -> dict | None` and `ack_stamp(stamped: Iterable[str], path=None)`. `ack_stamp` removes only the named records and deletes the file when it is empty. Neither raises on a missing or malformed file: malformed is logged and treated as empty for reads, and never deleted silently.
**Validation**:
- crash simulation: make the token deletion raise after the stamp-pending write → the targets are in the stamp-pending file. **Control:** a normal run.
- two final outcomes without an ack in between → both batches present (merge).
- `ack_stamp(["a"])` on `{a, b}` leaves `{b}`.

### T005 — Set-keyed alert key
**Steps**: on `unexpected_drift`, include `alert_key = "unexpected_drift:" + ",".join(sorted(U))` in the result. Do not touch `notify.py` (WP02 owns dedupe). Document in the docstring that a bare legacy `unexpected_drift` entry in `alerts_emitted` is ignored by the new key scheme, and that keys are token-scoped and never cleared on episode close.
**Validation**: two different sets on one token → two different `alert_key` values; the same set → the same key.

### T006 — `expected_drift.py` honours pinned baselines
**Purpose**: #862 push suppression must not silence the daily audit's push for a baseline the engine is holding as unexpected (C-001, FR-009).
**Steps**: in `fresh_expected_baselines`, return `expected_baselines − pinned_unexpected`. A malformed `pinned_unexpected` falls back to subtracting nothing and logs; this is read-only and must not raise.
**Validation (in `tests/deploy/test_expected_drift.py`)**: a token with expected `{docker, cron}` and pinned `{cron}` → `{docker}`. **Control:** with no pinned field → `{docker, cron}`.

### T007 — Engine test suite hygiene
- New tests go in `tests/deploy/test_rebaseline_episode.py`. Existing `tests/deploy/test_rebaseline.py` tests must stay green unchanged, except where a v1 assertion is intentionally amended by the contract (e.g. first-observation `unexpected_drift` now returns `unexpected_held`). Amend those with a comment naming the contract clause.
- Every "no alert" or "held" assertion has a same-fixture positive control (tactic `acceptance-criteria-non-vacuity`).
- Drive the production `reconcile` entry point, not private helpers.
- Use a controllable clock: inject `now`, or patch `_utc_now_iso` in the module.

## Test Strategy

TDD: write each T00x test first and see it fail on the current code. Note the failing output in your report. Then run `python3 -m pytest tests/deploy/test_rebaseline.py tests/deploy/test_rebaseline_episode.py tests/deploy/test_expected_drift.py -q` and the full `make test` before marking for review (`TMPDIR=/dev/shm` if `tmp_path` fails).

## Definition of Done

- All T001-T007 validations pass, with red-before-green evidence recorded.
- `make test` is green; `python3 tooling/scripts/validate_docs.py` and `validate_architecture_data.py` are OK.
- Your report lists every token write site and its v2 disposition (T001.3).
- No edits outside `owned_files`; any unavoidable exception is recorded with a one-line rationale.

## Review Guidance

Reviewers: try to find any sequence of audits (sets, inconclusives, folds, observes, restarts, clock skips) in which a persisting unexpected drift fails to reach `unexpected_drift` within one window, or in which a stamp target disappears. Check that `E_eff` is used consistently, and that the stamp-pending write precedes every token deletion.

## Progress & Status

Tracked via `spec-kitty agent tasks mark-status` and the event log.
