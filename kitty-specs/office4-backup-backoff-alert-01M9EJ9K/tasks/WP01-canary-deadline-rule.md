---
work_package_id: WP01
title: office2 deadline rule in felix-canary
dependencies: []
requirement_refs:
- C-003
- C-006
- FR-003
- FR-004
- FR-005
- FR-006
- FR-007
- FR-008
- FR-009
- NFR-001
- NFR-002
- NFR-004
- SC-003
- SC-004
planning_base_branch: feat/office4-backup-backoff-alert
merge_target_branch: feat/office4-backup-backoff-alert
branch_strategy: Planning artifacts for this mission were generated on feat/office4-backup-backoff-alert. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/office4-backup-backoff-alert unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
agent: claude
history: []
agent_profile: python-pedro
authoritative_surface: scripts/canary/
create_intent:
- scripts/canary/deadline.py
- tests/canary/test_deadline.py
- tests/tooling/test_validate_architecture_data_deadline.py
execution_mode: code_change
owned_files:
- scripts/canary/deadline.py
- scripts/canary/run.py
- tests/canary/test_deadline.py
- tests/canary/test_run.py
- tooling/scripts/validate_architecture_data.py
- tests/tooling/test_validate_architecture_data_deadline.py
- docs/design/architecture/data/service-inventory.json
role: implementer
tags: []
tracker_refs: []
---

# Work Package Prompt: WP01 — office2 deadline rule in felix-canary

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile using the `/spk-charter-profile-load` skill (the profile named in this file's `agent_profile` frontmatter: `python-pedro`). Adopt its identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/office4-backup-backoff-alert`
- **Final merge target**: `feat/office4-backup-backoff-alert`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement` provides the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP01 --agent <name> --mission office4-backup-backoff-alert-01M9EJ9K`
- No dependencies. WP02 depends on this WP (its verifier imports the evaluator).

## Objective

Add a wall-clock deadline rule to felix-canary. If, by 09:00 America/New_York, no record has arrived from office4 since 03:20 ET that day, page once under a separate dedup key, `office4-restic-backup-nightly`. A late record sends the standard "recovered" notice. The component's own stale/failed alerts (key `office4-restic-backup`) must behave exactly as before.

**Authoritative design** (read all of it before coding):
- `contracts/deadline-rule.md`: §1 evaluator, §2 wiring, §3 alert, invariants I1–I6.
- `data-model.md`: inventory block, judged night, verdict table, dedup episode.
- `plan.md`: rulings 1, 2, 3, 4, 7 and 8, and the Test budget.

Code to read first:
- `scripts/canary/run.py`: `run_pass` (around 285), `_route` (around 362–440, including the `emit_on_first_seen` logic), `_build_alert`, `_SEVERITY_BY_OUTCOME` (around 79), `_route_crash_loop_scope` (the precedent for a synthetic component id), `_default_read_state`.
- `scripts/canary/dedup.py` `decide` (177–277): first-seen healthy does not emit; any outcome change emits; an unchanged bad outcome with an unchanged signal is suppressed; a changed signal waits for the 6 h window.
- `scripts/canary/registry.py` `load_targets` / `CanaryTarget` (`pointer_path`, `alert_eligible`).
- `scripts/common/et_datetime.py` (`ET_ZONE`, `to_et`). Never use bare `.astimezone()`; `tests/common/test_no_bare_astimezone.py` enforces this.
- `tests/canary/test_run.py` (helpers `_target`, `_inventory`, `_make_evaluate`, `_recording_emit`, `_paths`, `_read_ledger`).

## Delivery posture (quoted verbatim, lean-delivery@1; applies to your tests and to review)

**Lean delivery (Kent, 2026-12-05).** Working code first; real use shows which edge cases matter. Reviews look for real design misses, not licence to engineer for rare or theoretical cases.
1. Triage every finding as likely, plausible or rare. Fix likely ones, and any that could lose or corrupt data, leak a secret or weaken security. Fold plausible ones only when cheap (wording or one test). Rare ones get one line in known limitations or one follow-up issue: no defence, no test.
2. Every test names the risk it guards. One owning test per behaviour, at one layer. Don't duplicate what upstream or project CI already covers.
3. Budget tests up front: the plan states the test layers and must-cover security cases before work starts.
4. Caps: two review rounds per checkpoint (one for test-only or tooling fixes); after the cap the lead decides fix, accept with a note, or park. Harden test tools only when they actually gave a wrong result.
5. Quote this rule verbatim in every reviewer and test-author prompt. Paraphrase is where drift starts.
6. Lean audit at each mission or slice end: cut untested or non-normal-use machinery, and record any overrun with its reason.
Project charters may tighten or relax this; say so explicitly.

**Amendments in force:**
- none

posture: lean-delivery@1 body:sha256:b80b2dba46e1504ac6ac985259cd10397063614701de8a131603f35ef4bdc2cc block:sha256:bcfacdc61eec8e464b916fef9212ec1604c37b49e2e21c5026a56442e040f81a

## Subtasks

### T001 — `scripts/canary/deadline.py` (pure) + `tests/canary/test_deadline.py`

API, per contract §1:

```python
UNREADABLE: Final = object()   # sentinel: file exists but cannot be read/parsed

@dataclass(frozen=True)
class DeadlineVerdict:
    outcome: str        # "healthy" | "missed" | "skip"
    night: date         # the judged night (ET calendar date)
    signal: str         # "missed:<night ISO>" | "ok:<night ISO>" | "skip:<night ISO>"
    evidence: str

def judged_night(deadline: Mapping[str, Any], now: datetime) -> tuple[date, datetime, datetime]:
    "Return (night, window_start_aware, deadline_aware) per data-model 'Judged night'."

def evaluate_deadline(deadline: Mapping[str, Any], record: Mapping[str, Any] | None | object, now: datetime,
                      *, skew_tolerance: timedelta) -> DeadlineVerdict: ...
```

Rules:
- **Judged night**: the ET date whose `local_time` has most recently passed at `now`. Build aware datetimes with `datetime.combine(night, time, tzinfo=ZoneInfo(deadline["timezone"]))`.
- `record is UNREADABLE` gives `skip`.
- `record is None` (missing file) gives `missed`.
- Otherwise, read `record[deadline["arrival_key"]]`. It is `healthy` iff that value parses as an aware ISO instant with `window_start ≤ ts ≤ now + skew_tolerance`. Anything else (absent, null, unparseable, too early, too far in the future) gives `missed`.
- `skew_tolerance`: reuse the constant the freshness probe uses for its future-skew guard. Find it in `scripts/canary/probes.py` (`_freshness_verdict`) and import it rather than duplicating it; if it is not a module constant, lift it to one in `probes.py` within a one-line out-of-map edit, noted in your handoff.
- **Evidence by outcome** (plan ruling 8):
  - `missed`: `deadline["message"].format(window_start=<window_start ET ISO>)` + `"; last record: <ts in ET ISO or 'none'>"`.
  - `healthy`: `"record received from office4 for night <night> at <ts ET ISO>; the backup result is judged separately"`.
  - `skip`: `"record unreadable; nightly check skipped this pass"`.
- **NFR-004**: the evidence never includes any record field except the arrival timestamp.

Tests (`tests/canary/test_deadline.py`). One test per behaviour, each with a docstring naming its risk. Build the record fixtures from the real 18-key record shape: use `RECORD_KEYS` from `tests/office4/backup/conftest.py` if it can be imported, otherwise a dict with those keys.
- before the deadline: 08:59 ET judges yesterday's night;
- no record tonight at 09:01 gives `missed`, and the evidence matches the missed wording;
- a missing file (None) gives `missed`;
- a record at 03:45 tonight with exit 0 gives `healthy`;
- a record at 03:45 tonight that reports failure (`restic_exit_code` 1, `snapshot_timestamp_utc` null) gives `healthy`, because the failed alert owns it (FR-009);
- a record from yesterday 03:45 gives `missed`;
- a future-dated record beyond the skew tolerance gives `missed`;
- an `UNREADABLE` record gives `skip`;
- DST: one case on each side of the 2026-03-08 spring and 2026-11-01 fall changes, checking that 09:00 ET is the boundary in local time;
- NFR-004: plant sentinel values in every other record key and assert none appears in either evidence text.

### T002 — Nightly-key stage in `run.py` + multi-night scenario in `tests/canary/test_run.py`

Contract §2. In `run_pass`, after the per-target loop and before the crash-loop stage:
- For each target that is alert-eligible and whose inventory health_check declares `deadline`, read its `pointer_path` with the injected `read_state`.
  - `FileNotFoundError` means `record=None`.
  - Any other `OSError` or `ValueError` means `UNREADABLE`.
  - Get the health_check dict from `inventory["services"]` by name, and keep it in a local mapping built once.
- On `skip`: append `f"deadline:{component_id}:skip"` to `errors` and route nothing.
- On `missed`: if `state.get(cid)` has `last_outcome == "missed"` and a `last_signal` naming an earlier night, `del state[cid]` first (a new episode, plan ruling 7).
- Then `_route(cid, verdict.outcome, verdict.evidence, emit_on_first_seen=True, signal=verdict.signal)`, and count it in `components_evaluated`.
- Wrap the whole stage in `try/except Exception` that appends to `errors`, as the crash-loop stage does. It must never abort the pass.
- Add `"missed": Severity.ERROR` to `_SEVERITY_BY_OUTCOME`.
- Put the stage in a small helper function in `run.py` (or in `deadline.py` if that keeps `run.py` thin), with exactly one caller (no dead code).

**Integration scenario.** Use one test function that drives `run_pass` across simulated passes with a fake `read_state` and the recording emit:
1. Night D, 09:05 ET, no record → exactly one ERROR alert titled `office4-restic-backup-nightly health: missed`.
2. 09:20 ET, same → no new alert.
3. 09:35 ET, read raises `PermissionError` → no alert, the dedup entry is unchanged, and `errors` has the skip line.
4. 09:50 ET, no record → no alert (no double page, I5).
5. Next day 03:45 ET, record arrives → one INFO `... health: recovered` whose description does not contain "missed".
6. A second sequence: night D missed but first paged late at D+1 08:45 ET (office2 was down). Night D+1 also missed → a page at D+1 09:05 ET (I6).
7. Throughout, the component's own key `office4-restic-backup` gets exactly the outcomes `evaluate_fn` returns (use `_make_evaluate`), unchanged by the stage (FR-008, FR-009).

### T003 — `check_deadline` in `tooling/scripts/validate_architecture_data.py` + `tests/tooling/test_validate_architecture_data_deadline.py`

Follow the pattern of `check_max_age_seconds` (around line 310). Validate, per data-model.md "Validation":
- the method is `state-file`;
- `HH:MM` times parse, and `window_start_local < local_time`;
- the timezone resolves with `zoneinfo`;
- `component_id` is unique across the inventory and differs from every entry name;
- `arrival_key` is declared in the entry's `key_ledger`;
- `message` contains `{window_start}` and no other `{...}` placeholder.

Wire it into the same entry loop. Tests: one parametrized test of malformed blocks, each rejected with a finding, plus one test that the real `service-inventory.json` passes. Risk: a typo in the inventory silently disables the rule.

### T004 — Inventory

In `docs/design/architecture/data/service-inventory.json`, entry `office4-restic-backup`:
- Add `health_check.deadline` exactly as in data-model.md, keeping the message's wording ("over the LAN backup path"; no IP literal).
- Update the entry's `schedule` text to mention the retries: `"OnCalendar=*-*-* 03:30:00 (Persistent, +0-10 min); on failure retries with exponential backoff 15min->2h, at most 6 attempts per night (#1205)"`.
- Set `updated_by` to prefix `#1205 office4-backup-backoff-alert-01M9EJ9K; `.
- Run `python3 tooling/scripts/validate_architecture_data.py`; it must report OK.

## Definition of Done

- `pytest tests/canary/ tests/tooling/test_validate_architecture_data*.py tests/common/test_no_bare_astimezone.py -q` passes.
- The new code has one live caller: `run_pass` calls the stage, and the stage calls `evaluate_deadline`. Grep and paste the result into the handoff.
- `python3 tooling/scripts/validate_architecture_data.py` is OK.
- A diff-scoped `ruff check` exits 0.

## Reviewer guidance

Verify invariants I1–I6 from the contract against the integration scenario, especially that the recovery notice is not suppressed (`emit_on_first_seen=True`) and that a `skip` pass leaves `state[cid]` untouched. Confirm no bare `astimezone()` and no record field other than the arrival timestamp in evidence.
