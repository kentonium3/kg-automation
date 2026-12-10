# Implementation Plan: office4 backup: backoff retries and early missed-run alert

**Branch**: `kitty/mission-office4-backup-backoff-alert-01M9EJ9K` → merges into `feat/office4-backup-backoff-alert` → main | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/office4-backup-backoff-alert-01M9EJ9K/spec.md`

## Delivery posture

Kent directed (2026-12-10, in chat) that this mission adopt the Vikunja lead's lean protocol. That is the shared posture `lean-delivery@1` from the agent-bus product repo (`postures/lean-delivery@1.md`, commit `e322f7d`). The mission adopts it with no tightening or relaxation. The block below is the resolver's output (`scripts/posture_block.py` from local-agent-bus commit `1a20eec7`, run against a one-line charter that declares the posture). Every reviewer and test-author prompt in this mission pastes this block verbatim.

**Posture:** lean-delivery@1 (sha256:b80b2dba46e1504ac6ac985259cd10397063614701de8a131603f35ef4bdc2cc)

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

What the posture does in this mission:
- The lead (not Kent) rules on triage, post-cap findings and scope.
- Kent sees only true gates: the office2 deploy merge, and his own re-run of the office4 installer.
- Both Codex checkpoints stay.

## Summary

There are two independent changes, one on each host, and they meet only in the record office4 already uploads.

1. **office4, retry schedule (FR-001, FR-002).** The user unit `office4-backup.service` gains systemd 255's exponential restart backoff: `RestartSec=15min`, `RestartSteps=4`, `RestartMaxDelaySec=2h`. That gives waits of about 15, 25, 42, 71 and 120 minutes. systemd has no retry-count setting, so attempts are capped through the start limit: `StartLimitBurst=6` (1 scheduled run + 5 retries) within `StartLimitIntervalSec=23h45min`. There is no script change. Kent installs the unit with the existing idempotent installer.
2. **office2, deadline rule (FR-003 to FR-007).** felix-canary gains a generic, inventory-declared `deadline` block on a state-file health check. The `office4-restic-backup` entry declares 09:00 America/New_York, with the night starting at 03:20. On each pass, the canary judges the night whose deadline has most recently passed. If no record from that night has arrived, it reports `missed` under its own dedup key, `office4-restic-backup-nightly`. That key is separate from the component's stale/failed key, so the two never compete (FR-008, FR-009).

## Technical Context

**Language/Version**: Python 3.12 (office2 system `python3`; the canary runs `python3 -m scripts.canary.run --once` from the claude checkout). systemd 255 unit syntax on office4 (verified `systemd 255 (255.4-1ubuntu8.19)` on 2026-12-10).
**Primary Dependencies**: stdlib only (`zoneinfo`, `datetime`, `json`). Reuses `scripts/common/et_datetime.py` (`ET_ZONE`, `to_et`) and the existing canary modules `probes.py`, `health.py`, `run.py` and `dedup.py`. There are no new third-party dependencies, so DIRECTIVE_051's supply-chain checks have nothing to examine.
**Storage**: the existing canary dedup state and ledger JSONL; the record at `/mnt/backups/office4/state/last-backup.json` (read-only).
**Testing**: pytest under `tests/canary/`, `tests/office4/backup/` and `tests/tooling/` (validator). The live verification is a post-merge operator canary (charter, Quality Gates (b)); see the Test budget below.
**Target Platform**: office2 (Ubuntu 24.04) for the canary; office4 (Linux Mint 22.3, systemd 255) for the user unit.
**Project Type**: single repo; scripts, units and architecture data.
**Performance Goals**: the page arrives within 15 minutes after 09:00 ET (NFR-001). This is met by the canary's existing `OnUnitActiveSec=15min` cadence; no timer change is needed.
**Constraints**: ADR-0008 (office4 is unmanaged, with no office4→office2 alert path); the jailed SFTP path and its lock are unchanged; there is no key-ledger contract amendment (the deadline is a health_check field, not a ledger predicate); no audited-surface change (`scripts/canary/*.py` is not an audited surface, and no office2 unit file changes).
**Scale/Scope**: one component today. The `deadline` block is generic so that office2's own backup could use it later, but only office4's entry declares it.

## Charter Check

- **Testing Standards.** Every new helper ships with pytest coverage. Fixtures mirror real inputs: deadline fixtures are copies of a real uploaded record's key set (`tests/office4/backup/` fixtures). No dead code: the deadline evaluator is called from `run_pass`. **Pass.**
- **Quality Gates, integration verification.** Form (b): a post-merge operator canary, defined under Live verification below and recorded in the closing issue. **Pass.**
- **Deployment Constraints.** The office2 change ships through `deploys/queued/` (a verification-only manifest, following the precedent of 0050). office4 is not a deploy target (ADR-0008); Kent runs the installer. **Pass.**
- **Change-Risk Tier.**
  - office2 canary code and inventory: Tier 3.
  - office4 user unit: Tier 3, on an unmanaged peer.
  - Nothing is Tier 0. **Pass.**
- **Rebaseline obligation.** No audited surface changes (`audited-surfaces.json` lists only `scripts/office2/*.service|*.timer` for the canary, and neither changes). The merge commit records `Rebaseline: not required — no audited surface changes`. **Pass.** *Corrected 2026-12-10 (Codex post-merge review, finding 1):* the queued manifest file itself matches the `deploy-pipeline` audited surface, so the manifest declares `audited_surface: true` (precedent 0043) and felix-deployer reconciles the rebaseline automatically; no baseline is expected to drift. The merge to main records `Rebaseline: automated via felix-deployer (deploy-pipeline; manifest file only)`.

Post-design re-check: unchanged.

## Rulings made during planning (lead, under lean-delivery@1; dated 2026-12-10)

These refine the spec without changing what Kent decided. Each is also recorded as a dated addendum in spec.md.

1. **"Missed" means "no record from tonight at all".** An absent success is not enough. The record's `script_finished_at_utc` is written on every exit, while `snapshot_timestamp_utc` is null when no snapshot was taken.
   - A record from tonight that reports a failure proves office4 reached office2, so the existing `failed` alert owns it, with its `cause` text (FR-009).
   - The missed page fires only when nothing at all arrived, which is exactly when "office4 may not be able to reach office2, or was off" is true (FR-006).
   - This uses `script_finished_at_utc` as an *arrival witness* for the deadline gate only. It is still not a freshness fallback (#902); the 28 h anchor stays `snapshot_timestamp_utc`.
2. **Recovery notice.** When a record for the judged night arrives after a page, the canary's standard INFO notice "office4-restic-backup-nightly health: recovered" fires. This is the existing behaviour for every component. It replaces the spec assumption "no all-clear message is sent"; building an exception would add machinery for no benefit.
3. **Separate dedup key, `office4-restic-backup-nightly`.** It is routed through `_route` the same way the crash-loop scopes are. This keeps the missed page off the component's own key, where an already-`failed` component would delay a new night's page by up to 6 h (dedup's unchanged-outcome window).
4. **Night boundaries.** The judged night is the one whose 09:00 ET deadline most recently passed. Its window starts at 03:20 ET that same day (10 minutes before the 03:30 timer).
   - From 09:00 on day D until 08:59 on day D+1, the canary judges night D. So the outcome cannot flip back to healthy at midnight and send a false "recovered" notice.
   - The outcome for D stays `missed` until a record ≥ D 03:20 arrives, which is normally D+1's 03:30 run.
   - The page for night D+1 then has a new signal (`missed:<D+1>`). dedup's 6 h window has long expired, so it pages once (FR-005).
5. **Start-limit window of 23 h 45 min (changed after the Codex post-plan review: 12 h in round 1, 20 h in round 2; the lead's post-cap decision, 2026-12-10).** systemd's start limit is a fixed interval W that begins at the first start s1 and resets when it expires. The would-be k-th start for attempts that each fail after d hours is s_k = (k−1)·d + Σ waits. That gives s6 = 5d + 4.57 h and s7 = 6d + 6.57 h.
   - **Safety constraint (could lose a night's backup).** The window must close before the next night's first start under any timer jitter j ∈ [0, 10 min]: j1 + W < 24 h + j2 for all j1, j2, so W < 23 h 50 min. Otherwise a fully failed night makes systemd *refuse* the next night's run.
   - **Cap.** Within that limit, W = 23 h 45 min refuses s7 whenever d < (23.75 − 6.57)/6 ≈ 2.86 h. Six starts always fit (s6 ≤ 19.6 h at d = 3 h).
   - **Residual gap (rare, known limitation).** For d between about 2.86 h and 3 h (runs that fail just before the 3 h timeout), s7 can land between the window's end and the next night's start, a span of at most about 5 minutes: one extra attempt.
   - 20 h (round 2) and 23 h leave wider gaps; 23 h 50 min or more breaks the safety constraint.
   - Cost: a manual `systemctl --user start` within 23 h 45 min of a fully failed night needs `systemctl --user reset-failed office4-backup.service` first. The runbook documents this.
   - **Revised 2026-12-10, after the Codex WP02 review (cycle 1): W = 22 h 30 min.** The constraint above assumed consecutive nightly starts are always at least 24 h apart in monotonic time. That is false on the spring daylight-saving night: 03:40 EST to the next day's 03:30 EDT is 22 h 50 min (1,370 min, checked for 2026–2030). The start limit counts monotonic time, so W must be below 22 h 50 min. W = 22 h 30 min keeps a 20-minute margin. With W = 22 h 30 min, s7 is refused whenever d < (22.5 − 6.57)/6 ≈ 2.65 h. Six starts still always fit (s6 ≤ 19.6 h). The office2-unreachable case (d ≤ 7 min) is far inside this. Lead ruling under posture rule 4 (fix: it could lose a night's backup once a year, and the fix is one value).
   - **Near-timeout failures (corrected, same review).** For d above about 2.65 h, the 7th start falls after the window has reset, so it starts a new window. Each later window also expires before its 7th start, so retries continue at the 2 h cap plus the run time (about every 5 h) until a run succeeds or Kent intervenes. The earlier "one extra attempt" wording was wrong. This is rare (it needs a run that dies just before its 3 h timeout, every time), and office2 pages at 09:00 if no record has arrived since 03:20 ET (a failed attempt's record is owned by the component's failed alert; Codex post-merge finding 3). Accepted as a known limitation, with no extra machinery.
6. **What the 08:15 figure means (Codex post-plan finding 1).** The waits add up to 4 h 33 min, but each attempt's own run time adds to that. In the failure this mission is about, office2 unreachable, an attempt ends within its SFTP timeouts: preflight `timeout 120` plus record upload `timeout 300`, with `ConnectTimeout 20`. That is typically about 40 s and at most about 7 min. So the last start is at about 08:15 typically and before about 08:50 at worst, which is still before the 09:00 check. A failure that runs for a long time (a backup that starts and then dies) can push retries past 09:00. That is rare, the cap of 6 attempts still holds, and the 09:00 page fires if no record has arrived since 03:20 ET. FR-002 is read with this scope (spec addendum).
7. **Nightly-key routing (Codex post-plan findings 2 to 5).**
   - The nightly key's outcomes are only `healthy` and `missed`, and every change between them emits (no first-seen suppression). So the recovery notice is not swallowed.
   - A record that cannot be *read* (any error other than file-not-found) skips the nightly key for that pass: nothing is routed or stored, and the reason goes into the run's `errors`. The component's own probe already owns an unreadable record, and skipping avoids a `missed → unknown → missed` double page.
   - A *missing* file (file-not-found) counts as "no record", so it is `missed` after the deadline.
   - When the stored episode is `missed` for an earlier night and this pass is `missed` for a later night, the stored entry is dropped before routing. A new night starts a new episode and pages at once, even if the previous night's page was late (for example, office2 was down until 08:45).
8. **Evidence text depends on the outcome (Codex post-plan finding 6).** `missed` uses the missed wording. `healthy` says "record received from office4 for night <D> at <ts ET>; the backup result is judged separately". So a recovery notice never repeats the missed wording.

## Test budget (posture rule 3)

| Layer | Owning test | Risk it guards |
|---|---|---|
| Unit (office4) | `tests/office4/backup/test_retry_schedule.py`: parses the committed unit, computes systemd's documented interpolation `RestartSec·(Max/RestartSec)^(n/Steps)`, and simulates the start limit (a fixed interval from the first start). It asserts the waits; that with 7-min attempts (the unreachable bound) the 6th start is before 09:00 ET for a 03:40 first start; that for attempt durations from 1 min to 2 h 50 min the would-be 7th start is refused inside the window; and, **the safety case**, that for every pair of timer jitters j1, j2 ∈ [0, 10 min] the window closes before the next night's first start, so a failed night can never block the next night's backup | A unit edit silently loses backoff or lets retries run past the deadline (FR-001, FR-002, NFR-003) |
| Unit (canary) | `tests/canary/test_deadline.py`: the pure evaluator for the cases before deadline, no record tonight, missing file, record tonight (success), record tonight (failure), DST spring/fall, a future-dated record, and outcome-specific evidence | A wrong page, a missing page, or a skewed record counting as tonight (FR-003, FR-004, FR-007, edge cases) |
| Integration (canary) | one `run_pass` scenario in `tests/canary/test_run.py` across simulated passes: night D pages once at 09:00; a repeat pass is suppressed; an unreadable-record pass leaves the episode unchanged and the next pass does not re-page; a late record sends `recovered`; two consecutive missed nights with a late first page (08:45) still page night D+1 at 09:00; and the component's own stale/failed routing is untouched | Double paging, cross-key interference (FR-005, FR-008, FR-009) |
| Validator | one test in `tests/tooling/` for `check_deadline`: a malformed block (bad time, unknown zone, non-state-file method) is rejected, and the real inventory passes | A typo in the inventory disables the rule silently |
| Live (post-merge) | the verification manifest's verifier plus the next morning's canary ledger line (see Live verification) | Wiring on the real host |

**Must-cover security cases:** one. The page's description carries only the record's timestamps and the night's date, never other record fields (NFR-004). That is asserted inside `test_deadline.py`, with no separate test. The existing jail, lock and LAN-only path are untouched, so there is nothing new to cover there.

Not tested, deliberately: a live failure-injection run on office4 (the schedule is systemd's own documented behaviour, and the unit test pins our configuration); suspend during backoff (monotonic restart timers pause during suspend, which is rare and acceptable, so it goes in known limitations).

## Live verification (post-merge operator canary)

1. **office2.** The verification-only manifest `deploys/queued/<NNNN>-office4-backup-deadline.yaml` runs `scripts/deploy/verify-office4-backup-deadline.py --apply`. It checks that the inventory entry declares the deadline, that the canary evaluates the nightly key without error against the live record, and prints the current verdict for the judged night (`healthy`, or `missed` with its evidence). It mutates nothing.
2. **office4.** Kent runs `bash scripts/office4/backup/install-office4-backup.sh`. Then `systemctl --user show office4-backup.service -p RestartUSec,RestartSteps,RestartMaxDelayUSec,StartLimitBurst,StartLimitIntervalUSec` shows the new values. The lead runs that read-only check itself, since this session runs on office4.
3. **The next morning.** After 09:00 ET, the canary ledger has an `office4-restic-backup-nightly` line with outcome `healthy` (a normal night). The result is recorded on #1205.

## Project Structure

### Documentation (this mission)

```
kitty-specs/office4-backup-backoff-alert-01M9EJ9K/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/deadline-rule.md
└── tasks.md          (from /spec-kitty.tasks)
```

### Source Code (repository root)

```
scripts/office4/backup/office4-backup.service     # backoff + start limit (IC-01)
scripts/canary/deadline.py                         # NEW pure evaluator (IC-02)
scripts/canary/run.py                              # route the nightly key; "missed" severity (IC-02)
tooling/scripts/validate_architecture_data.py      # check_deadline (IC-02)
docs/design/architecture/data/service-inventory.json   # deadline block on office4-restic-backup (IC-02)
scripts/deploy/verify-office4-backup-deadline.py   # NEW verify-only entrypoint (IC-03)
deploys/queued/<NNNN>-office4-backup-deadline.yaml # NEW manifest (IC-03)
docs/runbooks/office4-backup-ops.md, docs/design/architecture/*.md + data/*.json  # docs (IC-01..03)
tests/office4/backup/test_retry_schedule.py, tests/canary/test_deadline.py,
tests/canary/test_run.py, tests/tooling/test_validate_architecture_data*.py
```

**Structure Decision**: existing repo layout. The new evaluator is one module (`scripts/canary/deadline.py`), a deep pure function called from `run.py`, so `probes.py` and the key-ledger contract stay untouched.

## Implementation Concern Map

### IC-01 — office4 retry schedule

- **Purpose**: retry a failed nightly run with growing waits, capped at 6 attempts, ending before the deadline.
- **Relevant requirements**: FR-001, FR-002, NFR-003, C-001, C-002.
- **Affected surfaces**: `scripts/office4/backup/office4-backup.service`; `tests/office4/backup/test_retry_schedule.py`; `docs/runbooks/office4-backup-ops.md` (the retry schedule and the `reset-failed` note); `service-inventory.json` (the office4 entry's schedule text).
- **Sequencing/depends-on**: none.
- **Risks**: a typo in a unit directive is ignored by systemd with only a log warning, so the test parses the exact directive names. Kent must re-run the installer for it to take effect.

### IC-02 — office2 deadline rule

- **Purpose**: page once by 09:00 ET when no record arrived from last night.
- **Relevant requirements**: FR-003 to FR-009, NFR-001, NFR-002, NFR-004, C-003, C-006.
- **Affected surfaces**: `scripts/canary/deadline.py` (new); `scripts/canary/run.py`; `tooling/scripts/validate_architecture_data.py`; `service-inventory.json`; tests.
- **Sequencing/depends-on**: none (independent of IC-01).
- **Risks**: midnight flip-back (ruled out by ruling 4); DST arithmetic (use `ET_ZONE`, with no bare `astimezone()`, per `tests/common/test_no_bare_astimezone.py`).

### IC-03 — deploy, verification and docs

- **Purpose**: ship IC-02 through the manifest pipeline and update the architecture docs the spec lists.
- **Relevant requirements**: C-004, plus the Architecture Impact list.
- **Affected surfaces**: `scripts/deploy/verify-office4-backup-deadline.py`, `deploys/queued/…yaml`, the data-flows docs, `backup-and-recovery.md`, `service-dependencies.view.md`, `docs/INDEX.md` (if a runbook's description changes) and the roadmap.
- **Sequencing/depends-on**: IC-02 (the verifier imports the evaluator).
- **Risks**: the manifest number must be the next free one at merge time.

## Complexity Tracking

None. No charter violations.

## Known limitations (posture rule 1, rare)

- **A boot catch-up run inside the start-limit window (corrected 2026-12-10, Codex WP02 review).** If office4 was off at 03:30 and the `Persistent=` catch-up ran late (after about 05:00), the next night's 03:30 run falls inside that catch-up's window. If the catch-up used all six attempts, systemd *refuses* the next night's scheduled run (`start-limit-hit`); the night after runs normally. A fixed window cannot both cap attempts and rule this out. It needs office4 off at 03:30 and a whole day of failures, so it is rare. office2 pages each missed morning, and `systemctl --user reset-failed office4-backup.service` clears it (runbook).
- **Slow failures.** See ruling 6.
- **Continuing retries for runs that fail just before the 3 h timeout.** See ruling 5 (revised).
- **Suspend during backoff.** If office4 suspends while it is waiting to retry, the restart timer pauses, so retries finish later than 08:15. The 09:00 page still fires if nothing has arrived.
- **A long run still going at 09:00.** If a slow retry is still running at 09:00 and no record has arrived since 03:20 ET, the page fires, and a later success sends the recovered notice. If an earlier failed attempt already uploaded tonight's record, the nightly key reads healthy and the component's failed alert covers it (corrected 2026-12-10, Codex post-merge finding 3). This is accepted in the spec.
