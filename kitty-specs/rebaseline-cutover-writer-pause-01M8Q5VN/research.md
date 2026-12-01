# Research: Rebaseline survives the cutover writer pause

## R-1: Does the deployer self-heal today? (verified 2026-11-30, office2 tick log, read-only)

`/data/services/felix-deployer/logs/2026-11-30.jsonl`:

| Tick (UTC) | Event | Outcome | Drifted | Unexpected |
|---|---|---|---|---|
| 17:14:28 | reconcile (apply 0046) | unexpected_drift | docker-images, openclaw-cron | openclaw-cron |
| 17:20:22 | reconcile | **completed** (15 baselines) | | |
| 20:49:29 | reconcile (apply 0048) | unexpected_drift | docker-images, openclaw-cron | openclaw-cron |
| 20:55:21 | reconcile | **completed** (15 baselines) | | |

- **Decision**: treat the first unexpected observation as provisional.
- **Rationale**: in both incidents the very next tick saw only expected drift, so the crons had resumed, and the rebaseline captured a correct state. The baselines were never wrong. The defect is the immediate alert and the stamp.
- **Note**: the baseline files on office2 are dated 21:17Z, a manual reset made **after** the 20:55 self-heal. It was unnecessary, and it also discarded evidence.

## R-2: Window shape: wall clock vs tick count

- **Decision**: a wall-clock window, `CONFIRM_WINDOW_SECONDS = 900`, measured from a persisted `held_since_utc`.
- **Rationale**: ticks are `OnUnitActiveSec=5min` plus run time, about 6 minutes. A tick counter is lost on restart and drifts with cadence. Wall clock from a persisted timestamp survives a restart (FR-006), and it bounds the alert to the first tick at or after 15 minutes (about 18 minutes, inside NFR-001's 20-minute cap).
- **Alternatives considered**: counting ticks (lost on restart; cadence-dependent); a pause-aware hold driven by the cutover (rejected at specify, decision 01M8Q5XYBTGY3M1N0YFJJWQR94).

## R-3: When does the window restart?

- **Decision**: restart only when the unexpected set changes to a set not equal to the held one. A matching set never resets `held_since_utc`.
- **Rationale**: a persisting real drift must escalate (C-001). A changed set is new evidence and deserves its own window (FR-003). Resetting on a matching set would let flapping evidence re-hold forever.
- **Alternative considered**: restart on any audit. Rejected: unbounded suppression.

## R-4: Inconclusive audits inside the window

- **Decision**: they leave the held fields untouched; they neither resolve nor restart the window.
- **Rationale**: engineering principle 14. "Could not check" is not "clean".

## R-5: Final-outcome stamping across ticks

- **Decision**: stamp once at the final outcome (decision 01M8Q6FN45NBK76FTXPTBVSH1K, option A). The token carries `awaiting_stamp`, a list of repo-relative record paths.
- **Rationale**: `completed` and `cleared_clean` delete the token, so the tick reads `awaiting_stamp` before calling reconcile. The existing second-commit path (#688) already handles crash safety and the watermark (C4); it gains a source of record paths beyond "applied this tick".
- **Alternatives considered**: stamp "held" then re-stamp (two commits, and an interim value read as final); a log-only final outcome (fails FR-005).

## R-6: Upgrade path from the v1 token

- **Decision**: all new token fields are optional; their absence means "no hold, nothing awaiting". `schema_version` stays 1.
- **Rationale**: the deployer updates itself via `git pull`, so a v1 token can be live at upgrade time. Absent fields reduce to today's first-observation behaviour, which starts a hold. A token left mid-unexpected-drift by old code is re-held once and escalates within one window. Worst case: one alert delayed by up to 15 minutes, during the upgrade tick only.

## R-7: Dependency or supply chain

None added; DIRECTIVE_051 not triggered.
