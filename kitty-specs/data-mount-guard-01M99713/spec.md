# Mission Specification: Hold /data consumers and alert when /data is not mounted

**Mission Branch**: `kitty/mission-data-mount-guard-01M99713` (merges to `feat/data-mount-guard`, then to `main` by PR)
**Created**: 2026-12-07
**Status**: Draft
**Input**: kentonium3/kg-automation#1196 (body formalized to the infra template and marked `spec: ready` on 2026-12-07)

## Intent Summary (discovery record)

Discovery ran in **brief-intake mode** from issue #1196. Kent agreed the operator experience in conversation on 2026-12-07: one clear cause, nothing written to the wrong disk, and an alert on his phone ("An alert on my phone is a good alert path"). He then instructed "Proceed on #1196. Autonomous run protocol." That instruction is taken as the explicit instruction to minimise discovery. No further interview questions were asked; the assumptions below record the defaults chosen instead.

- **Primary actor:** Kent, as office2's operator, after office2 boots without its data disk.
- **Trigger:** office2 completes a boot and the data disk is not mounted at `/data`. Example: the disk check is interrupted, as on 2026-12-07.
- **Desired outcome:** every service that needs the data disk stays down, and its status names the missing disk as the reason. Nothing is written into the bare `/data` folder on the system disk. Kent gets exactly one phone alert telling him what is wrong and where to look.
- **Rule that must always hold:** while the data disk is not mounted, nothing can create anything in the bare `/data` folder on the system disk, whoever tries.
- **Main exception:** a healthy boot (data disk mounted) must behave exactly as today, with no alert and no failed service.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Nothing lands on the wrong disk (Priority: P1)

When office2 is up without its data disk, no program writes into the bare `/data` folder on the system disk. That covers the agent account's services, scheduled jobs, the container runtime and administrator processes. Data written there today disappears under the real disk once it is mounted, and it fills the system disk.

**Why this priority**: it is the only harm that can lose data or fill the system disk. The other stories make the failure clearer; this one makes it safe.

**Independent Test**: with the data disk unmounted (a drill boot, or a test host), attempt to create a file and a folder in `/data` as the agent account and as an administrator. Both attempts fail, and the folder stays empty.

**Acceptance Scenarios**:

1. **Given** office2 is up and `/data` is not mounted, **When** any process tries to create a file or folder under `/data`, **Then** the attempt fails and nothing is created on the system disk.
2. **Given** `/data` is mounted, **When** services write under `/data`, **Then** writes go to the data disk exactly as today.

---

### User Story 2 - One clear cause (Priority: P1)

When the data disk is missing, everything that depends on it stays down, and the system's failed-service listing says the data disk is the reason. Kent no longer works backwards from a dozen unrelated error messages.

**Why this priority**: on 2026-12-07 the diagnosis took an agent reading error messages until the common path showed.

**Independent Test**: in a drill with `/data` withheld, run the diagnostic command. Every `/data`-dependent service appears as held, and any that tried to start is failed with a reason naming `/data`. Services with no `/data` dependency are running.

**Acceptance Scenarios**:

1. **Given** a boot without the data disk, **When** Kent runs the one diagnostic command named in the alert, **Then** it reports `/data` as not mounted and lists the containers (Vikunja, transcription) and every agent-account service that uses `/data` as held by `/data`. Any held service that has tried to start since boot also shows as failed with a reason naming `/data`.
2. **Given** a boot without the data disk, **When** Kent connects over SSH via Tailscale, **Then** he can log in and diagnose. Remote access and the alert path are not held.
3. **Given** Kent then mounts `/data`, **When** he reboots or starts the held services, **Then** everything returns to healthy.

---

### User Story 3 - One phone alert (Priority: P1)

After a boot without the data disk, Kent's phone gets one alert naming `/data` and pointing at the disk-check log. A healthy boot sends nothing.

**Why this priority**: today nothing on office2 notices. Kent found out only because the agent-bus lead asked for a post-outage check.

**Independent Test**: in a drill boot with `/data` withheld, count the alerts received for that boot. Exactly one arrives, naming `/data`. After a normal boot, none arrives.

**Acceptance Scenarios**:

1. **Given** a boot without the data disk, **When** startup finishes, **Then** one alert reaches the existing operator-alerts phone channel within 10 minutes, naming `/data` and the disk-check log command.
2. **Given** a boot without the data disk, **When** held services fail and their own failure alerts would fire, **Then** those per-service alerts do not page separately for the same cause.
3. **Given** a healthy boot, **When** startup finishes, **Then** no `/data` alert is sent.

---

### User Story 4 - Safe install and removal by the operator (Priority: P2)

The system-level parts of this change are host changes that only Kent may make. Kent installs them with one script that previews its changes first. He can remove them with the same script, which returns the host to its previous state.

**Why this priority**: it is needed to deliver stories 1 and 2, but it carries no operator value of its own.

**Independent Test**: run the script in preview mode on office2 and confirm it lists every change without making any. Install, check the guards are present, uninstall, and check they are gone.

**Acceptance Scenarios**:

1. **Given** a checkout Kent owns, **When** he runs the installer in preview mode, **Then** it lists each change and changes nothing.
2. **Given** a checkout that another account can modify, **When** Kent runs the installer, **Then** it refuses before changing anything.
3. **Given** an installed guard, **When** Kent runs the uninstaller, **Then** the host returns to its pre-install state.

### Edge Cases

- **`/data` mounted late by hand.** Kent mounts `/data` after a failed boot without rebooting. The agent-account services then run normally at their next tick. The containers stay down until started or rebooted, and the recovery steps say so.
- **`/data` unmounted while running** (a manual `umount`). The containers stop with it. The write guard blocks writes to the bare folder. No boot alert is sent, because this is not a boot; it is a deliberate operator act.
- **Underlying folder state.** The bare folder must be empty when the guard is applied. The installer refuses if it contains anything, and says so; on office2 it was emptied on 2026-12-07.
- **Repeated boots without the disk.** Each boot sends its own single alert.
- **Emergency mode.** If a future `/data` failure drops the boot into emergency mode instead of multi-user, as a hard fstab dependency normally would, nothing runs, so nothing writes and nothing alerts. That boot path is out of scope here. The 2026-12-07 boot reached multi-user, which is the case this mission covers.
- **Scheduled services that have not ticked yet.** A daily or weekly service is not started during a short outage, so it cannot show as failed. The diagnostic command lists it as held anyway.
- **No alert topic configured.** The boot check reports locally in its own service status and does not crash. The existing alert-bus behaviour for a missing topic is unchanged.
- **The cleanup procedure.** The bind-mount cleanup used on 2026-12-07 must still work for an operator with the guard installed, or be documented as needing the guard lifted first.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Bare `/data` is write-protected | As the operator, I want every attempt to create a file or folder in the bare `/data` folder on the system disk to fail while the data disk is not mounted, whoever makes it, so that no data lands on the wrong disk. | High | Open | [build] | no |
| FR-002 | Containers held without `/data` | As the operator, I want the container runtime not to start while `/data` is not mounted, with its status naming the missing mount, so that Vikunja and transcription never run against the wrong disk. | High | Open | [build] | no |
| FR-003 | Agent services held without `/data` | As the operator, I want every agent-account service that reads or writes `/data` to refuse to start while `/data` is not mounted, with a failure reason naming `/data`, so that the failed-service listing points at one cause. | High | Open | [build] | no |
| FR-004 | Remote access and alert path not held | As the operator, I want SSH, Tailscale, the alert path, the boot check and services with no `/data` dependency to keep running without `/data`, so that I can be told and can diagnose remotely. | High | Open | [build] | yes — paired with FR-003 on the same drill boot: FR-003's held set and FR-004's running set are checked together |
| FR-005 | One boot alert when `/data` is missing | As the operator, I want exactly one phone alert per boot, sent through the existing operator-alerts channel, when `/data` is not mounted after startup, naming `/data` and the disk-check log command, so that I learn of the failure without anyone asking. | High | Open | [build] | no |
| FR-006 | No duplicate pages for the same cause | As the operator, I want the existing per-service failure alerts not to page separately when the failure was caused by `/data` being absent, so that one cause produces one page. | Medium | Open | [build] | no |
| FR-007 | Healthy boots unchanged | As the operator, I want a boot with `/data` mounted to start every service as today, with no `/data` alert and no new failed service, so that the guard costs nothing when things work. | High | Open | [ratchet] | yes — paired with FR-005 and FR-003: the same boot check and held units are exercised with `/data` present and absent |
| FR-008 | Operator installer with preview, refusal and uninstall | As the operator, I want one script that previews, installs and removes the system-level guards, and refuses an untrustworthy checkout or a non-empty bare folder, so that I can apply the Tier-0 parts safely. | High | Open | [build] | no |
| FR-009 | Agent-account changes delivered through the deploy pipeline | As the operator, I want the agent-account service changes and the boot check delivered by the standard deploy manifest, so that they are recorded, rebaselined and reversible. | Medium | Open | [build] | no |
| FR-010 | Recovery procedure documented | As the operator, I want a written procedure for a boot without `/data` (read the disk-check log, check the disk, mount, start the held services or reboot), so that recovery needs no investigation. | Medium | Open | [build] | no |
| FR-011 | Architecture records current | As the operator, I want the service inventory, audited surfaces and backup and recovery docs to describe the guards, the boot check and the `/data` dependency, so that the system's records match the host. | Medium | Open | [build] | no |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Alert latency | The boot alert reaches the operator-alerts channel within 10 minutes of the start of the agent account's user session after boot. | Reliability | High | Open |
| NFR-002 | Zero misplaced bytes | In a drill boot with `/data` withheld, 0 files and 0 folders exist under the bare `/data` folder afterwards. | Reliability | High | Open |
| NFR-003 | One page | In a drill with `/data` withheld, the operator-alerts channel receives exactly 1 `/data` page when delivery is confirmed on the first attempt, and 0 pages from held services' own failure alerts. A retry after an ambiguous delivery failure (sent, but not confirmed) may add duplicates, at most the bounded retry count. A missed alert is worse than a duplicate. | Usability | High | Open |
| NFR-004 | No healthy-boot cost | On a healthy boot, 0 additional failed units and 0 `/data` alerts, compared with the pre-change baseline. | Reliability | High | Open |
| NFR-005 | Test coverage | Every new or changed script has automated tests that fail before the change and pass after. Those tests run in the repository's standard test command. | Maintainability | Medium | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Tier-0 parts run by Kent only | Host-level changes (system service drop-ins, file attributes on the system disk) are generated as an operator script. No agent executes them. | Governance | High | Open |
| C-002 | `/data` stays a hard boot dependency | The `/data` entry in the filesystem table is not changed (no `nofail`, no options). | Technical | High | Open |
| C-003 | Existing alert channel, no new credential | Alerts use the existing felix-alert bus and its configured operator-alerts topic; no new credential or channel. | Security | High | Open |
| C-004 | Agent-account changes through the manifest pipeline | Agent-account service changes are deployed by a `deploys/queued/` manifest, not by hand. | Governance | High | Open |
| C-005 | Root-run content never installed from the agent checkout | The installer refuses to install root-run content from `/home/claude/kg-automation` or from any checkout another account can modify. | Security | High | Open |
| C-006 | Out of scope | Finding what stopped the disk check on 2026-12-07, the backup drive (#1181), the canary's `unknown` handling (#1182), and changing cron schedules are out of scope. | Scope | Medium | Open |
| C-007 | Felix gateway behaviour | The OpenClaw gateway is treated as a `/data`-dependent agent-account service unless planning shows it can safely run without `/data`. | Technical | Medium | Open |

### Key Entities

- **Bare `/data` folder**: the empty folder on the system disk that the data disk is mounted over. Visible only while the data disk is not mounted.
- **Held service**: a service that does not start because `/data` is not mounted, and whose status names that reason.
- **Boot check**: a small job that runs once per boot, decides whether `/data` is mounted, and sends the single alert if it is not.
- **Operator-alerts channel**: the existing phone notification channel used by the felix-alert bus.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a drill with the data disk withheld, nothing is created in the bare `/data` folder (0 files, 0 folders). — [build] · no-op passable: no
- **SC-002**: In the same drill, Kent receives exactly 1 alert naming `/data` within 10 minutes of startup. — [build] · no-op passable: no
- **SC-003**: In the same drill, one diagnostic command shows `/data` as the common cause and lists every `/data`-dependent service as held. Remote login still works. — [build] · no-op passable: no
- **SC-004**: On a normal boot after install, 0 new failed services and 0 `/data` alerts. — [ratchet] · no-op passable: yes — paired with SC-002/SC-003 on the same boot check
- **SC-005**: Kent installs and uninstalls the host-level guards with one script each way, and preview mode changes nothing. — [build] · no-op passable: no

## Assumptions

- The operator-alerts topic configuration already lives on the system disk, in the agent account's config. The alert bus's ledger is best-effort and never blocks delivery, so the alert can be sent without `/data`.
- Normal services on office2 start only after local filesystems are processed, so on a healthy boot `/data` is mounted before any agent-account service starts. Holding services adds no race on healthy boots. Planning verifies this.
- The drill does **not** reboot with `/data` withheld. Masking a hard-required mount risks emergency mode, which is a different failure (Codex post-plan finding 5). Kent runs a live drill instead: stop the dependents, unmount `/data`, check the guard and holds, run the boot check with its per-boot record ignored, then remount. Until then the drill-based success criteria are verified on fixtures.
- The per-service failure alerts (`*-onfailure`) can learn that `/data` is absent at the moment they fire, so they can stand down in favour of the boot alert.
