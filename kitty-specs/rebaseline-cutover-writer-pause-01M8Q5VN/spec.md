# Mission Specification: Rebaseline survives the cutover writer pause

**Mission Branch**: `kitty/mission-rebaseline-cutover-writer-pause-01M8Q5VN` (lands on `fix/rebaseline-cutover-writer-pause`)
**Created**: 2026-11-30
**Status**: Draft
**Input**: kentonium3/kg-automation#1164. Every Vikunja release ACTIVATE deploy ends with rebaseline outcome `unexpected_drift` on `openclaw-cron.txt`, because the cutover keeps the Felix crons paused while felix-deployer checks for drift. Kent's constraint: a real cron change during a cutover must still alert.

## Revision 2 (2026-11-30) — confirmed by Kent, 2026-11-30

The post-plan review (Codex gpt-6.1-sol; paula-patterns on Claude Opus 5.5) showed that FR-003 as first confirmed ("a different set restarts the window") lets an alternating or growing drift avoid alerting indefinitely, which breaks C-001. It is superseded by FR-003a (one window per episode, never restarted by set changes), and FR-009 (held evidence stays unexpected) is added. Both are strictly stronger than the confirmed intent. The original rows are kept for history.

## Background (verified 2026-11-30, office2 tick log)

The deployer already recovers on its own. On both ACTIVATE deploys that day (0046 and 0048), the reconcile on the apply tick saw drift `{docker-images.txt, openclaw-cron.txt}` against an expected set of `{docker-images.txt}`. It reported `unexpected_drift`, sent the ntfy alert, stamped the applied record and kept its pending token. The **next tick**, about 6 minutes later (17:20:22Z and 20:55:21Z), saw only `docker-images.txt` drift, because the crons had resumed, and completed the rebaseline with 15/15 baselines. The cost is therefore:

1. a false security alert on every cutover;
2. an applied record that stays stamped `unexpected_drift` after the deployer has completed;
3. an unnecessary manual baseline reset that follows the alert's guidance, which also destroys drift evidence.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A cutover's temporary pause does not raise a security alert (Priority: P1)

Kent runs a Vikunja release cutover. The runbook pauses the Felix crons, ACTIVATE deploys, and the crons resume at acceptance a few minutes later. felix-deployer re-checks the drift across a short confirmation window, sees it resolve, completes the rebaseline, and sends no alert.

**Why this priority**: this is the reported defect. Every cutover today ends with a false alert and a manual reset.

**Independent Test**: simulate an audited deploy whose first reconcile sees an extra unexpected baseline and whose next reconcile sees only expected drift. Assert that no unexpected-drift alert is sent and the rebaseline completes.

**Acceptance Scenarios**:

1. **Given** a pending rebaseline that expects `docker-images.txt`, **When** the first reconcile sees `{docker-images.txt, openclaw-cron.txt}` and the next sees `{docker-images.txt}`, **Then** the rebaseline completes and no unexpected-drift alert is sent.
2. **Given** the same first observation, **When** the next reconcile sees no drift at all, **Then** the pending rebaseline resolves as it does today for a clean audit, and no unexpected-drift alert is sent.

---

### User Story 2 - A real unexpected change still alerts (Priority: P1)

Something actually changes a monitored surface, for example a cron added during a cutover. The drift is still there after the confirmation window, so felix-deployer sends the unexpected-drift alert once and leaves the baselines intact.

**Why this priority**: this is Kent's hard constraint. Removing the false alarm must not open a blind spot.

**Independent Test**: simulate an unexpected drift that persists on every reconcile. Assert that exactly one unexpected-drift alert is sent, no later than the end of the confirmation window, and that no rebaseline or baseline reset happens.

**Acceptance Scenarios**:

1. **Given** unexpected drift that persists, **When** the confirmation window elapses, **Then** exactly one unexpected-drift alert is sent and the baselines are not reset.
2. **Given** unexpected drift whose set keeps changing (X, then X+Y, then Y) without any clean audit in between, **When** 15 minutes have passed since the first unexpected observation, **Then** the alert fires. A set change never restarts the window (FR-003a, rev 2).
3. **Given** the alert has fired, **When** later reconciles see the same unexpected drift, **Then** no duplicate alert is sent. This is today's deduplication behaviour.

---

### User Story 3 - The deploy record tells the truth (Priority: P2)

Kent, or an agent, reads an applied deploy record after a cutover. It shows the final rebaseline outcome. If an unexpected observation was held and then cleared, it says so, rather than a stale `unexpected_drift`.

**Why this priority**: today's misleading stamp is what prompts the unnecessary manual reset. Lower than P1 because the alert is the primary trigger.

**Independent Test**: run the US1 scenario and assert that the applied record's rebaseline field ends as `completed`, with a note that an unexpected observation was held and cleared.

**Acceptance Scenarios**:

1. **Given** an applied record first stamped while the outcome was held, **When** a later tick completes the rebaseline, **Then** the record's rebaseline field shows `completed` and records that an unexpected observation was held and cleared.
2. **Given** unexpected drift that persists past the window, **Then** the record shows `unexpected_drift`, as today.

### Edge Cases

- The deployer restarts during the confirmation window. The window must survive the restart: it is measured from a persisted first-observation time, not from in-memory tick counts.
- An audit inside the window is inconclusive, for example the audit command fails. That does not count as resolution and does not reset the window.
- The pending token reaches its stale age while held. The stale alert behaves as today.
- A rebaseline attempt fails after the drift resolves. The `rebaseline_failed` alert behaves as today.
- A second audited deploy lands during the window. Its expected baselines fold into the pending token as today. Expected drift never counts as unexpected.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Hold the first unexpected-drift alert | As Kent, I want an unexpected-drift observation to be re-checked across a confirmation window before it alerts, so that a temporary cutover state does not raise a false security alert. | High | Open | [build] | no — today's code alerts on the first observation, so a no-op fails the US1 test |
| FR-002 | Alert when unexpected drift persists | As Kent, I want an unexpected drift that persists for the whole confirmation window to raise the unexpected-drift alert exactly once, so that a real change is never hidden. | High | Open | [ratchet] | yes — today already alerts. Paired with FR-001 on the same fixture (persisting vs clearing drift), so the pair cannot pass a no-op |
| FR-003 | Restart the window on a different unexpected set | As Kent, I want the window to restart when the unexpected baseline set changes to one not seen before, so that a new unexpected change gets its own full window and still alerts. | High | Superseded by FR-003a (rev 2, 2026-11-30) | [build] | no — needs the window to exist; a no-op has none |
| FR-003a | One window per unexpected episode | As Kent, I want the confirmation window to run from the first unexpected observation, and to close only when a clean audit shows no unexpected drift, never restarting when the unexpected set changes, so that an alternating or growing drift cannot keep itself from alerting. | High | Open | [build] | no. Paired controls: alternating {X}/{X,Y} and growing A→A+B→A+B+C each alert by the first tick at or after 15 min |
| FR-009 | Held evidence stays unexpected | As Kent, I want any baseline that was ever held as unexpected to stay outside the expected set for that pending rebaseline, so that a later deploy which expects that baseline cannot absorb the held change before it alerts. | High | Open | [build] | no. Paired control: a fold that expects the held baseline mid-episode still alerts |
| FR-004 | Never reset baselines over unexpected drift | As Kent, I want baselines left intact whenever unexpected drift is present, held or alerted, so that evidence of a real change is preserved. | High | Open | [ratchet] | yes — today's behaviour. Positive control on the same fixture: the clearing case does rebaseline |
| FR-005 | Record the final outcome on the applied record | As Kent, I want the applied deploy record to show the final rebaseline outcome, and to note that an unexpected observation was held and cleared, so that the record does not prompt an unnecessary manual reset. | Medium | Open | [build] | no — today the record keeps the first-tick stamp |
| FR-006 | Survive a deployer restart mid-window | As Kent, I want the confirmation window measured from a persisted first-observation time, so that a restart neither suppresses nor duplicates the alert. | High | Open | [build] | no — needs persisted window state |
| FR-007 | Inconclusive audits don't resolve the window | As Kent, I want an inconclusive audit inside the window to leave the held state unchanged, so that an audit failure cannot clear a real drift. | Medium | Open | [build] | no — paired with the clearing case on the same fixture |
| FR-008 | Runbooks describe the held alert | As an operator, I want `security-baseline-ops.md` and the cutover runbook to say that unexpected drift is held for the confirmation window, and that a cutover's writer pause needs no manual reset, so that the documented response matches the system. | Medium | Open | [build] | no — today's docs say to investigate on the first alert |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Bounded alert latency | A persisting unexpected drift alerts no later than 3 ticks after its first observation (about 15 minutes at the current tick cadence) and never later than 20 minutes of wall-clock time. | Security | High | Open |
| NFR-002 | Tick never crashes | A malformed or missing held-window state is treated as "no window yet" (a fresh hold), and never raises into the tick or suppresses an alert past NFR-001's bound. | Reliability | High | Open |
| NFR-003 | One alert per unexpected set | At most one unexpected-drift alert is sent per distinct unexpected baseline set per pending token. | Reliability | Medium | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Security property | A real change to a monitored surface during or outside a cutover must still alert. Kent's hard constraint (2026-11-30). | Security | High | Open |
| C-002 | No declare-expected shortcut | `openclaw-cron.txt` must not be added to the ACTIVATE manifest's expected baselines. That would absorb a real cron change. | Security | High | Open |
| C-003 | No operator dependence | The fix must not depend on an operator remembering a manual step during a cutover. | Business | High | Open |
| C-004 | Pipeline deploy, rebaseline | felix-deployer is an audited surface. The change deploys through the `deploys/queued/` manifest pipeline, and its merge records the rebaseline disposition. | Technical | High | Open |
| C-005 | Scope | The daily security audit's own alerts, the cutover's writer pause, and the `rebaseline_failed` and `stale` alerts are out of scope and unchanged. | Business | Medium | Open |

### Key Entities

- **Pending rebaseline token**: felix-deployer's persisted record of a pending rebaseline: expected baselines, pending-since time, alerts already sent. It gains the held-window state: when the current unexpected set was first observed, and which set it was.
- **Confirmation window**: the period, 3 ticks with a wall-clock cap, during which an unexpected observation is re-checked before it alerts.
- **Applied deploy record**: the durable YAML record of a deploy. Its `rebaseline` field carries the final outcome.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A Vikunja cutover whose writers resume within the window produces zero unexpected-drift alerts and needs zero manual baseline resets. — [build] · no-op passable: no
- **SC-002**: A simulated persisting unexpected drift produces exactly one alert within 20 minutes of first observation, in 100% of test runs, including across a simulated deployer restart. — [ratchet] · no-op passable: yes (paired with SC-001 on the same fixture)
- **SC-003**: After a held-then-cleared observation, the applied record's rebaseline field reads `completed` and records the held observation. — [build] · no-op passable: no

## Assumptions

- The window applies to every audited deploy, not only Vikunja. A one-off unexpected drift on any deploy deserves the same short re-check.
- 3 ticks is a tunable constant. The plan sets the exact value and wall-clock cap within NFR-001.
- Today's cutover acceptance took under 6 minutes. Cutovers whose writers stay paused longer than the window will still alert. That is accepted (option A chosen over a pause-aware hold, 2026-11-30).

## Domain Language

- **Unexpected drift**: drift on a baseline outside the pending token's expected set. Canonical term; avoid "bad drift" and "security drift".
- **Held**: an unexpected observation inside its confirmation window, re-checked and not yet alerted.
- **Writer pause**: the cutover runbook's pause of Felix crons and timers before ACTIVATE.
