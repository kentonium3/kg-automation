# Mission Specification: Repo label scheme: priority, area, status and spec as separate axes

**Mission Branch**: `feat/repo-label-scheme`
**Created**: 2026-12-11
**Status**: Draft
**Input**: kentonium3/kg-automation#1201, with Kent's decisions of 2026-12-11 recorded on the issue and as Decision Moments.

## Intent Summary (confirmed by Kent, 2026-12-11)

This mission renames kg-automation's GitHub labels from combined
priority-and-kind labels (`P2-bug`, `P1-feature`, `P3-debt`, …) to separate
axes, and migrates every issue to them:

- **Priority:** plain `P0`, `P1`, `P2`, `P3`. Kind leaves the label: GitHub's
  native issue types (Task, Bug, Feature, Documentation, Research, RFC, Debt)
  already carry it.
- **Status:** slash style, `status/needs-triage`, `status/needs-decision`,
  `status/blocked`, `status/deferred`, `status/in-progress`.
- **Spec lifecycle:** `spec: brief|pending|ready` becomes
  `spec/brief|pending|ready`, still its own axis.
- **Area:** `area/*` unchanged.

**Primary actor:** Kent, setting and querying an issue's priority or state.
**Secondary actors:** the automations and agents that read or apply labels:
the spec-lifecycle and doc-audit workflows, the issue-queue automation, Felix
scripts that file issues, and agents following CLAUDE.md, CODEX.md and the
autopilot adapter.
**Trigger:** Kent raises an issue to P2 (as with #1073 on 2026-12-08) and has to
pick a kind-specific label because there is no plain `P2`.
**Outcome:** priority, kind, status and spec readiness are independent, so
each can be set or queried alone.
**Rule that must always hold:** no issue loses information in the migration.
Every issue that had a priority keeps the same priority, and every issue that
had a status or spec label keeps its mapped equivalent.

This is a bulk edit: the same label-name strings change across workflows,
scripts, templates, configuration and documents. Per-category rules, including
which historical mentions are left alone, are captured in `occurrence_map.yaml`
during planning.

### Approved label mapping (Decision Moment 01M9K4SJGFYETFQZRR7CCRH6K6)

| Old label(s) | New label(s) |
|---|---|
| `P0-bug`, `P0-infra` | `P0` |
| `P1-bug`, `P1-feature`, `P1-infra`, `P1-debt`, `P1-rfc` | `P1` |
| `P2-bug`, `P2-feature`, `P2-infra`, `P2-debt`, `P2-rfc` | `P2` |
| `P3-bug`, `P3-debt`, `P3 - feature` | `P3` |
| `P3-candidate` | `status/needs-triage` (no priority) |
| `status:blocked` | `status/blocked` |
| `status:in-progress` | `status/in-progress` |
| `status:judgment-required` | `status/needs-decision` |
| `status:triage` | `status/needs-triage` |
| (new) | `status/deferred` |
| `spec: brief`, `spec: pending`, `spec: ready` | `spec/brief`, `spec/pending`, `spec/ready` |
| `won't fix` | `wontfix` |
| `area/*`, `duplicate`, `audit-*`, `doc-audit`, `ci-failing`, `upstream-*`, `spec-kitty` | unchanged |

**Kind backfill:** an issue with no native issue type gets one from its old
label (bug → Bug, feature → Feature, infra → Task, debt → Debt, rfc → RFC). An
existing issue type is never overwritten.

**Bug folded in:** `scripts/escalation/hard_fail.py` applies `area/escalation`,
a label that has never existed. It applies `area/task-intel` instead.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Set and query priority on its own (Priority: P1)

Kent raises an issue to P2 by applying `P2`, whatever its kind. He lists all P2
issues with one label query.

**Why this priority**: this is the defect #1201 was filed for.

**Independent Test**: on a migrated repository, apply `P2` to a Feature-type
issue and a Bug-type issue, then list issues labelled `P2`. Both appear, and
neither needed a kind-specific label.

**Acceptance Scenarios**:

1. **Given** an issue of any type, **When** Kent applies `P2`, **Then** the
   issue has priority P2 and no kind-bearing priority label exists to choose
   from.
2. **Given** the migrated repository, **When** Kent lists issues labelled
   `P1`, **Then** every issue that had any `P1-*` label before the migration
   is listed, open and closed.

---

### User Story 2 - Every existing issue is migrated without loss (Priority: P1)

A one-off migration moves every open and closed issue from old labels to new
ones, then deletes the old labels. It runs as a dry run first.

**Why this priority**: deleting a label strips it from every issue, so the
migration must be complete before any deletion.

**Independent Test**: run the dry run, compare its planned changes with a
snapshot of current labels, run it live, then compare before and after
snapshots per issue.

**Acceptance Scenarios**:

1. **Given** the current repository, **When** the migration runs in dry-run
   mode, **Then** it lists every planned label change and issue-type backfill
   per issue and makes no change to GitHub.
2. **Given** a completed live migration, **When** it is run again, **Then** it
   reports nothing to do and makes no change.
3. **Given** an issue that had `P2-bug` and no issue type, **When** the
   migration completes, **Then** it has `P2`, type Bug, and no `P2-bug`.
4. **Given** an issue that had `P3-candidate`, **When** the migration
   completes, **Then** it has `status/needs-triage` and no priority label.

---

### User Story 3 - Automations keep working on the new labels (Priority: P1)

The spec-lifecycle workflow, the roadmap Priority field sync, the issue-queue
automation, the doc-audit pipeline and Felix's issue-filing scripts all read or
apply the new labels.

**Why this priority**: an automation that keys on a deleted label fails
silently.

**Independent Test**: apply `P1` to a Feature-type issue at `spec/brief`; it
moves to `spec/pending`. Apply `spec/ready`; the other spec labels are
removed. Each Felix issue-filing path, exercised in tests, applies only labels
in the new scheme.

**Acceptance Scenarios**:

1. **Given** a Feature or Task issue with `spec/brief`, **When** `P1` or `P2`
   is applied, **Then** `spec/pending` is added and `spec/brief` removed.
2. **Given** a Bug, Debt or RFC issue, **When** `P1` or `P2` is applied,
   **Then** no spec label is added (today's skip for bugs, debt and RFCs,
   expressed through issue type).
3. **Given** an issue, **When** `P0`, `P1`, `P2` or `P3` is applied or
   removed, **Then** the Felix Roadmap Priority field shows the issue's
   priority.
4. **Given** the migration is applying labels in bulk, **When** label events
   fire, **Then** no closed issue gains a spec label and the run does not add
   spec labels the old scheme would not have.

---

### User Story 4 - Agents and docs teach the new scheme (Priority: P2)

CLAUDE.md, CODEX.md, the autopilot adapter, the issue templates and the live
runbooks name the new labels. One reference document states the whole
taxonomy. Historical records keep the names they were written with.

**Why this priority**: agents follow these documents literally; a stale
`--label P1-feature` query returns nothing.

**Independent Test**: a repository check scans live documents and code for
retired label names and fails on any hit outside the historical allowlist.

**Acceptance Scenarios**:

1. **Given** the merged mission, **When** the check runs, **Then** it reports
   no retired label name in a live file.
2. **Given** a live file that names a retired label, **When** the check runs,
   **Then** it fails and names the file and label (positive control on the same
   check).

### Edge Cases

- **Two priorities on one issue** (for example `P2-bug` and `P3-candidate`):
  the issue gets both mapped labels (`P2` and `status/needs-triage`). Two
  different priority labels on one issue are reported in the dry run, not
  silently merged.
- **Issue type already set but disagreeing with the old label's kind** (for
  example type Feature with `P2-bug`): the type is kept; the disagreement is
  listed in the dry run.
- **Old label with no issues**: created mapping still holds; the old label is
  deleted.
- **Interrupted migration**: a rerun completes the remaining issues without
  duplicating anything (idempotent).
- **Bulk label events**: applying ~1,400 labels fires the spec-lifecycle
  workflow per event. The migration must not cause spec labels to be added to
  closed issues, or flood the run queue. Handled in planning.
- **Pull requests**: labels on pull requests are migrated by the same mapping.
- **Rate limits**: the migration respects GitHub's API limits and resumes
  after a limit without loss.
- **New issues filed during the migration window**: they may carry old labels
  from a stale template or script; the rerun picks them up.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | New label set exists | As Kent, I want the labels `P0`–`P3`, the five `status/*` labels, the three `spec/*` labels and `wontfix` to exist with descriptions so that each axis can be applied alone. | High | Open | [build] | no — the live label list is checked for each name; none exists today |
| FR-002 | Migration dry run | As Kent, I want a dry run that lists every planned label change and type backfill per issue, and changes nothing, so that I can check the plan before it runs. | High | Open | [build] | no — run against a fixture repository; the output must list the fixture's planned changes and the fixture must be unchanged |
| FR-003 | Lossless migration | As Kent, I want every open and closed issue and pull request carrying an old label to carry its mapped new label(s) so that no priority, status or spec state is lost. | High | Open | [build] | no — before/after snapshots compared per issue; a no-op leaves old labels and fails |
| FR-004 | Kind backfill | As Kent, I want issues with no issue type to get one from their old label, and existing types never overwritten, so that kind stays queryable. | Medium | Open | [build] | no — paired fixtures: one untyped issue (gets a type) and one typed issue (unchanged) |
| FR-005 | Idempotent rerun | As Kent, I want a rerun after a complete migration to change nothing so that an interrupted run can be finished safely. | High | Open | [build] | no — second run on the migrated fixture must report zero changes while the first reported non-zero |
| FR-006 | Old labels deleted last | As Kent, I want old labels deleted only after a verification pass shows no issue still depends on them so that deletion cannot strip unmigrated issues. | High | Open | [build] | no — deletion refused on a fixture with one unmigrated issue, allowed once it is migrated |
| FR-007 | Spec promotion on plain priority | As Kent, I want `P1`/`P2` on a Feature or Task issue at `spec/brief` (or with no spec label) to add `spec/pending` and remove `spec/brief`, and Bug, Debt and RFC issues skipped, so that the spec gate works as today. | High | Open | [build] | no — today's workflow keys on `P1-feature` etc.; checked by applying `P1` to typed test issues |
| FR-008 | Spec-ready cleanup | As Kent, I want `spec/ready` to remove `spec/pending` and `spec/brief` so that an issue has one spec state. | Medium | Open | [build] | no — today's cleanup keys on `spec: ready` |
| FR-009 | Roadmap priority sync | As Kent, I want the Felix Roadmap Priority field to follow `P0`–`P3` so that the board stays correct. | Medium | Open | [build] | no — today's sync matches `P1-` prefixes, which no longer exist |
| FR-010 | Issue-queue automation config | As Kent, I want the issue-queue automation to know the new labels and never re-create old ones so that its sweeps do not undo the migration. | High | Open | [build] | no — its label configuration is checked against the new set |
| FR-011 | Felix issue filers use new labels | As Kent, I want every Felix script that files or labels issues (credential health check, escalation hard-fail, doc-audit pipeline, weekly doc audit, inbox quality) to apply only labels in the new scheme, with `area/escalation` replaced by `area/task-intel`, so that automated issues are labelled correctly. | High | Open | [build] | no — each filer's tests assert the labels it sends; today they send retired or nonexistent names |
| FR-012 | Templates use new labels | As Kent, I want the issue templates to apply the new labels so that new issues start in the new scheme. | Medium | Open | [build] | no — template front matter checked for retired names |
| FR-013 | Live docs and agent instructions updated | As an agent, I want CLAUDE.md, CODEX.md, the autopilot adapter and the live runbooks and design docs to name the new labels so that label queries I run return results. | High | Open | [build] | no — covered by FR-014's check with its positive control |
| FR-014 | Retired-label guard | As Kent, I want a repository check that fails when a live file names a retired label, with historical files allowlisted, so that old names do not creep back. | High | Open | [build] | no — positive control: a fixture file naming a retired label must fail the check |
| FR-015 | Taxonomy reference | As Kent, I want one reference document describing every label axis, its values and meaning, and how kind maps to issue types so that the scheme is self-documenting. | Medium | Open | [build] | no — the document must exist and list every label in FR-001 |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | No priority lost | The count of issues (open and closed) carrying each priority after migration equals the count carrying the corresponding old priority labels before it: 0 differences per priority. | Reliability | High | Open |
| NFR-002 | Change log | Every live label or type change the migration makes is written to a change log (issue, old, new, time), 100% of changes, sufficient to reverse the migration. | Reliability | High | Open |
| NFR-003 | Within API limits | The live migration completes without a failed request left unretried, and pauses and resumes when GitHub reports a rate limit (0 lost changes). | Reliability | Medium | Open |
| NFR-004 | No closed-issue spec churn | 0 closed issues gain a spec label as a side effect of the migration. | Reliability | High | Open |
| NFR-005 | Guard speed | The retired-label check runs in under 10 seconds on the full repository. | Performance | Low | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Dry run first | The live migration runs only after Kent has seen the dry-run output for the real repository. | Process | High | Open |
| C-002 | History preserved | Historical records (closed-mission artifacts under `kitty-specs/`, diagnostics journals, decision logs, research findings, baselines and archived docs) keep the label names they were written with; the occurrence map lists them. | Business | High | Open |
| C-003 | `.github/` edits approved | Edits to `.github/workflows/spec-lifecycle.yml`, `.github/workflows/doc-audit-weekly.yml`, `.github/issue-queue.json` and `.github/ISSUE_TEMPLATE/*` are approved by Kent for this mission (Decision Moment 01M9K4S7CRCNYKJS917YYHQA1N) and go through review and a PR. | Process | High | Open |
| C-004 | This repository only | Only kentonium3/kg-automation is migrated. local-agent-bus, vikunja-harness and other repositories are out of scope. | Business | High | Open |
| C-005 | Issue types not renamed | The native issue type set (Task, Bug, Feature, Documentation, Research, RFC, Debt) is used as it is; no type is added or renamed. | Technical | Medium | Open |
| C-006 | Workflow and deploy order | The new labels exist and the updated workflows, scripts and templates are on `main` before the live migration deletes any old label. | Process | High | Open |
| C-007 | No secrets | The migration uses Kent's existing authenticated GitHub CLI session; no token is written to a file, log or the change log. | Security | High | Open |

### Key Entities

- **Label**: a name, description and colour on the repository. Belongs to one
  axis: priority, status, spec, area, closure or tracking.
- **Issue type**: GitHub's native kind field on an issue (Task, Bug, Feature,
  Documentation, Research, RFC, Debt).
- **Label mapping**: the approved old-to-new table above; the single input to
  the migration and to the retired-label guard.
- **Change log**: the record of every change the live migration made.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Kent can set an issue's priority with one label and list all
  issues of one priority with one query — [build] · no-op passable: no
- **SC-002**: After migration, 0 issues or pull requests carry a retired label,
  and the retired labels no longer exist — [build] · no-op passable: no
- **SC-003**: For every priority, the number of issues carrying it after
  migration equals the number carrying its old labels before (0 differences) —
  [build] · no-op passable: no
- **SC-004**: 0 live files name a retired label, enforced by a check that
  fails on a planted example — [build] · no-op passable: no
- **SC-005**: The spec-readiness gate behaves as before: a Feature issue raised
  to P1 moves to `spec/pending` within one workflow run — [build] · no-op
  passable: no

## Assumptions

- Kent's `gh` session has permission to edit labels, issues and issue types on
  the repository (he owns it).
- The Felix Roadmap project's Priority field options stay as they are; `P0`
  maps to the field's existing value for P0 if one exists, otherwise to its
  highest option. Settled in planning.
- The doc-audit pipeline is suspended, but its code is updated so that it is
  correct when unsuspended.
- About 1,250 issues and pull requests carry at least one label to migrate
  (147 open issues; label counts measured 2026-12-11).

## Addendum 2026-12-11 (Codex post-plan review; plan.md rulings 9–22)

These refine how the requirements are met; the approved mapping and Kent's decisions are unchanged.
- The Issue queue administration workflow is paused with Spec Lifecycle Labels for the migration window (extends Decision 01M9K570ZBXZMQJM4D4WRYBPYV to a second workflow for the same reason).
- One-to-one labels (status, spec, `wontfix`) are renamed in place; priority and triage labels migrate per item. FR-003's losslessness is checked per item against the reviewed plan, not only by counts (NFR-001 counts stay as a summary).
- `apply` executes the plan Kent reviewed (C-001), skipping and reporting any item that changed since.
- FR-006 deletion requires a passing per-item verification record.
- FR-007 gains a reconcile job, because a type set by the issue queue does not trigger the workflow. The issue queue's type list gains `Task`.
