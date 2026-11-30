# Implementation Plan: Rebaseline survives the cutover writer pause

**Branch**: `kitty/mission-rebaseline-cutover-writer-pause-01M8Q5VN` → lands on `fix/rebaseline-cutover-writer-pause` → `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/rebaseline-cutover-writer-pause-01M8Q5VN/spec.md`. Tracking issue kentonium3/kg-automation#1164.

## Summary

felix-deployer's reconcile currently raises `unexpected_drift`, sends an ntfy alert and stamps the applied record on the **first** observation of drift outside the expected set. During a Vikunja cutover that first observation is the cutover's own writer pause. The next tick already self-heals and completes the rebaseline (verified in the 2026-11-30 tick log), but the false alert and stale stamp prompt an unnecessary manual reset.

The fix adds a **confirmation window** to the reconcile engine:
- An unexpected observation is **held**: a new non-alerting outcome `unexpected_held`, with the token kept. It is re-checked each tick.
- It escalates to today's alerting `unexpected_drift` once unexpected drift has persisted, with no clean audit in between, for the full window: 15 minutes of wall clock from the episode's first observation.
- One window per **episode** (rev 2): it runs from the first unexpected observation and a set change never restarts it. Held baselines are pinned, and an inconclusive audit after the window fails closed (rev 3).
- The applied record is stamped **once, with the final outcome** (planning decision 01M8Q6FN45NBK76FTXPTBVSH1K, option A). Records applied while the outcome is held are remembered in the token and stamped by the tick that resolves.

## Technical Context

**Language/Version**: Python 3.12 (office2 system `python3`; repo CI runs 3.12 and 3.13)
**Primary Dependencies**: standard library only (`json`, `datetime`, `pathlib`, `subprocess`); existing in-repo modules `scripts/deploy/felix-deployer/{rebaseline,_tick,notify}.py` and `scripts/deploy/lib/applied.py`. No new dependency (DIRECTIVE_051 not triggered).
**Storage**: the existing pending-token JSON at `/data/services/felix-deployer/state/rebaseline-pending.json` (atomic `.tmp` + `os.replace`), extended with optional episode fields; a new engine-owned `rebaseline-stamp-pending.json` beside it; applied deploy records `deploys/applied/NNNN-*.yaml` in git, with the `rebaseline` schema block extended by two optional keys (IC-05).
**Testing**: pytest, TDD (red first). Tests live in `tests/deploy/test_rebaseline.py` (engine) and `tests/deploy/test_tick_rebaseline.py` (tick path). They use the existing injectable `audit_runner` / `token_path` and the `tests/deploy/conftest.py` host-state isolation, and never touch `/data`. Every "no alert" assertion is paired with an "alerts" positive control on the same fixture, per the tactic `acceptance-criteria-non-vacuity`.
**Target Platform**: office2 (Ubuntu 24.04), felix-deployer systemd user timer (`OnUnitActiveSec=5min`, about 6-minute ticks in practice).
**Project Type**: single (existing repo layout).
**Performance Goals**: none new. The window adds no audit runs; reconcile already audits each tick while a token is pending.
**Constraints**: a persisting unexpected drift alerts within 20 minutes of first observation (NFR-001), **provided the deployer is ticking**. A stopped deployer raises no alerts at all; that is out of scope and covered by existing health checks. On an overdue tick the alert fires immediately, because the check is `now − t0 ≥ W`. The window is 15 minutes of wall clock, so the alert lands on the first tick at or after 15 minutes, which is the third tick at today's cadence. The tick never raises (NFR-002). No new operator step (C-003).
**Scale/Scope**: about 4 production files and 2 test modules changed, plus 2 runbooks and one deploy manifest.

## Charter Check

*GATE: checked before Phase 0 and re-checked after Phase 1.*

- **Change-Risk Taxonomy**: Tier 3, logic only (Python in the deployer). No host, network, schema or Docker change.
- **Rebaseline Obligation (#557)**: `scripts/deploy/felix-deployer/**` is an audited surface. The change ships through the `deploys/queued/` manifest pipeline, so felix-deployer rebaselines automatically. The merge commit records the disposition.
- **Deployment Constraints**: deploys via the manifest discipline (`docs/runbooks/deploy/discipline.md`). Following deploy 0005's precedent, the manifest is verification-only, because the deployer updates itself via `git pull`.
- **Testing Standards and Quality Gates**: TDD; `make test`, `validate_docs` and `validate_architecture_data` must be green locally and in CI.
- **Directive 6 (deterministic vs stochastic)**: entirely deterministic; no agent judgment in the path.
- **Engineering principles**: #14, checks distinguish verified-false from could-not-check: an inconclusive audit never resolves a hold (FR-007). Idempotency: the stamp happens once per record.

Result: **PASS**, no violations to justify. Re-checked after Phase 1: still PASS.

## Project Structure

### Documentation (this mission)

```
kitty-specs/rebaseline-cutover-writer-pause-01M8Q5VN/
├── spec.md
├── plan.md              # this file
├── research.md          # Phase 0
├── data-model.md        # Phase 1: token fields, outcome set, state machine
├── quickstart.md        # Phase 1: how to verify locally and live
├── contracts/
│   └── rebaseline-lifecycle-v2-delta.md   # delta to the v1 lifecycle contract
└── checklists/requirements.md
```

### Source Code (repository root)

```
scripts/deploy/felix-deployer/
├── rebaseline.py        # engine: window logic, unexpected_held outcome, token fields
├── _tick.py             # tick: alert gating, held-record bookkeeping, deferred stamp
└── notify.py            # set-keyed unexpected_drift dedupe (WP02)
scripts/deploy/lib/applied.py        # stamp_rebaseline: annotation may carry held_then_cleared
scripts/deploy/verify-felix-deployer-confirmation-window.py   # new, verification-only entrypoint
deploys/queued/felix-deployer-confirmation-window.yaml         # new manifest
docs/runbooks/security-baseline-ops.md                         # FR-008
docs/runbooks/vikunja-release-cutover.md                       # FR-008
tests/deploy/test_rebaseline.py, tests/deploy/test_tick_rebaseline.py
```

**Structure Decision**: extend the existing modules in place. The window is a classification concern, so it belongs in the engine, which is the single place that decides outcomes. The tick only gates alerts and stamps on the outcome it receives.

## Complexity Tracking

None. No charter violations.

## Implementation Concern Map

> **Revision 2 (2026-11-30)**, after the post-plan review: Codex gpt-6.1-sol, plus paula-patterns on Claude Opus 5.5. The authoritative design is `contracts/rebaseline-lifecycle-v2-delta.md` rev 2 and `data-model.md` rev 2. Changes from the first draft:
> - per-episode window, so a set change no longer restarts it (this closed an evasion);
> - pinned held baselines, so a later fold cannot absorb held evidence;
> - set-keyed alert dedupe;
> - the engine owns all state, so the tick does no token read-modify-write;
> - `observe` preserves the new fields;
> - a durable stamp-pending file;
> - a schema change;
> - deferred stamps on every non-final outcome.
>
> Spec FR-003 is amended to match; see the spec's Revision note.

### IC-01 — Episode window in the reconcile engine (engine owns all state)
- **Requirements**: FR-001, FR-002, FR-003 (rev), FR-004, FR-006, FR-007, FR-009, NFR-001, NFR-002, NFR-003.
- **What changes in `rebaseline.py`**:
  - `reconcile(applied_record_paths=...)` implements contract C2 rev 2: episode open and hold, escalation at `CONFIRM_WINDOW_SECONDS`, pinning, provenance, the awaiting-stamp queue, and the stamp-pending file write on final outcomes.
  - `observe` preserves the v2 fields.
  - New `pending_stamp()` / `ack_stamp()`.
  - Set-keyed alert keys returned in the result.
- **Risk**: the security property. Mitigations:
  - `episode_since_utc` never moves while any unexpected drift persists;
  - malformed fields open a fresh episode at `now`;
  - paired tests for alternating sets, growing sets, a fold during an episode, a restart, an observe during an episode, and irregular ticks — each with a same-fixture alerting control.

### IC-02 — Tick consumes engine results (no token writes)
- **Requirements**: FR-001, FR-005, SC-003.
- **What changes in `_tick.py`**:
  - At tick start, retry any `pending_stamp()` left by an earlier tick.
  - Pass this tick's applied record paths into `reconcile`.
  - Log `unexpected_held`, with no alert.
  - Stamp exactly the engine's `stamp_targets` in one second commit, with the SHA joining `own_commit_shas` before the watermark advances (C4), then call `ack_stamp()`.
  - Alert dedupe uses the engine-supplied set key.
- **What changes in `notify.py`**: the dedupe key is parameterised. `applied.py` is unchanged apart from passing the extended annotation through.
- **Risk**: watermark (C4) on a later-tick stamp commit. This is covered by the existing `own_commit_shas` mechanism and a test.

### IC-05 — Schema
- `deploys/schema/manifest-v1.schema.json`: add the optional `rebaseline.held_then_cleared` and `rebaseline.held_since_utc`. A schema test proves a stamp carrying them validates, with a control showing an unknown key is still rejected.

### IC-03 — Runbooks
- **Requirements**: FR-008.
- `security-baseline-ops.md`: add the `unexpected_held` outcome and the confirmation window, and state that the alert means the drift persisted for 15 minutes.
- `vikunja-release-cutover.md`: say that the writer pause no longer needs a manual baseline reset when writes resume within the window, and what to do if acceptance runs longer.

### IC-04 — Deploy and verification
- **Requirements**: C-004.
- New `deploys/queued/felix-deployer-confirmation-window.yaml`, Tier 3, `audited_surface: true`, with a verification-only entrypoint. The entrypoint imports the engine using the deployer's own path bootstrap and asserts `OUTCOME_UNEXPECTED_HELD` and `CONFIRM_WINDOW_SECONDS` exist. It mutates nothing.
- Live verification happens at the next Vikunja cutover: no `unexpected_drift` alert, and the activate record stamped `completed` with `held_then_cleared`.

## Architecture Impact

Change class `service-added-or-modified`, for the felix-deployer behaviour change. `signal-to-doc-map.json` lists its doc targets; the plan updates `security-baseline-ops.md`, the narrative for the deployer's rebaseline behaviour. `service-inventory.json` has no field affected: no new service, port, credential or data flow. Change class `runbook-modified` covers `vikunja-release-cutover.md`. The tasks step confirms the exact target list against the map.
