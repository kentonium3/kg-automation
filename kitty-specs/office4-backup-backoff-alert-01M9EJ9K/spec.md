# Mission Specification: office4 backup: backoff retries and early missed-run alert

**Mission Branch**: `feat/office4-backup-backoff-alert`
**Created**: 2026-12-09
**Status**: Draft
**Input**: kentonium3/kg-automation#1205 (`spec: ready`, P2-infra), plus Kent's discovery answers of 2026-12-09 (decisions `01M9EJA1PZ7DABYNVKFM1HHPTS`, `01M9EQ15YPNYK5TBDDN000J53B` and `01M9EQ18R9T7N22R9KNRV0HSKE`).

## Background

On 2026-12-08, office2's LAN address changed. office4's 03:30 backup could not reach office2. It retried three times in 45 minutes, gave up for the day, and Kent was paged only about 28 hours later, by a generic "stale" alert. The address is now fixed by a router reservation (#1202). This mission makes the next miss, whatever its cause, recover itself more often and get reported the same morning.

The backup record travels from office4 to office2 over the same path that fails. So when office4 cannot reach office2, office2 cannot learn the reason. It can only notice that no fresh record arrived.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A missed night is reported the same morning (Priority: P1)

Kent is the only person paged. If office4's nightly backup has not succeeded by 09:00 Eastern, office2 sends him one page that morning. The page says the backup was missed and that office4 may not be able to reach office2. It does not claim a cause it cannot know.

**Why this priority**: The 2026-12-08 miss went unreported for about 28 hours. Reporting it on the same morning is the main value of this mission.

**Independent Test**: Give office2's monitor a backup record whose last success predates tonight's scheduled run. Evaluate it at 08:59 and at 09:01 Eastern, and check that exactly one page fires, at 09:01, with the missed-run wording. Repeat with a record from a success tonight, and check that no page fires.

**Acceptance Scenarios**:

1. **Given** no record from a success since tonight's scheduled run, **When** office2 evaluates at or after 09:00 Eastern, **Then** Kent receives one missed-run page with wording that suggests office4 may not reach office2.
2. **Given** a record from a success since tonight's scheduled run, **When** office2 evaluates at or after 09:00 Eastern, **Then** no missed-run page fires.
3. **Given** a missed-run page has already fired for this night, **When** office2 evaluates again later that day, **Then** no second missed-run page fires for the same night.
4. **Given** it is before 09:00 Eastern, **When** office2 evaluates while no success has been recorded tonight, **Then** no missed-run page fires.

---

### User Story 2 - A failed run keeps retrying, with longer and longer waits (Priority: P1)

When the nightly run fails, office4 retries five more times, waiting longer before each retry: about 15, 25, 42, 71 and 120 minutes. A short outage (a router reboot, an address change) is then covered without Kent doing anything. A run that keeps failing stops by about 08:15 (03:30, plus up to 10 minutes of randomized delay, plus 4 h 33 min of waits), before office2's 09:00 check.

**Why this priority**: Recovering automatically is better than being paged. Today the retry window is 45 minutes, which is shorter than many ordinary outages.

**Independent Test**: Check the installed service definition on office4 for the retry schedule. Then make a test run fail and watch the timestamps of successive attempts in the journal grow according to the schedule.

**Acceptance Scenarios**:

1. **Given** the nightly run fails, **When** it is retried, **Then** each wait is longer than the last, starting at 15 minutes and never exceeding 2 hours.
2. **Given** every attempt fails, **When** the retries are exhausted, **Then** there are at most 6 attempts in total, and no new attempt starts after about 08:15 Eastern.
3. **Given** a retry succeeds, **When** it finishes, **Then** no further retry runs that night, and the uploaded record shows the success.

---

### User Story 3 - The existing safeguards keep working (Priority: P2)

The 28-hour "stale" alert stays as a backstop. The existing failed-run alert (a record that arrived but reports failure) keeps working. The backup's access arrangements are unchanged.

**Why this priority**: The new rule adds to these safeguards; it must not quietly replace or weaken them.

**Independent Test**: Run the existing monitor tests for the stale and failed-record rules, unchanged, against the new build.

**Acceptance Scenarios**:

1. **Given** the record has not been refreshed for more than 28 hours, **When** office2 evaluates, **Then** the existing stale alert still fires.
2. **Given** a fresh record that reports a failed backup, **When** office2 evaluates, **Then** the existing failed-backup alert still fires, and its wording is not the missed-run wording.

### Edge Cases

- **office4 off or asleep all night.** The 09:00 page fires. The wording covers this, because it does not claim the cause.
- **office4 turned on after 09:00.** The page has already fired. The timer's catch-up run then backs up late. That is fine; no all-clear message is needed.
- **A record arrived tonight but reports a failure.** office4 could reach office2, so the "may not reach office2" wording would mislead. The existing failed-backup alert covers this case, and the missed-run page either stays silent or says only that the backup was missed.
- **A long retry still running at 09:00.** The page fires. A later success is acceptable: "a late page is acceptable; a silent miss is not".
- **Daylight-saving changes.** The 09:00 deadline is Eastern wall-clock time in both winter and summer.
- **The deadline-check host is down at 09:00.** The page fires on the first evaluation after office2 is back up, at most once per night.
- **The record's own timestamps are skewed or in the future.** The existing future-skew guard applies; the deadline rule must not treat a future-dated record as tonight's success.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Retry with growing waits | As Kent, I want a failed nightly backup retried with growing waits (15 min first, about 2 h cap, 5 retries) so that ordinary outages recover by themselves. | High | Open | [build] | no — today's unit retries at a fixed 15 min, 3 starts; the check reads the installed schedule |
| FR-002 | Retries end before the deadline | As Kent, I want the last retry to start no later than about 08:15 Eastern so that the 09:00 check sees a settled result. | High | Open | [build] | no — computed from the configured schedule and the 03:30 start (with its randomized delay) |
| FR-003 | Missed-run deadline page | As Kent, I want one page if no success has been recorded since tonight's scheduled run by 09:00 Eastern so that I hear about a miss the same morning. | High | Open | [build] | no — paired with FR-004 on the same fixture: success-tonight stays silent, no-success-tonight pages |
| FR-004 | Silent after success | As Kent, I want no missed-run page when tonight's backup succeeded so that the page means something. | High | Open | [build] | no — same fixture as FR-003, differing only in the record's success timestamp |
| FR-005 | One page per night | As Kent, I want at most one missed-run page per missed night, however often office2 evaluates, so that a miss does not flood my phone. | High | Open | [build] | no — evaluated repeatedly after 09:00 on the same fixture; only the first evaluation pages |
| FR-006 | Honest wording | As Kent, I want the missed-run page to say the backup was missed and that office4 may not be able to reach office2, without claiming a cause, so that I know where to look first. | Medium | Open | [build] | no — asserted on the delivered page text |
| FR-007 | Eastern wall-clock deadline | As Kent, I want the 09:00 deadline in Eastern time across daylight-saving changes so that the page always arrives at the same local time. | Medium | Open | [build] | no — fixtures on both sides of a DST change |
| FR-008 | Stale backstop kept | As Kent, I want the 28-hour stale alert to keep working so that a failure of the new rule is still caught. | High | Open | [ratchet] | yes — paired with FR-003's positive control; existing stale tests run unchanged |
| FR-009 | Failed-record alert kept | As Kent, I want a fresh record that reports failure to keep raising the existing failed-backup alert so that a reachable-but-failing backup is not described as unreachable. | High | Open | [ratchet] | yes — paired with FR-003's positive control; existing failed-record tests run unchanged |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Page latency | The missed-run page is sent within 15 minutes after 09:00 Eastern whenever office2 is up. | Reliability | High | Open |
| NFR-002 | No false page after success | Across a simulated 30-night run with a success every night, no missed-run page is sent (0 false pages). | Reliability | High | Open |
| NFR-003 | Bounded retry load | No more than 6 backup attempts per night (1 scheduled + 5 retries). | Reliability | Medium | Open |
| NFR-004 | No secrets in output | No new log line, record field or page text contains the repository password, key material or environment contents (0 occurrences in tests). | Security | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | office4 stays unmanaged | office4 gains no path to office2's alerting and is not a deploy target (ADR-0008). office4 changes ship as repo files that Kent installs with the existing office4 installer. | Technical | High | Open |
| C-002 | Backup access unchanged | The jailed backup account, its LAN-only path and its lock are unchanged. The tailnet is not used for the backup path. | Security | High | Open |
| C-003 | Detection on office2 only | The deadline rule runs on office2, using only the record office4 already uploads. | Technical | High | Open |
| C-004 | office2 ships through a manifest | office2 changes deploy through `deploys/queued/` and felix-deployer, with the audited-surface rebaseline handled as the deploy discipline requires. | Technical | High | Open |
| C-005 | No undelivered-alert replay | Resending a page that failed to send is out of scope (#1203). | Business | Medium | Open |
| C-006 | Record format unchanged | The record's key set stays as office4-scheduled-backup's data-model defines it, unless the plan shows that a change is needed and gives the reason. | Technical | Medium | Open |

### Key Entities

- **Backup record**: the document office4 uploads after every run. It carries the time of the last success, the exit codes and repository measurements. office2's monitor reads it.
- **Nightly window**: the period from tonight's scheduled run (03:30 Eastern, plus up to 10 minutes of randomized delay) to the 09:00 Eastern deadline.
- **Missed-run page**: one alert per missed night, delivered through office2's existing alert path.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A night with no successful backup is reported to Kent by 09:15 Eastern the same morning, instead of about 28 hours later. — [build] · no-op passable: no
- **SC-002**: An outage of office2's reachability that lasts under 4 hours, starting at 03:30, ends with a successful backup and no page. — [build] · no-op passable: no
- **SC-003**: Nights that end in a success produce zero missed-run pages. — [build] · no-op passable: no
- **SC-004**: The stale and failed-record alerts behave exactly as before. — [ratchet] · no-op passable: yes — paired with SC-001's positive control

## Assumptions

- Kent sees the page on his phone. office4 itself gets no desktop notification (confirmed 2026-12-09).
- The deadline check runs on office2's existing monitoring and alert machinery (confirmed 2026-12-09).
- A page that fails to send is not resent. That is #1203 (confirmed 2026-12-09).
- No all-clear message is sent when a late catch-up run succeeds after the page.
- Jitter is not used: there is one client, so there is nothing to spread out.

## Architecture Impact

From `signal-to-doc-map.json` (`mission-architecture-impact`) change classes: `service-added-or-modified`, `systemd-unit-added-or-modified`, `data-flow-added-or-modified`, `runbook-modified` and `deploy-manifest-added`. Docs to review in this mission's merge:

- `docs/design/architecture/data/service-inventory.json` and `service-inventory.md` (the office4-restic-backup health check gains the deadline rule; the office4 unit gains the retry schedule)
- `docs/design/architecture/service-dependencies.view.md`
- `docs/design/architecture/data/audited-surfaces.json` (if the office2 monitor's units or config are an audited surface)
- `docs/design/architecture/data/data-flows.json`, `data-flows.md`, `data-flows.view.md` (`office4-backup-record-observation`)
- `docs/design/architecture/backup-and-recovery.md` and `docs/runbooks/office4-backup-ops.md` (what the new page means and what to do)
- `docs/INDEX.md`
- `docs/runbooks/deploy/discipline.md` and `scripts/deploy/lib/README.md` (review only, for the manifest)
- `docs/design/felix-capability-roadmap.md`

## Addendum: plan rulings (2026-12-10)

These were made by the lead under the mission's lean-delivery@1 posture, recorded in plan.md under "Rulings made during planning". They refine this spec without changing Kent's decisions.

- **FR-003 and FR-006, refined.** The missed-run page fires when *no record at all* has arrived from office4 since tonight's run, judged by the record's always-written finish time. A record from tonight that reports a failure proves office4 reached office2. The existing failed-backup alert owns that case (FR-009), so the "may not reach office2" wording is never attached to it.
- **Assumptions, changed.** "No all-clear message is sent" is replaced. When a record for the judged night arrives after a page, office2's standard INFO "recovered" notice is sent, as for every other monitored component.
- **FR-002, scoped (2026-12-10, after the Codex post-plan review).** "About 08:15" assumes each attempt fails quickly. In the case this mission is about, office2 unreachable, an attempt fails within about 7 minutes, so the last start is before about 08:50, still ahead of the 09:00 check. A failure that runs for hours can push retries later. That is rare, the 6-attempt cap (NFR-003) still holds, and the 09:00 page fires regardless.
- **Edge cases, added (2026-12-10).** A missing record file counts as "no record" (it pages). A record that exists but cannot be read is left to the component's own check and does not change the nightly page. A second consecutive missed night pages at its own 09:00 even if the first night's page was late.
