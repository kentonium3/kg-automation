---
work_package_id: WP02
title: office4 retry schedule, deploy verification and docs
dependencies:
- WP01
requirement_refs:
- C-001
- C-002
- C-004
- C-005
- FR-001
- FR-002
- NFR-003
- SC-001
- SC-002
planning_base_branch: feat/office4-backup-backoff-alert
merge_target_branch: feat/office4-backup-backoff-alert
branch_strategy: Planning artifacts for this mission were generated on feat/office4-backup-backoff-alert. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/office4-backup-backoff-alert unless the human explicitly redirects the landing branch.
subtasks:
- T005
- T006
- T007
- T008
- T009
- T010
agent: claude
history: []
agent_profile: python-pedro
authoritative_surface: scripts/
create_intent:
- tests/office4/backup/test_retry_schedule.py
- scripts/deploy/verify-office4-backup-deadline.py
- tests/deploy/test_verify_office4_backup_deadline.py
- deploys/queued/office4-backup-deadline.yaml
execution_mode: code_change
owned_files:
- scripts/office4/backup/office4-backup.service
- tests/office4/backup/test_retry_schedule.py
- scripts/deploy/verify-office4-backup-deadline.py
- tests/deploy/test_verify_office4_backup_deadline.py
- deploys/queued/office4-backup-deadline.yaml
- docs/runbooks/office4-backup-ops.md
- docs/design/architecture/backup-and-recovery.md
- docs/design/architecture/service-inventory.md
- docs/design/architecture/service-dependencies.view.md
- docs/design/architecture/data/data-flows.json
- docs/design/architecture/data-flows.md
- docs/design/architecture/data-flows.view.md
- docs/INDEX.md
- docs/design/felix-capability-roadmap.md
role: implementer
tags: []
tracker_refs: []
---

# Work Package Prompt: WP02 — office4 retry schedule, deploy verification and docs

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile using the `/spk-charter-profile-load` skill (the profile named in this file's `agent_profile` frontmatter: `python-pedro`). Adopt its identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/office4-backup-backoff-alert`
- **Final merge target**: `feat/office4-backup-backoff-alert`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement` provides the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP02 --agent <name> --mission office4-backup-backoff-alert-01M9EJ9K`
- Depends on WP01 (the verifier imports `scripts.canary.deadline`).

## Objective

This WP has two parts. Part A (T005–T006) is the office4 retry schedule; Part B (T007–T010) ships WP01 and documents both halves.

**Part A — office4 retry schedule.** Make office4's nightly backup unit retry a failed run with growing waits (about 15, 25, 42, 71 and 120 min), allow at most 6 attempts per night, and guarantee that a fully failed night can never make systemd refuse the next night's run. This is a unit-file change only. `office4-backup.sh` and the installer are unchanged; Kent re-runs the installer after merge (ADR-0008: office4 is not a deploy target).

Read first:
- Mission `plan.md`: Summary, rulings 5 and 6, Test budget, Known limitations.
- `research.md` R1 and `data-model.md` "office4 unit".
- `scripts/office4/backup/office4-backup.service` (current) and `office4-backup.timer` (`OnCalendar 03:30`, `RandomizedDelaySec=10min`, `Persistent=true`).
- `man systemd.service` on office4 (systemd 255): `RestartSteps=`, `RestartMaxDelaySec=`. And `man systemd.unit`: `StartLimitIntervalSec=`, `StartLimitBurst=`.

**Part B — deploy verification and docs.** Ship WP01 (the canary deadline rule) to office2 through the manifest pipeline with a read-only verifier, and update the runbook and architecture docs for both halves. Nothing runs on office2 during the mission: felix-deployer applies the manifest after `feat → main`. Kent re-runs the office4 installer himself. **No doc may claim the office4 retry schedule is live until he has.** Write "takes effect when the installer is re-run on office4 (#1205)".

Read first:
- `scripts/deploy/verify-office4-backup-observed.py` and `tests/deploy/test_verify_office4_backup_observed.py` (the precedent: shape, `--dry-run`/`--apply`, `CheckFailed`, `_line`, `now` injection).
- `deploys/applied/0050-office4-backup-observed.yaml` (manifest shape), `deploys/schema/manifest-v1.schema.json`, `tests/deploy/test_manifest_schema.py`, `docs/runbooks/deploy/discipline.md`.
- Mission `plan.md` "Live verification" and "Known limitations"; `quickstart.md`; `contracts/deadline-rule.md`.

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

### T005 — Unit directives

Edit `scripts/office4/backup/office4-backup.service`:

| Directive | Section | Before | After |
|---|---|---|---|
| `StartLimitIntervalSec` | `[Unit]` | `6h` | `23h45min` |
| `StartLimitBurst` | `[Unit]` | `3` | `6` |
| `RestartSec` | `[Service]` | `15min` | `15min` (unchanged) |
| `RestartSteps` | `[Service]` | — | `4` |
| `RestartMaxDelaySec` | `[Service]` | — | `2h` |

Keep `Type=oneshot`, `Restart=on-failure` and `TimeoutStartSec=3h` exactly as they are. Update the header comment: cite #1205 and this mission, and add a short comment block that explains:
- The waits come from systemd's exponential interpolation from `RestartSec` to `RestartMaxDelaySec` over `RestartSteps` steps.
- systemd has no retry-count directive, so the cap of 6 attempts is the start limit. Its interval is a fixed window from the first start.
- **The safety constraint:** the window must stay strictly under 23 h 50 min (24 h minus the timer's 10 min randomized delay), so it always closes before the next night's first start. A longer window would make systemd *refuse* the next night's run after a fully failed night.
- After a fully failed night, a manual run needs `systemctl --user reset-failed office4-backup.service`.

Validation on office4 (read-only, against the repo file): `systemd-analyze --user verify scripts/office4/backup/office4-backup.service` must report no unknown-directive warnings. Paste its output into your handoff note. Do not install the unit: Kent does that after merge.

### T006 — `tests/office4/backup/test_retry_schedule.py`

One owning test module. Each test's docstring names the risk it guards (posture rule 2).
1. **Parse the committed unit.** Use plain line parsing into sections and keys, not `configparser`, which mishandles duplicate keys and systemd syntax. Assert the exact directive names and values above. Risk: a typo silently disables backoff.
2. **Model systemd's interpolation.** delay(n) = RestartSec·(RestartMaxDelaySec/RestartSec)^(n/RestartSteps) for n < RestartSteps, else RestartMaxDelaySec, where n counts automatic restarts already made (0 for the first retry). Assert the waits round to about 15, 25.2, 42.4, 71.4 and 120 minutes. Parse the durations from the unit (`15min`, `2h`, `23h45min`), so the test follows the file rather than restating constants.
3. **Model the fixed-interval start limit.** The interval begins at the first start s1. A start at time t is allowed iff fewer than `StartLimitBurst` starts have occurred since the interval began, where the interval resets once t − begin > W (begin moves to t, count to 0). Simulate one night with attempts that each fail after d hours, starting with first start s1 = 03:30 + j1 (j1 ∈ [0, 10 min]).
   - For d = 7 min (the unreachable-office2 bound, plan ruling 6) and j1 = 10 min: the 6th start is before 09:00 ET. Risk: retries outlast the 09:00 check.
   - For every d in a grid from 1 min to 2 h 50 min (step ≤ 5 min): the would-be 7th start is refused. Risk: the cap leaks (Codex post-plan round 2).
   - **Safety case.** For every j1 and j2 in a grid over [0, 10 min] (step ≤ 1 min): the window ends strictly before the next night's first start, 24 h + 03:30 + j2. So the next night's start is always allowed, even after a fully failed night. Risk: a failed night blocks the next night's backup (data loss). This is the most important assertion in the WP.
4. Work in plain minutes and hours. No real clock, no timezone conversion: everything is relative to s1.

Do not test systemd itself, and do not run `systemctl` in tests.

### T007 — `scripts/deploy/verify-office4-backup-deadline.py` + test

Copy the structure of `verify-office4-backup-observed.py`. Checks, all read-only:
1. The inventory entry `office4-restic-backup` is active and declares `health_check.deadline`.
2. `load_targets` yields an alert-eligible target with a `pointer_path`.
3. Read the record the way the canary stage does (missing → None; unreadable → fail the check with a clear message).
4. Call `scripts.canary.deadline.evaluate_deadline` with the canary's skew tolerance, and print the judged night, the outcome and the evidence.
   - **Pass** on `healthy`.
   - On `missed`, **pass with a warning line**: the rule is wired and reporting truthfully. The deploy must not fail because last night's backup really was missed; the canary pages for that.
   - **Fail** only on wiring faults: entry missing or inactive, no deadline block, no target, unreadable record, or an evaluator exception.

It must not emit alerts or write dedup or ledger state. Exit codes: 0 pass, 1 check failed, 2 usage. `--dry-run` performs the same reads (it is all read-only) and says so. Tests mirror the precedent's: healthy, missed-warns-but-passes, each wiring fault fails, and no-emit (assert nothing imports or calls `alert_bus.emit`).

### T008 — `deploys/queued/office4-backup-deadline.yaml`

Use the 0050 shape: `schema_version: v1`, `name: office4-backup-deadline`, `issue: kentonium3/kg-automation#1205`, `tier: 3`, `entrypoint: scripts/deploy/verify-office4-backup-deadline.py`, `audited_surface: false`, `verification.pre: [... --dry-run]`, `verification.post: [... --apply]`, plus `created_at` (UTC now) and `created_by`. Its `notes` give:
- what ships (canary code and inventory ride the auto-pulled checkout);
- that it mutates nothing;
- `Rebaseline: not required — no audited surface changes (audited-surfaces.json covers only the canary unit files, unchanged)`;
- rollback: remove the `deadline` block from the inventory.

`tests/deploy/test_manifest_schema.py` must pass.

### T009 — `docs/runbooks/office4-backup-ops.md`

Add or update:
- **The retry schedule**: waits of about 15/25/42/71/120 min, at most 6 attempts, and the 23 h 45 min start-limit window with why it must stay under 23 h 50 min. Say it takes effect after the installer re-run, with the one-line command, plus the read-only `systemctl --user show` check from quickstart.md.
- **After a fully failed night**: `systemctl --user reset-failed office4-backup.service` before a manual run.
- **The missed page**:
  - what "office4-restic-backup-nightly health: missed" means: no record from office4 since 03:20 ET;
  - what to check first: office2 reachable over the LAN; office2's LAN address is still the .158 reservation (#1202); office4 awake;
  - how it differs from the component's `failed` and `stale` alerts;
  - the "recovered" notice.
- The known limitations from plan.md, one line each.

Keep the runbook's existing frontmatter valid (`validate_docs.py`).

### T010 — Architecture docs

Per the spec's Architecture Impact list (from `signal-to-doc-map.json`):
- `service-inventory.md`: the office4-restic-backup row/section gains the retries and the nightly deadline check.
- `data/data-flows.json`, `data-flows.md` and `data-flows.view.md`: the `office4-backup-record-observation` flow now also feeds the 09:00 ET deadline check (key `office4-restic-backup-nightly`).
- `backup-and-recovery.md`: the office4 section gains the retry schedule and the missed-run page.
- `service-dependencies.view.md`: only if it shows the canary → office4 record edge; otherwise leave it and say so in the handoff.
- `docs/INDEX.md`: only if a runbook description line changes.
- `felix-capability-roadmap.md`: one line under the backup capability, if there is a matching section; otherwise leave it and say so.

Run `python3 tooling/scripts/validate_architecture_data.py` and `python3 tooling/scripts/validate_docs.py`; both must pass.

## Definition of Done

- The unit has exactly the five directive values above, and its comments explain the cap and the safety constraint.
- `pytest tests/office4/backup/ -q` passes (the existing producer tests are untouched).
- `systemd-analyze --user verify` output is clean and pasted into the handoff note.
- A diff-scoped `ruff check` of changed `.py` files exits 0.
- `pytest tests/deploy/test_verify_office4_backup_deadline.py tests/deploy/test_manifest_schema.py -q` passes.
- Both validators pass.
- No doc claims the office4 schedule is live.
- A diff-scoped `ruff check` exits 0.

## Reviewer guidance

Check the safety-case assertion first: it guards against losing a night's backup. Check that the simulation's start-limit model is a fixed interval from the first start (systemd 255 `ratelimit_below`), not a sliding window.

Confirm the verifier cannot page or write state, passes with a warning (not a failure) on a truly missed night, and fails only on wiring faults. Confirm the docs match plan.md's numbers (15/25/42/71/120 min, 6 attempts, 23 h 45 min, 03:20/09:00 ET).
