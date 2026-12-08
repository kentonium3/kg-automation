---
title: Observability & Alerting — the Deterministic-Scanner Pattern
doc_type: design
status: active
level: concept
audience: agents_and_humans
owners: [kgale]
created: 2026-07-11
last_updated: '2026-12-07'
last_validated: '2026-11-24'
version: v1.4
updated_by: '#327 (felix-canary-registry-01KX8T7B) — captures the reusable observability pattern established by #701 (bus) + #683 (trust-scan) + #327 (canary); #1063 adds §5a, who watches the watcher; crash-loop-unit-alerting-01M858E8 (#1133) adds §2a, the canary crash-loop stage (planned until manifest crash-loop-unit-alerting.yaml is applied); v1.3 (2026-11-24) rewrites §2a for Kent''s tick-counting ruling; v1.4 (2026-12-07) data-mount-guard-01M99713 (#1196) adds §2b, the once-per-boot /data alert and the onfailure emitters that stand down while /data is unmounted'
tags: [327, 683, 701, 706, 516, 269, 707, 1063, 1069, 1133, 1196]
---

# Observability & Alerting — the Deterministic-Scanner Pattern

This is the **pattern** Felix follows to observe its own components and surface
failures — not a runbook for any one scanner. A future mission that adds a new
alert producer or health scanner should FOLLOW this document rather than
reverse-engineering it from the two exemplars.

The pattern has shipped **twice** — `felix-trust-scan` (#683, trust/cron-drift)
and `felix-canary` (#327, component health) — as sibling scanners sharing one
alert substrate (`scripts/common/alert_bus/`, #701). This doc names the shared
shape, the invariants it guarantees, and the checklist for adding a third.

> **Where the pieces live.** The alert bus is
> [`scripts/common/alert_bus/`](<../../../scripts/common/alert_bus/>) (how-to:
> [alerting.md](<../../runbooks/alerting.md>)). The canary is
> [`scripts/canary/`](<../../../scripts/canary/>) (ops:
> [canary-registry-ops.md](<../../runbooks/canary-registry-ops.md>)). The
> trust-scan is [`scripts/trust/`](<../../../scripts/trust/>) (ops:
> [trust-reporting-detector.md](<../../runbooks/trust-reporting-detector.md>)).
> The status contract they all obey is
> [ADR-0006](<./adr/0006-felix-component-lifecycle-status-contract.md>). The
> canonical data-flow record is [data-flows.md](<./data-flows.md>).

## 1. The pattern in one line

> An **inventory-declared** health signal → a **deterministic scanner** (systemd
> `--user` timer, ~15-min, **zero LLM**) → **ADR-0006** health computation
> (status gates health) → the **single #701 alert bus** → a **durable per-component
> ledger + tick-signal** that a later agent or watchdog can query.

Every stage is deliberate, and each maps to an invariant in §4:

1. **Declared, not hard-coded.** What to watch is declared *in data*
   (`service-inventory.json`'s `health_check`, or a baseline file for
   trust-scan), never as a special-cased list in code. A component becomes
   monitored the instant it declares a check; nothing else registers it.
2. **Deterministic.** The scanner is a systemd `--user` oneshot on a timer.
   It runs pure Python — no model call is ever in the tick path (0 tokens/tick).
   Determinism is *the point*: model-asserted health is exactly the fabrication
   class Felix does not trust (DEC-002, INV-001).
3. **Status gates health.** ADR-0006 splits the two axes a single `status` field
   used to conflate — declared *lifecycle* (`active`/`running`/`suspended`/…) vs
   observed *health* (`healthy`/`stale`/`failed`/`unknown`). Only
   `active`/`running` components are probed; suspending a component silences its
   alarm *by construction*, with no per-scanner muting logic.
4. **One alert stream.** Every emitting outcome goes through the **one** #701
   `felix-alert` bus (`scripts.common.alert_bus.emit`). No scanner hand-rolls its
   own ntfy/curl path. This is coherence invariant **INV-003**.
5. **Durable + queryable.** Every tick writes a structured, append-only JSONL
   **ledger** (per-component) plus a **tick-signal** pointer (the scanner's own
   health) — so state survives ntfy being down and is machine-queryable after
   the fact, not just a fleeting push.

## 2. Two exemplars, contrasted

The pattern's most important design choice is that these are **siblings, not one
scanner** — a decision recorded in
[decisions.jsonl](<../coherence/decisions.jsonl>) as **DEC-007** (mirroring
research R1 and operator decision DM-01KX8TY1KRNXQ2Y7C6QKXYEYCR).

| | `felix-trust-scan` (#683) | `felix-canary` (#327) |
|---|---|---|
| **Domain** | Trust drift — rogue/unapproved crons, fabricated completion assertions | Component health — is each declared service up / fresh? |
| **Declared by** | The approved-cron baseline + completion-assertion log | `service-inventory.json` `health_check` per service-type entry |
| **Package** | `scripts/trust/` | `scripts/canary/` |
| **Unit** | `felix-trust-scan.{service,timer}` (15-min) | `felix-canary.{service,timer}` (15-min) + `felix-canary-onfailure.service` |
| **Detection** | cron-drift detector + assertion verifier | ADR-0006 probe → health outcome |
| **State** | `seen-findings.json` (fingerprint → first/last/last-alerted; 24h re-alert) | `dedup.json` (component_id → last_outcome/last_emitted; 6h re-remind) |
| **Ledger** | (emits + seen-state; findings are the record) | per-component `ledger/<date>.jsonl` — one line every component every tick |
| **Shared** | **`scripts/common/alert_bus.emit` (#701)** | **`scripts/common/alert_bus.emit` (#701)** |

**Why siblings, not one scanner (DEC-007):** trust and health are different
domains with different cadences, lifecycles, and evolution paths. Folding
health-watching into the trust scanner would couple two unrelated concerns into
one unit. Two single-responsibility scanners that share only the emit substrate
stay simple and independently evolvable — and a third (a future scanner for some
new signal class) is a *new sibling*, not a new branch inside an existing one.
The shared thing is the **alert bus**, never the scanner.

## 2a. A second signal inside the canary: the crash-loop stage (#1133)

**Status: planned.** The stage ships with mission
`crash-loop-unit-alerting-01M858E8` and goes live when
`deploys/queued/crash-loop-unit-alerting.yaml` is applied, after Kent
approves the merge to main.

The canary's per-component model (one inventory entry, one `health_check`, one
outcome) asks "is it active?". A `Restart=always` unit that loops answers "yes"
on almost every sample and never reaches `failed`, so the model cannot see it.
The fix is a **stage** in the same pass, not a new scanner. It has the same
owner, timer and bus as the canary, so DEC-007 is not touched. It needs a
per-unit identity over a host-wide, dynamically discovered set, which one
inventory entry cannot express.

- **Signal: a counter, not a state.** The stage reads the persistent restart
  counters: systemd `NRestarts` (system services and the `claude` user
  manager's services whose `Restart=` is not `no`) and docker `RestartCount`
  (containers whose restart policy is not `no`). It reads them unprivileged,
  without sudo or the journal. A counter survives the loop, so a loop that
  starts and ends between two ticks still shows as a rise.
- **Ticks, not time (Kent's ruling, 2026-11-24).** For each unit, on each
  complete tick, the stage computes `Δ = current − previous`, where `previous`
  is the counter at the unit's previous complete tick. The trigger holds when
  `Δ ≥ 3` (`threshold`), or when `Δ ≥ 1` on this tick and on the previous one
  (`consecutive_rise_ticks = 2`). **No time value is a decision input.**
  Timestamps appear in alert text and the ledger for information only, so a
  clock step, rollback or skew cannot change a decision. The state keeps only
  the previous count and the run of recent rises, with no history.
- **Episodes, not ticks.** Each unit has its own state machine: the trigger
  opens an episode and sends one alert. A rise inside the episode resets its
  quiet count. After 2 quiet ticks the episode clears and the rise run
  restarts, so a later episode needs new rises. A re-remind is sent when the
  trigger holds again on a tick at least 24 ticks (`reremind_ticks`, about 6 h
  at the 15-minute cadence) after the last page; the rises it rests on all come
  after that page (the config rejects a `reremind_ticks` short enough to reuse
  older ones). First sight, a counter decrease, a container re-create and a
  reboot set a new baseline and never alert. Every reset path under-counts, so
  a reset can cause a miss but never a false alert.
- **Bounded bursts.** At most 3 individual crash-loop alerts per tick, plus one
  aggregate that names as many units as fit in 900 characters (under the
  bus's 1000-character description limit, so the bus never truncates it
  silently). Every folded event still gets its own ledger line.
- **Could-not-check is `unknown`, never healthy.** Each scope is routed through
  the canary's existing dedup path as a component (`crash-loop:system`,
  `crash-loop:user`, `crash-loop:container`). A scope that fails to read, runs
  past the 6 s read budget, or has an invalid config is `unknown`. It follows
  F5: recorded, then paged once it persists past the window, with `recovered`
  on the way back. An unreadable scope keeps its stored state, so a bad read
  never deletes coverage or an open episode.
- **Same delivery policy as the canary.** There is no retry. An undelivered
  emission counts in `alerts_undelivered`, which makes the off-host dead-man
  ping `/fail` (§5a). A fault inside the stage goes to `errors[]`, and every
  other component is still evaluated.

**What pages.**

- A rise of 3 or more since the previous tick pages on that tick. The
  2026-11-23 loop (0 → 39) pages on the next tick.
- A rise on 2 consecutive ticks pages on the second, whatever its size. A
  steady 2 per tick pages on its 2nd tick, and a steady 1 per tick on its 2nd
  rising tick. A burst split across a tick boundary (2 + 2) pages on the second
  tick.
- **A slow loop re-reminds.** A steady 1 per tick holds the trigger on every
  tick, so it re-reminds every 24 ticks (about 6 h) for as long as it keeps
  rising.
- **A long outage is one interval.** "The previous tick" is the last complete
  read of the unit's scope, however long ago. After a canary outage of several
  hours, or a scope that could not be read for a while, a rise of 3 or more
  across the gap pages on the first tick back, and so does a rise of 1 or more
  if the unit also rose on the tick before the gap. This is the conservative
  direction: such a page says the counter rose since the previous tick, not
  that 3 restarts fell inside 15 minutes.
- A unit that restarts by design at least once per tick pages too. It belongs
  on the ignore list.

**What does not page.**

- A single restart, and a rise of 1 or 2 followed by a quiet tick.
- **Two rises separated by a quiet tick never page.** A loop that keeps the
  pattern +2, 0, +2, 0 never pages, however long it runs. Inside an open
  episode the same pattern sends no re-remind, and it keeps resetting the quiet
  count, so the episode stays open without a `cleared`.
- A rise below the rule writes no ledger line. Only `crash-loop.json` records
  it.

**Other limits.**

1. A failed delivery is not retried. The dead-man reports it.
2. During an alert storm, the pass takes as long as the bus takes to deliver.
   A pass with no events adds about 0.4 s of reads, capped at 6 s. A pass that
   pages adds up to 4 bus calls, each normally under 1 s, with the bus's own
   ceiling at 15 s per call.

Ops: [canary-registry-ops.md § Crash-loop detection](<../../runbooks/canary-registry-ops.md#crash-loop-detection>).

## 2b. A one-shot producer: the `/data` boot check (#1196)

Not a scanner, but an alert producer on the same bus, and a deliberate
exception to two items of the §6 checklist.

- **Source** `office2/data-mount-check`, severity **`critical`**, title
  `office2: /data not mounted after boot`. At most **one page per boot**: a
  per-boot status record keyed by the kernel `boot_id`
  (`~/.local/state/felix/data-mount-check/last.json`, root filesystem) makes the
  decision terminal. The check retries delivery until the bus confirms it (45 s
  apart, 480 s deadline) and stops early if `/data` comes back, so a duplicate is
  possible only after an attempt that was sent but not confirmed. A missed page
  is worse than a duplicate.
- **Runs without `/data`.** It is `felix-data-mount-check.timer` (claude user
  unit, `OnStartupSec=60s`, no schedule), with no `/data` directive, code and
  topic env on the root filesystem. The bus's ledger write under `/data` fails
  and is swallowed (the ledger is best-effort by design), so **this alert has
  no ledger line**: the status record is its only durable trace.
- **One cause, one page.** The held claude units fail their start guard, which
  fires `OnFailure=` on the three units that have it. Their emitters
  (`felix-canary-onfailure`, `felix-habits-weekly-onfailure`,
  `felix-openclaw-updates-onfailure`) carry `ConditionPathIsMountPoint=/data`
  and **stand down** while `/data` is unmounted; with `/data` mounted they page
  as before. The canary itself is held during the outage, so it does not page
  either; after recovery its crash-loop stage (§2a) may page once for the
  gateway, whose restart counter rose while it was held.
- **Exceptions to §6.** No `OnFailure=` shim (it *is* the alert; a run that
  exhausts its retries exits 1 and shows in `systemctl --user --failed`), and no
  freshness `health_check` (a once-per-boot record has no freshness bound). Its
  inventory entry declares a `systemd-status` probe of the timer instead, which
  catches a disabled or missing timer.

Ops: [office2-os-maintenance § Boot without `/data`](<../../runbooks/office2-os-maintenance.md#boot-without-data-1196>).

## 3. Deploy discipline (the pattern's ops half)

A scanner is not done when the code passes tests; it is done when it runs on
office2 and its first real tick is *proven* to have written state. The pattern's
deploy half:

- **Manifest, not ad-hoc.** The deploy flows through a `deploys/queued/<NNNN>-*.yaml`
  manifest consumed by `felix-deployer` (canary = `0017-felix-canary-registry.yaml`,
  entrypoint `scripts/deploy/deploy-felix-canary.py`). No hand-run install.
- **systemd `--user` timer + `OnFailure=` shim.** The `.service` is a
  `Type=oneshot` running `python3 -m scripts.<pkg>.run --once`; the `.timer` sets
  the ~15-min cadence (`OnUnitActiveSec=15min`, `OnBootSec=5min`).
  **Never add `Persistent=` to a monotonic timer like this one.** It only has its
  intended effect with `OnCalendar=`, and on a monotonic timer it leaves the timer
  permanently dormant whenever the user manager starts after `OnBootSec=` has
  passed. That kept this canary dead for 17 days (#1062);
  `tests/tooling/test_timer_persistent_guard.py` enforces it. The canary adds a crash detector trust-scan lacked:
  `OnFailure=felix-canary-onfailure.service` fires an **out-of-band** ERROR via
  `scripts/common/alert_bus.sh` when the runner itself exits non-zero —
  independent of the runner's own emit logic, so a runner that crashed before it
  could report is still surfaced (SC-006).
- **Verify-before-enable.** The deploy entrypoint runs the **real unit once**
  *before* enabling the timer, and asserts the tick wrote a fresh tick-signal
  **and** a ledger line — proving state writes under systemd, which a `--dry-run`
  cannot. Only then does it `enable --now` the timer. This is the #703/#711
  lesson: a fresh deploy must never page on an unverified false-positive, and a
  mocked test cannot prove the real interpreter/venv/permissions path works
  (behavioral-verification, DEC-006).
- **Rebaseline.** systemd units under `scripts/office2/` are a hashed **audited
  surface** (`audited-surfaces.json`), so the deploy is a rebaseline event —
  `felix-deployer` auto-rebaselines on the happy path because the change has a
  repo-file signal.
- **Expected-drift push suppression (#862).** When an audited-surface deploy lands
  within seconds of an audit tick, the audit would page on the expected drift before
  `felix-deployer`'s deferred-confirm rebaseline stamps the new baseline. `audit.sh`
  now consults `felix-deployer`'s pending-rebaseline token (read-only, via
  `scripts/deploy/felix-deployer/expected_drift.py`) at push time and withholds the
  push for that expected drift — **without** changing detection (the `[ALERT]` line +
  exit 1 are unchanged, so the rebaseline trigger is unaffected). Bounded by a short
  ~15-min window; fail-safe to paging on any error. See
  [security-posture.md](<./security-posture.md>) → Expected-drift push suppression.

## 4. Invariants the pattern guarantees

These are stated as candidate directives — a scanner that violates one is
mis-built. (This section is the doctrine-migration seed; see §7.)

- **INV — status gates health (ADR-0006).** Health is computed *only* for
  `status ∈ {active, running}`. Gate-before-probe: a non-alert-eligible component
  is never probed (its injected effects are never touched) and is recorded
  `suppressed`. Suspending a component is the *single* suppression mechanism — no
  code allowlists, no per-ID muting.
- **INV — no silent drop.** A live component the scanner *cannot* evaluate is a
  signal, never a skip. A `health_check` that is missing, `method: none`, or an
  unhandled method becomes a **coverage gap** (`gap`) and is surfaced; a probe
  that can't interpret its pointer is an honest `unknown`, never a false
  `healthy`. "We thought we were watching it but weren't" must be visible.
- **INV — determinism (0 tokens).** No LLM in the tick path. The evaluation
  modules are pure with respect to injected effects (network / subprocess /
  filesystem passed as callables); the runner supplies the real effects.
  Model-asserted state is never trusted as fact (DEC-002 / INV-001).
- **INV — fail-open pass.** One component's fault never aborts the pass: a probe
  that raises is caught into an `unknown` ledger line + an `errors[]` entry and
  evaluation continues. A ledger-write fault is best-effort. A non-zero **process**
  exit is reserved for a *runner-level* fault (inventory unreadable, state dir
  unwritable) — that, and only that, feeds `OnFailure=`.
- **INV — durable ledger even on delivery failure.** `emit()` records the alert +
  its delivery outcome to the durable ledger (#706) **even when ntfy delivery
  failed** — a failed POST is still a recorded fault. The ledger write is
  best-effort and never changes delivery semantics or raises.
- **INV — single canonical alert stream (INV-003).** All alerts flow through the
  one #701 `felix-alert` bus, routed by audience (operator/must-always → ntfy
  deterministic backstop; user-facing → WhatsApp best-effort). No component
  invents its own notification path.
- **INV — dedup timing.** A **transition always emits** (dedup keyed on
  `component_id` + `last_outcome`), so `failed → healthy → failed` produces all
  three alerts incl. the recovery **INFO** — a re-failure is never swallowed by a
  stale suppression window. `failed`/`stale` page immediately then re-page once
  per window (canary 6h; trust-scan 24h). `unknown`/`gap` are **recorded but not
  paged on first sight** — they page only once they *persist past the window*, so
  a single-tick blip doesn't wake anyone but a *persistent* un-evaluable live
  component does.

## 5. Dual observability surface (a key property)

The pattern deliberately produces **two** observability surfaces from one tick,
and they are for different consumers:

- **ntfy push = human / real-time.** The #701 bus POSTs to one canonical ntfy
  thread. This is the operator's phone buzzing *now*. It is push, ephemeral, and
  best-effort — the right shape for "a human needs to know something changed."
- **Durable JSONL ledgers = agent-queryable / after-the-fact.** Two append-only,
  date-partitioned JSONL stores are the structured record:
  - the **#706 bus ledger** (`/data/services/alert-bus/ledger/<date>.jsonl`) — every
    alert every producer emitted, with its delivery outcome; and
  - the **per-component canary ledger** (`/data/services/felix-canary/ledger/<date>.jsonl`)
    — every component's outcome every tick, including the healthy/suppressed/gap
    lines that never page.
  Plus the **tick-signal** (`state/last-tick.json`) — the scanner's own health
  pointer, itself a canary citizen.

This split matters: the push is for a human in the moment; the ledgers are the
**substrate a future responder or watchdog builds on** — an agent can query "what
was this component's health over the last day?" or "did we ever alert on X?"
without having been subscribed at the time. This is what the alert-responder
RFC (#707), and any future off-host whole-host-silence watchdog (#269, #1069),
stand on: they don't re-observe, they *read the ledger*. (The dead *canary*
timer is already caught on-host by `felix-health-check`; see §5a.)

## 5a. Who watches the watcher (#1063)

A scanner cannot report its own death: a timer that never fires produces no
tick, no ledger line and no alert. From 2026-09-27 to 2026-10-14 `felix-canary`
was dormant (#1062), every nightly backup failed, and nothing said so for 17
days. The fix is a **mutual watch**, with one definition of health:

```mermaid
flowchart LR
    HC[felix-health-check<br/>11:00 + 23:00 UTC] -- "coverage: canary tick" --> CT[(felix-canary last-tick.json)]
    HC -- "coverage: backup pointer" --> BP[(last-backup.json)]
    CN[felix-canary<br/>every 15 min] --> BP
    CN -- "#891" --> HR[(felix-health-check last-run.json)]
    INV[[service-inventory.json declarations]] -. evaluated by the canary's code .-> HC
    INV -. evaluated by the canary's code .-> CN
```

- **One definition.** The health check evaluates the `felix-canary` and
  `restic-backup` declarations by calling the canary's own
  `scripts.canary.health.evaluate`. It holds no copied bound or good-set. It
  observes the canary's *code*, never its *process*.
- **"Alive" is affirmative.** The canary's tick declaration carries a
  `key_ledger`: a `success` status, a fresh `completed_at_utc` with no fallback
  timestamp, and at least one evaluated component.
- **Failed backups say why.** The `restic-backup` ledger declares an optional
  `cause` member (#1067). When a declared key makes the verdict non-ok, the
  shared evaluator appends the declared plain-words text for the pointer's
  `failure_reason` code (for example `; cause: backup drive /mnt/backups is
  not mounted`). Both watchers get it from the same code path. The cause never
  changes a verdict or its dedup, and an unknown code shows a fixed marker,
  never the raw value. See
  [restic-backup-ops § Failure cause in alerts](<../../runbooks/restic-backup-ops.md#failure-cause-in-alerts-failure_reason-1067>).
- **Blind is never healthy.** An inability to evaluate (unreadable inventory or
  pointer, missing declaration, a declaration with no freshness bound) is
  `UNKNOWN`, and it alerts. `ALL_HEALTHY` requires every check to pass.
- **Detection latency.** A dark canary is reported by the first health-check run
  after its tick passes 35 min, so within about 12 h 35 min. A missed backup is
  reported within about 12 h of the snapshot passing its 28 h bound. A run that
  catches up after downtime may report the canary stale once; that is true, and
  it is by design.
- **Shared evaluator.** CI sentinels guard against a regression in the evaluator the two watchers share.
- **Off-host dead-man (#1077, decided by RFC [#1069](https://github.com/kentonium3/kg-automation/issues/1069)).** Both watchers share one host, one
  `claude` user manager, one checkout and one ntfy topic, so losing any of
  them silences both. Each watcher therefore pings its own hosted
  healthchecks.io check after every run (`scripts/common/deadman.py`). If the
  pings stop, healthchecks.io **emails** Kent, deliberately never through ntfy.
  - The canary's check alerts about an hour after silence (15 min period plus
    45 min grace). The health check's check is on a Cron schedule matching its
    11:00 and 23:00 timer. The timer uses host-local time, and office2 is
    `Etc/UTC`.
  - **A `success` ping means liveness plus a working channel, not component
    health.** The watcher must have run without an execution fault and the
    alert channel must be ok, judged freshly every run with no state: the
    topic is configured, a read-only `ntfy /v1/health` probe answers healthy
    (in the same transport context as real delivery), and every alert this
    run tried to send was delivered. Anything else pings `/fail`, which emails
    at once.
  - Accepted residuals: a revoked or mistyped topic on a healthy ntfy server
    is caught only when the next real alert fails to deliver, and losing both
    attempts of a ping produces one false email. Runbook:
    [canary-registry-ops § Off-host dead-man pings](<../../runbooks/canary-registry-ops.md#off-host-dead-man-pings-1077>).

## 6. Adding a new scanner / alert producer — the checklist

Follow these steps; each maps to an invariant above.

1. **Declare the signal in data, not code.** For a component-health check, add a
   `health_check` to its `service-inventory.json` entry (freshness → `state-file`
   / `tick-signal-file` / `signal-file` + `state_path` + `max_age_seconds`;
   liveness → `http`/`shell`/`systemd-status` + `endpoint`). For a new *domain*
   scanner, declare its watch-list in its own data file (as trust-scan does with
   its baseline). Never special-case an ID in code.
2. **Share the alert bus.** Emit via `scripts.common.alert_bus.emit(Alert(...))`
   only. Do not write a new ntfy/curl path (INV-003). Pick a `source` of
   `<scanner>:<subject>` and a severity from `info`/`warn`/`error`/`critical`.
3. **systemd `--user` timer + `OnFailure=` + verify-before-enable.** Model the
   `.service`/`.timer` on the canary's; add an `OnFailure=` shim so a runner
   crash is caught out-of-band; make the deploy entrypoint run the real unit once
   and assert state was written *before* enabling the timer.
4. **Write a durable ledger.** Every tick appends a per-subject JSONL line
   (including the non-paging outcomes) and overwrites a tick-signal pointer. Make
   both writes atomic (temp file + `os.replace`) and best-effort (a ledger fault
   never aborts the pass).
5. **Register in the inventory for self-observability.** Add the scanner itself to
   `service-inventory.json` with a freshness `health_check` on its own
   tick-signal, so another watcher can watch *it* (for the canary this is
   `felix-health-check`'s dead-man's switch, §5a; give that freshness check a
   `key_ledger` so "alive" means success, not merely a recent file).
   A scanner that can't be watched is a blind spot.
6. **Report coverage gaps honestly.** If your scanner can't evaluate something it
   *should*, surface that as a first-class `gap`/`unknown` outcome — never a
   silent skip (no-silent-drop).

## 7. Doctrine-migration-ready pattern statement

The following is a **self-contained pattern statement** intended to be liftable
into a spec-kitty charter/doctrine tactic later, with the §4 invariants as
candidate directives. It restates the pattern with no dependency on the two
exemplars:

> **The Deterministic-Scanner pattern.** Felix observes its own state with
> single-responsibility scanners. Each scanner (a) reads *what to watch* from a
> declared data surface, never a hard-coded list; (b) runs as a periodic
> deterministic process (systemd `--user` timer, no LLM in the tick path);
> (c) gates observation on a declared *lifecycle status* so that intentionally-off
> components are silent by construction; (d) emits every actionable finding
> through the **one** canonical alert bus, routed by audience; and (e) writes a
> durable, append-only, per-subject ledger plus a self-health tick-signal every
> tick — even when delivery fails. Scanners are **siblings that share the bus, not
> the scanner**: a new signal domain is a new scanner, never a branch inside an
> existing one. A finding the scanner *cannot* evaluate is itself surfaced (no
> silent drop); a transition always alerts (including recovery); an
> un-actionable-yet condition pages only once it persists past the dedup window.
> The push channel serves the human in real time; the ledger serves later agents
> and watchdogs as the queryable substrate of record.

**Candidate directives** (the §4 invariants, phrased for a directive layer):
status-gates-health · no-silent-drop · deterministic-tick (0 tokens) ·
fail-open-pass · durable-ledger-on-delivery-failure · single-canonical-alert-stream ·
transition-always-emits-with-persistence-gated-unknowns.

## Cross-references

- **Status contract**: [ADR-0006](<./adr/0006-felix-component-lifecycle-status-contract.md>) — status gates health (the load-bearing computation rule).
- **Alert bus**: [alerting.md](<../../runbooks/alerting.md>) — the #701 `felix-alert` bus how-to + schema; ledger is #706.
- **Canary exemplar**: [canary-registry-ops.md](<../../runbooks/canary-registry-ops.md>) — `felix-canary` ops (#327), including the crash-loop stage (#1133, §2a).
- **Trust-scan exemplar**: [trust-reporting-detector.md](<../../runbooks/trust-reporting-detector.md>) — `felix-trust-scan` ops (#683).
- **Sibling decision**: [decisions.jsonl](<../coherence/decisions.jsonl>) `DEC-007` (siblings, shared bus) — and `DEC-002` (no model-asserted state) / `DEC-006` (behavioral verification).
- **Coherence invariant**: [doctrine.md](<../coherence/doctrine.md>) `INV-003` (one canonical alert stream) / `INV-001` (no fabrication) / `INV-002` (no silent fallback).
- **Engineering principles**: [engineering-principles.md](<../engineering-principles.md>) #8 (suspension as an operational state — the backing for status-gates-health).
- **Data flows**: [data-flows.md](<./data-flows.md>) — the `felix-canary`, `felix-trust-scan`, and `#701-alert-bus-emit` flow entries.
- **Program context**: Foundation 1 / Epic #516 (health & observability); canary dead-man's switch shipped in #1063 (§5a); off-host dead-man pings to healthchecks.io (RFC #1069, implemented #1077; Felix-outage watchdog #269 separate); alert-responder RFC #707.
