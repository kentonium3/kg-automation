# Contract: felix-canary deadline rule (rev 1, 2026-12-10)

Scope: `scripts/canary/deadline.py`, its call site in `scripts/canary/run.py`, and the `health_check.deadline` inventory block. This rule sits beside the key-ledger contract (`kitty-specs/pointer-key-ledger-01M189P6/contracts/key-ledger.md`) and does not amend it.

## §1 Evaluator

`evaluate_deadline(deadline: Mapping, record: Mapping | None, now: datetime) -> DeadlineVerdict` is pure. It does no I/O and has no clock reads beyond `now`.
- It computes the judged night per data-model.md.
- It reads only `record[deadline["arrival_key"]]`.
- It returns `outcome`, `night`, `signal` and `evidence`, as defined in data-model.md.
- It never raises on bad record content. A malformed timestamp counts as absent, which gives `missed`. The caller passes `record=None` for a missing file, which gives `missed` after the deadline. It passes the sentinel `UNREADABLE` for a file that exists but cannot be read or parsed, which gives `skip`.

## §2 Wiring

- In each `run_pass`, for every inventory entry whose health_check declares `deadline`, the canary reads the same state file the component's probe read and routes `deadline.component_id` through `_route`.
- Routed with `emit_on_first_seen=True`. A `skip` verdict is not routed: nothing is stored or ledgered, and one line goes into the run's `errors`.
- Before routing a `missed` verdict, if the stored entry's `last_outcome` is `missed` and its `last_signal` names an earlier night, that entry is deleted (a new episode).
- The component's own result, key and evidence are unchanged (FR-008, FR-009).
- An exception in the deadline path is caught and recorded in the run's `errors`, as the crash-loop path does. It never aborts the pass.

## §3 Alert

- Title: `office4-restic-backup-nightly health: missed`. Severity: ERROR.
- Description: the evidence.
- Recovery: the standard canary INFO "recovered". Its evidence is the `healthy` text, never the missed wording.

## §4 Invariants

- I1: at most one `missed` page per judged night.
- I2: no page on a night whose record arrived.
- I3: no outcome change at local midnight.
- I4: the evidence carries no record field except the arrival timestamp.
- I5: an unreadable record never changes the stored episode.
- I6: a new missed night pages at its own 09:00 evaluation, whatever happened the night before.
