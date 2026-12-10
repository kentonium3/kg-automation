# Research: office4 backup backoff retries and early missed-run alert

All findings are dated 2026-12-10 and were made from office4 (where this session runs) or by reading the repository.

## R1. systemd exponential restart backoff on office4

- **Decision**: use `RestartSec=15min`, `RestartSteps=4` and `RestartMaxDelaySec=2h`, with the cap set by `StartLimitBurst=6` and `StartLimitIntervalSec=23h45min`.
- **Evidence**:
  - `systemctl --version` reports `systemd 255 (255.4-1ubuntu8.19)`.
  - `man systemd.service` says `RestartSteps=` was added in version 254 and is effective only with `RestartMaxDelaySec=`.
  - The interval grows from `RestartSec` to `RestartMaxDelaySec` over `RestartSteps` steps (exponential interpolation). For n = 0..3 the waits are 15·8^(n/4) minutes, i.e. 15, 25.2, 42.4 and 71.4; from n = 4 they are the 120-minute cap.
  - The restart counter resets on a non-automatic start (a timer firing), so each night starts again at 15 minutes.
- **Retry cap**: systemd has no maximum-restarts directive. The start rate limit is the mechanism. With burst 6, the 7th start in the interval is refused, and the unit lands in `failed` (`start-limit-hit`).
- **Why 23 h**: see plan ruling 5 (12 h, then 20 h across the two Codex post-plan rounds, then 23 h 45 min by the lead's post-cap arithmetic, bounded above by the need never to block the next night's run). Revised to 22 h 30 min on 2026-12-10, because the spring daylight-saving night makes consecutive starts only 22 h 50 min apart (plan ruling 5). Attempt run times count toward the schedule; see plan ruling 6.
- **Alternatives considered**:
  - A retry loop inside `office4-backup.sh`. Rejected: it duplicates systemd, and it would hold a 3 h-timeout job open across waits.
  - A second timer with `OnCalendar` retries. Rejected: fixed slots are not backoff, and there are more units to install.
  - Jitter. Rejected: there is a single client, so there is nothing to spread out.

## R2. Where the deadline rule lives on office2

- **Decision**: add a new pure module, `scripts/canary/deadline.py`. It is driven by a `deadline` block on the inventory health_check and routed in `run.py` under its own dedup key.
- **Evidence** (from a read of the canary on 2026-12-10):
  - `felix-canary.timer` runs every 15 minutes (`OnUnitActiveSec=15min`), so a 09:00 deadline is judged by 09:15 (NFR-001).
  - `run.py` (`_route`, `_build_alert`) builds the title `"<component_id> health: <outcome>"`, with the evidence as the description.
  - `dedup.py` keys episodes by component id. An unchanged bad outcome with an unchanged signal is suppressed (#871). A changed signal falls through to the 6 h window.
  - The crash-loop scopes already route synthetic component ids through `_route` (`run.py`, `_route_crash_loop_scope`).
  - No canary code has wall-clock or timezone logic; `scripts/common/et_datetime.py` provides `ET_ZONE`.
  - The key-ledger contract (`kitty-specs/pointer-key-ledger-01M189P6/contracts/key-ledger.md`) forbids new predicate modifiers without an amendment. A top-level health_check field is outside it.
- **Alternatives considered**:
  - A new key-ledger freshness modifier. Rejected: it needs a contract amendment, and it would share the component's dedup key (a page delayed by up to 6 h when the component is already failed).
  - Lowering `max_age_seconds`. Rejected: relative age is not a wall-clock deadline, and it would page mid-day after any late run (the date-bomb class noted in memory).

## R3. What counts as "a record from tonight"

- **Decision**: `script_finished_at_utc` ≥ the night's window start (03:20 ET). It is written by the producer's EXIT trap on every exit (`office4-backup.sh` `write_record`), while `snapshot_timestamp_utc` is null when no snapshot was made.
- **Consequence**: a fresh record that reports failure suppresses the missed page and leaves the existing `failed` alert in charge (plan ruling 1).
- **Future-skew**: a `script_finished_at_utc` later than `now` plus the canary's existing skew tolerance does not count as tonight's record. The evaluator reuses the tolerance that `_freshness_verdict` uses.

## R4. Deploy path

- **Decision**: a verification-only manifest, like `deploys/applied/0050-office4-backup-observed.yaml`. Canary code and inventory reach office2 with the auto-pulled checkout.
- **Rebaseline**: not required. `audited-surfaces.json` covers only the canary's unit files, which do not change.
