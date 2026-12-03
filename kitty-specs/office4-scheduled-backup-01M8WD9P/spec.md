# Mission Specification: office4 scheduled backup

**Mission Branch**: `kitty/mission-office4-scheduled-backup-01M8WD9P` → `feat/office4-scheduled-backup`
**Created**: 2026-12-02
**Status**: Draft
**Input**: kentonium3/kg-automation#913, plus the design record `docs/design/office4-backup.md` v0.2 (branch `feat/913-office4-restic-backup`). The Intent Summary was confirmed by Kent on 2026-12-02 and supersedes the design where they differ: the target, the access identity, and the source-set shape.

## Revision 2 (2026-12-02): plan-phase rulings

Kent ruled two planning decisions on 2026-12-02 (decisions `access_transport` and `health_observer`). Rows are added, not rewritten:
- **Transport:** office4 reaches office2 through a jailed, file-transfer-only account on office2's sshd over the LAN. Tailscale SSH bypasses sshd, so it cannot restrict an account.
- **Health observer:** office2's existing canary evaluates a record office4 uploads next to the repository, so a dead office4 is still noticed. C-002 is superseded by C-002a, and the matching Out of Scope line is struck.

## Revision 3 (2026-12-02): post-plan review corrections

The post-plan review (Codex gpt-6.1-sol; paula-patterns on Claude Fable 5.2) found that three statements in this spec contradict the plan Kent's rev-2 rulings imply. They are corrected here, dated, and the originals kept:
- The Assumption that `claude`'s write access to `/mnt/backups` "stays as it is" is **superseded**. An sshd jail requires a root-owned, non-group-writable parent, so `/mnt/backups` becomes `root:secondbrain 0750`. `claude` keeps traversal and read, and keeps full write inside its own `restic-repo`, which is the only place office2's backup writes.
- The Key Entities path `office2:/mnt/backups/office4-restic` becomes `office2:/mnt/backups/office4/repo`. The interim repository is moved there.
- The Assumption "reachable over the tailnet" becomes "reachable on the LAN", per the rev-2 transport ruling.

C-002a's "office2 changes go through the normal manifest pipeline" stands. The plan adds a verification-only manifest (plan rev 2).

## Background (verified 2026-12-02)

office4 is Kent's primary development machine. It holds state that git does not cover:
- agent memory and session stores (`~/.claude`, `~/.codex` and their work-hat twins);
- credentials (`~/.config/secrets`, `~/.ssh`);
- local-only repositories (for example `cs-capacity-model`);
- unpushed branches and worktrees.

Until 2026-12-02 it had **no backup of any kind**:
- restic was installed with a password file, but no repository existed and no timer ran;
- Timeshift was configured with every schedule off, targeting the same disk;
- the August design never reached a build.

On 2026-12-02 one manual snapshot was taken, approved by Kent:
- repository `office2:/mnt/backups/office4-restic`, on office2's 916 GB USB drive, over SFTP as the `claude` account;
- snapshot `dcea691c`: 10.6 GiB stored; integrity check passed; a test restore matched.

Nothing refreshes it. This mission makes the backup scheduled, verified, health-checked and alerting.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Nightly backup without anyone doing anything (Priority: P1)

Every night office4 backs up Kent's home directory to its own repository on office2's backup drive. It runs unattended, as Kent's own user, with no sudo, and applies the retention policy afterwards.

**Why this priority**: this is the protection itself. Without it nothing else matters.

**Independent Test**: let the scheduled job run, or trigger it, and confirm a new snapshot appears in the repository and its record shows success.

**Acceptance Scenarios**:

1. **Given** office2 is reachable, **When** the nightly job fires, **Then** a new snapshot of the configured source set exists in the office4 repository and the job records success.
2. **Given** snapshots older than the retention policy, **When** the job's retention step runs, **Then** only the policy's daily, weekly, monthly and yearly snapshots remain for this host.
3. **Given** a directory newly created under the home directory and not excluded, **When** the next nightly job runs, **Then** that directory is in the snapshot without any configuration change.

---

### User Story 2 - Kent is told when backups stop or go wrong (Priority: P1)

If a backup fails, goes stale, captures nothing, or the repository is damaged or wiped, Kent gets an alert. He never has to notice the absence of a backup himself.

**Why this priority**: an unmonitored backup fails silently. That is the exact failure this mission exists to end; the backup existed in intent for three months without running.

**Independent Test**: feed the health check each failure condition and confirm it reports unhealthy and alerts. Feed it a healthy record on the same fixture and confirm it stays quiet.

**Acceptance Scenarios**:

1. **Given** office2 is unreachable at backup time, **When** the job runs, **Then** it records a failure and Kent receives an alert.
2. **Given** no successful snapshot in the last 28 hours, **When** the health check runs, **Then** it reports unhealthy and alerts.
3. **Given** a snapshot that captured zero files or is missing a configured source root, **When** the health check runs, **Then** it reports unhealthy.
4. **Given** the weekly integrity check failed, **When** the health check runs, **Then** it reports unhealthy.
5. **Given** an established repository that suddenly holds a single snapshot, **When** the health check runs, **Then** it reports unhealthy (wiped or re-created repository).
6. **Given** the health checker itself has stopped running, **When** that is next observed, **Then** it is reported as stale rather than read as healthy.

---

### User Story 3 - A restore actually works (Priority: P1)

Kent can restore files from the backup, and that ability has been demonstrated, not assumed.

**Why this priority**: #913's success criteria require a restore test. A backup that cannot be restored is not a backup.

**Independent Test**: restore a known file from a scheduled snapshot to a scratch location and compare it with the original.

**Acceptance Scenarios**:

1. **Given** a scheduled snapshot, **When** a documented restore of a known file to a scratch location is run, **Then** the restored file is byte-identical to the original at snapshot time.

---

### User Story 4 - The backup cannot reach anything else on office2 (Priority: P2)

The nightly job logs in to office2 as a dedicated account. That account can only transfer files, and can only reach the office4 repository. It is not an agent account and not Kent's human account.

**Why this priority**: the interim snapshot used the `claude` agent account, which breaks the rule that agent accounts are for agents. It also gives an unattended job on another machine standing access to office2's service data.

**Independent Test**: as the dedicated account, confirm SFTP into the repository works, while an interactive shell, a command, and access outside the repository are all refused.

**Acceptance Scenarios**:

1. **Given** the dedicated account, **When** office4's job connects, **Then** it can read and write the office4 repository.
2. **Given** the dedicated account, **When** anything other than file transfer into the repository is attempted (a shell, a command, a path outside the repository), **Then** it is refused.

---

### Edge Cases

- **office2 down, asleep or rebooting at backup time:** record a failure and alert; never record success.
- **Repository locked by a crashed earlier run:** handled without manual intervention where safe, otherwise surfaced as a failure; never a silent hang.
- **The password file is unreadable, or the repository path is missing:** both exit codes stay at the sentinel and the check reports unhealthy (design test 19).
- **office4's clock is wrong:** office4 is a desktop in a non-UTC timezone. A future-dated snapshot beyond tolerance reports unhealthy rather than "fresh forever".
- **First nights of the new scheduled repository:** the snapshot-count rule gets an explicit, dated first-run exemption. It is never inferred from other fields, because a wiped repository looks the same as a new one.
- **The backup drive on office2 fills:** low free space reports unhealthy before backups start failing.
- **A file changes while being read:** the job completes with warnings and still counts as producing a snapshot.
- **The interim snapshot:** it was taken with a different source set. Grouping retention by host means it ages out under the same policy and nothing is stranded.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Scheduled nightly backup | As Kent, I want office4 to back itself up every night unattended, as kgale with no sudo, so that protection never depends on me remembering. | High | Open | [build] | no — nothing is scheduled today; a no-op produces no new snapshot |
| FR-002 | Own repository on office2's drive | As Kent, I want office4's backups in their own repository on office2's backup drive, separate from office2's repository, so that a disk failure on office4 loses nothing and the two hosts share no credentials, retention or blast radius. | High | Open | [build] | no — a no-op writes nothing to the repository |
| FR-003 | Home directory minus explicit excludes | As Kent, I want the backup to cover all of /home/kgale except an explicit exclude list (caches, models, test states, agent-bus scratch, browser profiles, virtualenvs and node_modules), so that anything new is protected by default. | High | Open | [build] | no — paired positive control: a new non-excluded directory must appear in the snapshot, and an excluded one must not |
| FR-004 | Key outside the protected tree | As Kent, I want the repository password and the repository itself to sit outside the backup source set, so that losing the home directory never destroys the key (the #888 lesson). | High | Open | [ratchet] | yes — already true of the password file. Paired with a check that fails if the password path or the repository path is under a source root |
| FR-005 | Retention by host | As Kent, I want retention of 7 daily, 4 weekly, 6 monthly and 1 yearly snapshots, grouped by host, so that the source set can change later without stranding old snapshots from pruning. | High | Open | [build] | no — a no-op never prunes; the fixture shows over-policy snapshots removed |
| FR-006 | Weekly integrity check, read | As Kent, I want the repository's integrity checked weekly, and a failed check treated as unhealthy, so that a corrupting repository is caught. | High | Open | [build] | no — a failed-check fixture must alert; the same fixture with a passed check must not |
| FR-007 | Every recorded field is judged | As Kent, I want every field the backup records to be either judged by an explicit healthy/unhealthy rule or declared diagnostic-only, using #934's shared key-ledger, with a test failing on any field in neither list, so that no field is ever written and ignored. | High | Open | [build] | no — the reconciliation test fails on an undeclared key and passes on the declared set |
| FR-008 | Health rules | As Kent, I want the health check to report unhealthy for: a failed backup or retention step; a snapshot stale beyond 28 hours, absent, unparseable or future-dated beyond tolerance; zero files captured; a missing source root; low free space on the backup drive; a failed integrity check; a collapsed snapshot count on an established repository; and a stale checker. | High | Open | [build] | no — each rule has an unhealthy fixture and a healthy control on the same fixture |
| FR-009 | Alert on unhealthy | As Kent, I want an unhealthy result to alert me through the existing alert bus, which also records alerts that failed to deliver, so that a failure reaches my phone. Rev 2: the evaluation and the alert run on office2, so they still fire when office4 is dead. | High | Open | [build] | no — a no-op sends nothing; the fixture asserts one alert |
| FR-010 | Dedicated restricted access account | As Kent, I want office4 to reach office2 through a dedicated account that can only transfer files into the office4 repository, so that an unattended job holds no wider access and agent accounts stay agent-only. | High | Open | [build] | no — the shell, command and outside-path refusals are tested alongside the successful repository access |
| FR-011 | Demonstrated restore | As Kent, I want a documented restore procedure, exercised once against a scheduled snapshot, so that recovery is proven rather than assumed. | High | Open | [build] | no — needs a real restore whose comparison passes |
| FR-012 | Continue the existing repository | As Kent, I want the scheduled backups to continue the repository created on 2026-12-02 (re-owned by the dedicated account), so that today's snapshot is kept and ages out under the same policy. | Medium | Open | [build] | yes — a no-op leaves the repository in place. Paired with a check that the interim snapshot and the scheduled snapshots are in one repository under one host group |
| FR-013 | First-run exemption is explicit | As Kent, I want the new scheduled repository's single-snapshot state exempted only by an explicit dated instant, so that a wiped repository is never mistaken for a new one. | Medium | Open | [build] | no — before the instant one snapshot reads healthy; after it, unhealthy |
| FR-014 | Operator runbook | As Kent, I want a runbook covering setup, the office2 account commands I run, restore, rotating the password, and what each alert means, so that I can operate and recover the backup without reading the code. | Medium | Open | [build] | no — the doc does not exist today |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Detection latency | A backup that stops succeeding is reported unhealthy within 28 hours of the last good snapshot plus at most one health-check interval. | Reliability | High | Open |
| NFR-002 | Fail closed | A missing, malformed or unreadable record, or one with unparseable values, is reported unhealthy or inconclusive, never healthy. Sentinel values are integers (127), never null. | Reliability | High | Open |
| NFR-003 | Nightly run length | A nightly incremental run completes in under 30 minutes on the LAN. The first run took 2m07s for 34 GiB. | Performance | Medium | Open |
| NFR-004 | Storage footprint | The repository stays under 150 GB on office2's drive at the stated retention, given today's ~20 GB stored footprint. | Capacity | Medium | Open |
| NFR-005 | No interactive dependency | No step of the nightly run, the retention step, the integrity check or the health check needs a TTY, a password prompt, sudo, or Kent being logged in. | Operability | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Never write office2's repository | office4 never writes into office2's own restic repository. The repositories stay separate. | Security | High | Open |
| C-002 | office4 stays an unmanaged peer | Per ADR-0008, office4 is not a felix-deployer target. The office4 side is installed by hand; no deploy manifest targets office4. | Architecture | High | Superseded by C-002a (rev 2, 2026-12-02) |
| C-002a | office4 stays an unmanaged peer; office2 observes | Per ADR-0008, office4 is not a felix-deployer target, and its side is installed by hand. Changes on office2 (the canary's inventory entry, the record's landing place) are office2 changes and go through office2's normal manifest pipeline. Kent's ruling, 2026-12-02. | Architecture | High | Open |
| C-003 | Agents run no Tier 0 commands | Creating the office2 account, its SFTP restriction, re-owning the repository, and any sshd change are Tier 0. Agents write the commands, and Kent runs them as office2-kgale. The Tailscale ACL change is Tier 1 and needs before/after connectivity checks. | Governance | High | Open |
| C-004 | Reuse the shared ledger | The key-ledger evaluator and reconciliation helper from #934 are consumed, not copied. office4 supplies only its own ledger declaration and harness. | Architecture | High | Open |
| C-005 | Secrets never printed | The repository password, keys and credential values never appear in logs, records, alerts, commits or transcripts. | Security | High | Open |
| C-006 | Distinct record identity | office4's health record carries its own producer identity and is not read as office2's. | Architecture | Medium | Open |

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For 3 consecutive nights after rollout, a new office4 snapshot exists each morning without anyone acting. — [build] · no-op passable: no
- **SC-002**: Each of the eight unhealthy conditions in FR-008 produces exactly one alert in a test run, and the healthy control produces none. — [build] · no-op passable: no
- **SC-003**: A known file restored from a scheduled snapshot is byte-identical to its original. — [build] · no-op passable: no
- **SC-004**: The office2 access account refuses a shell, a command, and access outside the office4 repository, in 3 of 3 attempts. — [build] · no-op passable: no
- **SC-005**: Zero office4 backup connections use an agent account or Kent's human account after rollout. — [build] · no-op passable: no

## Key Entities

- **Office4 repository**: the encrypted restic repository at `office2:/mnt/backups/office4/repo` (rev 3; the interim location `/mnt/backups/office4-restic` is moved there). One host group, office4's.
- **Backup record**: the per-run state record written on every exit, kept outside the repository. Its keys are reconciled against the key ledger.
- **Key ledger**: office4's declaration of which record keys are judged, by what rule, and which are diagnostic-only (#934's shared contract).
- **Access account**: the dedicated office2 account that can transfer files into the office4 repository only.

## Assumptions

- office2 stays always on and reachable on the LAN (rev 3; was "over the tailnet") at the nightly backup time. When it isn't, the run fails and alerts.
- The design's numbers are kept unless the plan finds a reason otherwise: the 28-hour freshness budget, the retention policy, and the weekly integrity check.
- The alert bus is usable from office4. The plan verifies this; if it isn't, the plan says how office4 reaches ntfy without a second, unmonitored path.
- The exclude list starts from the 2026-12-02 measurement (caches 79 GB, models 70 GB, Vikunja test states 22 GB, agent-bus scratch about 19 GB, browser profiles, toolchain caches). The plan fixes the exact list.
- ~~The `claude` account's write access to `/mnt/backups` via `secondbrain` stays as it is.~~ Superseded in rev 3 (2026-12-02): `/mnt/backups` becomes `root:secondbrain 0750`. Re-owning the office4 repository to the dedicated account is what protects it.

## Out of Scope

- Off-site copies (#919).
- **Append-only protection.** The dedicated account can delete what it can write, so a compromised office4 could delete its own backups. This is a known, accepted limit for now.
- Fixing office2's unread `integrity_check_passed` field. That is office2's own defect.
- Backing up `~/models`, caches and other rebuildable bulk.
- ~~Any deploy-manifest or felix-canary registration for office4 (C-002).~~ Struck in rev 2 (2026-12-02): office2's canary now observes office4's record (C-002a). office4 itself still gets no deploy manifest.

## Domain Language

- **Snapshot**: one restic backup point. Avoid "backup" for a single point; "backup" is the whole arrangement.
- **Repository**: the encrypted restic store holding all snapshots. Avoid "repo" in user-facing text, which collides with git.
- **Interim snapshot**: `dcea691c`, the manual snapshot of 2026-12-02.
- **Access account**: the dedicated office2 SFTP-only account. Canonical name is fixed in the plan.
