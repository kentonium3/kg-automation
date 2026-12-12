# Mission Specification: Spec-kitty bug reporting as a user: copy runbooks into kg-automation

**Mission Branch**: `feat/speckitty-user-reporting-runbooks`
**Created**: 2026-12-11
**Status**: Draft
**Input**: kentonium3/kg-automation#1216 (issue body is the brief), plus Kent's in-session rulings of 2026-12-11.

## Intent Summary (confirmed by Kent, 2026-12-11)

Spec Kitty the company has ceased operations. The open-source spec-kitty project continues, and Kent
now reports spec-kitty bugs **as an outside user**. The procedure agents follow when they report a
spec-kitty bug, and when they upgrade or identify a spec-kitty build, lives in the company QA repo
`spec-kitty/spec-kitty-qa` and is written for a company QA team member (`from:qa` labelling, team
triage permissions, the team queue, QA-pipeline links).

This mission **copies** those documents into kg-automation, rewrites the **copies** for an outside
user, and repoints the live rules and docs at the kg-automation copies. The spec-kitty-qa originals
stay exactly as they are: they belong to spec-kitty and remain available to anyone who picks them up
(Kent, 2026-12-11).

- **Primary actor:** an agent (or Kent) in any of Kent's repos who hits a spec-kitty defect or must
  upgrade / identify a spec-kitty build.
- **Trigger:** a spec-kitty workflow fault, a suspected spec-kitty bug, or a spec-kitty upgrade.
- **Desired outcome:** the agent follows a kg-automation procedure written for a user, with no
  company-QA requirements, and every rule that points at the procedure points at kg-automation.
- **Invariant:** nothing in spec-kitty-qa is modified.
- **Canonical terms:** "spec-kitty-qa original" (the source, untouched) vs "kg-automation copy" (the
  new canonical procedure). "Copy", never "move".

Discovery decision `01M9M105CE5FZC65E8G0BF2GVZ` records the confirmation, including three defaults
Kent accepted: copy the `spec-kitty-implementations.md` companion, include the registry row that
exists only on an unpushed local spec-kitty-qa branch (spec-kitty/spec-kitty#7993), and leave
historical mentions of spec-kitty-qa and the autonomous-run guard untouched.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Report a spec-kitty bug as a user (Priority: P1)

An agent hits unexpected spec-kitty behaviour in kg-automation. The standing rules send it to the
kg-automation bug-reporting runbook and fault protocol. It checks the kg-automation registry for a
known workaround, deduplicates against open and closed upstream issues, and files (or comments) as
an outside user, applying only labels an outside contributor can set.

**Why this priority**: This is the procedure Kent uses most and the one most wrong today: following
it applies company-QA labels and assumes team permissions that no longer apply.

**Independent Test**: Read the standing rules' issue-reporting section, follow every pointer, and
confirm each lands on a kg-automation file whose steps contain no company-QA requirement.

**Acceptance Scenarios**:

1. **Given** the standing rules, **When** an agent follows the issue-reporting pointer, **Then** it
   reaches `docs/runbooks/spec-kitty-bug-reporting.md` in kg-automation, not spec-kitty-qa.
2. **Given** the kg-automation runbook, **When** an agent reaches the filing step, **Then** the
   instructions name only labels/types measured as settable by an outside contributor, and do not
   require `from:qa`, `status:triage` or `qa:failed`.
3. **Given** a symptom already in the registry, **When** the agent checks the kg-automation registry,
   **Then** it finds the row and its workaround, identical in substance to the spec-kitty-qa row.

---

### User Story 2 - Upgrade or identify a spec-kitty build (Priority: P2)

An agent must upgrade spec-kitty or state which build is installed. The standing rules send it to
the kg-automation upgrade runbook and its implementations companion, which keep the
provenance-not-version rule intact.

**Why this priority**: The build-identification rule is high-stakes and cited from the standing
rules; it must not dangle into a company repo.

**Independent Test**: Follow the build-identification pointer in the standing rules and the
per-repo upgrade runbook; both resolve to kg-automation copies whose internal links all resolve.

**Acceptance Scenarios**:

1. **Given** the standing rules' build-identification section, **When** followed, **Then** it lands
   on `docs/runbooks/spec-kitty-upgrade.md` in kg-automation.
2. **Given** any relative link inside the copied documents, **When** the repo link checker runs,
   **Then** it resolves inside kg-automation.

---

### User Story 3 - Originals stay available (Priority: P3)

Someone later picks up spec-kitty-qa. They find every original document exactly as it was.

**Independent Test**: `git status` and the remote branch list of spec-kitty-qa are unchanged by the
mission; no PR, commit or push to spec-kitty-qa exists.

**Acceptance Scenarios**:

1. **Given** the mission is complete, **When** spec-kitty-qa is inspected, **Then** it has no new
   commits, branches, PRs or working-tree changes attributable to this mission.

### Edge Cases

- A copied document links to a spec-kitty-qa document that is **not** copied (e.g. `cli-qa.md`,
  `qa-verdict-writer.md`): the link is removed or rewritten, never left dangling.
- A copied passage is **history** that mentions company-QA practice (e.g. why a rule exists): it may
  stay if explicitly marked as history, not as a current requirement.
- The registry gains rows in spec-kitty-qa after the copy: out of scope; the copy records its source
  commit so drift is visible.
- An outside contributor turns out to be able to set **no** labels: the runbook says so and files
  with type/labels omitted.
- A kg-automation file mentions spec-kitty-qa as a fact about the past (QA pipeline decommission,
  architecture inventory, handoffs): left untouched.

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Copy the six source documents | As Kent, I want the bug-reporting runbook, the fault protocol, the upgrade runbook, the two templates and the issue registry copied from spec-kitty-qa `origin/main` into kg-automation so that the procedure lives with the repo that uses it. | High | Open | [build] | no — none of the six exists as a full procedure in kg-automation today (two are pointer stubs) |
| FR-002 | Copy the implementations companion | As Kent, I want `spec-kitty-implementations.md` copied too so that the links to it from the runbooks and templates resolve. | High | Open | [build] | no — the file does not exist in kg-automation today |
| FR-003 | Rewrite the copies for an outside user | As Kent, I want the copies stripped of `from:qa`, `status:triage`, `qa:failed`, the QA-team priority/milestone permissions, the team-queue framing and the QA-pipeline links so that following them does not assume a company role. | High | Open | [build] | no — the spec-kitty-qa text contains every one of these terms |
| FR-004 | Keep the user-applicable rules | As Kent, I want investigate-before-filing, open+closed dedup, the closed-match rule, no maintainer @mentions, attribution and the provenance-not-version rule preserved so that report quality does not regress. | High | Open | [ratchet] | yes — paired with FR-003 on the same copies: a check that the copies still contain each of these rules |
| FR-005 | Measure outside-contributor label rights | As Kent, I want the runbook to state which labels and issue types an outside contributor can set on spec-kitty/spec-kitty, measured not assumed, so that filing instructions are executable. | High | Open | [build] | no — the current text states team permissions, not a measured user result |
| FR-006 | Replace the kg-automation pointer stubs | As Kent, I want the two kg-automation retired-pointer runbooks to become the canonical procedure, and the three `docs/diagnostics/` templates reduced to one current copy, so that there is a single source. | High | Open | [build] | no — the stubs currently say "retired, go to spec-kitty-qa" |
| FR-007 | Carry over every registry row | As Kent, I want every registry row (including the unpushed spec-kitty/spec-kitty#7993 row) brought across with its workaround so that known workarounds are not lost. | High | Open | [build] | no — row count in the kg-automation copy must equal origin/main's plus the #7993 row |
| FR-008 | Repoint live references | As Kent, I want `.agents/rules/cross-repo-standing-rules.md`, `.github/ISSUE_TEMPLATE/config.yml`, `docs/INDEX.md`, `docs/runbooks/spec-kitty-per-repo-upgrade.md` and `docs/diagnostics/spec-kitty-workflow-journal.md` pointed at the kg-automation copies so that no rule sends an agent to spec-kitty-qa. | High | Open | [build] | no — each file names a spec-kitty-qa procedure path today |
| FR-009 | Hand off the out-of-repo pointers | As Kent, I want the global `~/.claude/CLAUDE.md` wording handed to the agent-bus lead as a cross-machine rollout, and my agent memory files updated after merge, so that pointers outside the repo follow. | Medium | Open | [build] | no — the global CLAUDE.md names spec-kitty-qa runbook paths today |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Link integrity | 0 broken relative links in the copied and edited files under the repo's pytest link gate and Docs CI. | Reliability | High | Open |
| NFR-002 | Registry completeness | Registry row count in the kg-automation copy = rows on spec-kitty-qa `origin/main` at the recorded source commit + 1 (#7993); 0 rows lose their workaround text. | Reliability | High | Open |
| NFR-003 | No residual QA requirements | 0 occurrences of `from:qa`, `status:triage` or `qa:failed` stated as a current requirement in the copies (history-marked mentions allowed). | Quality | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | spec-kitty-qa untouched | No commit, branch, push, PR or working-tree edit in spec-kitty-qa. Its originals are spec-kitty's and stay in place. | Business | High | Open |
| C-002 | Historical mentions untouched | Files that mention spec-kitty-qa only as history are not edited: the QA-pipeline decommission scripts and runbook, architecture inventory docs/data, `docs/handoff/`, the office4 work-hat runbook, the link checker's provenance note, `deploys/applied/`, and `.agents/autonomous-run-guard/` (its `OURS` constant is behaviour but is wired only in the work-hat settings being shut down). | Technical | High | Open |
| C-003 | Provenance recorded | Each copy records its source repo, source commit and copy date. | Technical | Medium | Open |
| C-004 | Out-of-repo edits by their owners | The global CLAUDE.md is changed only through the agent-bus lead (cross-machine rollout); this mission produces the handoff, not the edit. | Business | Medium | Open |

### Key Entities

- **Source document**: a file in spec-kitty-qa `origin/main` (or, for #7993, the unpushed local branch) that is copied. Never modified.
- **kg-automation copy**: the rewritten canonical document in kg-automation, carrying a provenance note.
- **Live reference**: a kg-automation rule or doc that instructs an agent to use the procedure; must point at a kg-automation copy.
- **Historical mention**: a kg-automation file that names spec-kitty-qa as a fact about the past; left as is.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A search of the live rules and docs (everything except the C-002 historical set and `kitty-specs/`) finds 0 procedure pointers into spec-kitty-qa. — [build] · no-op passable: no
- **SC-002**: A search of the kg-automation copies finds 0 company-QA requirements (`from:qa`, `status:triage`, `qa:failed`, team triage permissions) stated as current. — [build] · no-op passable: no
- **SC-003**: Docs CI and the pytest link gate pass on the feature branch. — [ratchet] · no-op passable: yes — paired with SC-001/SC-002 on the same branch
- **SC-004**: spec-kitty-qa shows no change attributable to the mission. — [ratchet] · no-op passable: yes — paired with FR-001's positive check that the copies exist

## Assumptions

- spec-kitty-qa `origin/main` at copy time is the source of truth for all documents except the
  #7993 registry row, which exists only on Kent's local branch `registry/upgrade-dryrun-plan-count`
  (commit `68bad769`).
- Outside-contributor label rights on spec-kitty/spec-kitty can be measured read-only (repository
  permission and label metadata) without filing a test issue.
- The autonomous-run guard is not wired in any personal-account settings, so leaving its `OURS`
  constant unchanged has no effect on current filing.
