---
tags: [issue-queue, automation]
---
# Mission Specification: Shared issue queue administration

**Mission Branch**: `kitty/mission-issue-queue-agents-01M8PTDD`  
**Created**: 2026-11-30  
**Status**: Approved brief; specification ready for planning  
**Input**: Implement the approved two-agent administrative queue plan in an isolated clone, using Anthropic, with one private repository pilot before wider enrollment. Tracking issue: #1158.

## User Scenarios & Testing

### User Story 1 — Classify submitted issues (Priority: P1)
An operator wants agent-filed and human-filed reports to receive the repository's native issue type and applicable nonpriority labels without manually cleaning each submission.

**Independent Test**: Run the production entry point on a sanitized real-shaped unlabeled report, apply the validated decision through a recording API, and read back its type, labels and concise rationale.

**Acceptance Scenarios**:
1. Given an unclassified report and enrolled taxonomy, when classification succeeds, then assign a native type, reconcile managed labels, remove only the configured needs-triage label and record why.
2. Given ambiguous evidence, when classification cannot justify a type, then abstain and retain triage with one concise explanation.
3. Given replayed input, when the classifier runs again, then preserve unrelated labels and avoid duplicate comments or writes.

### User Story 2 — Maintain priorities and duplicate links (Priority: P1)
An operator wants new issues prioritized using each repository's rubric, with duplicates linked and human decisions respected.

**Independent Test**: Exercise the CLI on reports with missing, agent-owned and human-owned priorities; observe appropriate changes and links.

**Acceptance Scenarios**:
1. Given a missing priority, when sufficient impact evidence exists, then assign exactly one allowed priority with rationale.
2. Given a human-set priority or a human edit after an agent decision, when automated review runs, then retain the human choice.
3. Given a likely duplicate, when evidence supports the relationship, then link the canonical report and explain the overlap without closing either issue; a recurrence after a fixed report is considered separately.

### User Story 3 — Group symptoms (Priority: P2)
An operator wants related symptoms discoverable under a neutral parent without asserting common root cause.

**Independent Test**: Run grouping on sanitized existing-parent and new-parent cases; verify native subissues and preserved ownership.

**Acceptance Scenarios**:
1. Given at least three clearly similar open reports, when grouping finds an existing suitable parent, then reuse it.
2. Given no suitable parent, when clear similarity meets the configured threshold, then create one neutral tracking parent and link the reports.
3. Given a child already owned by another parent, when a group is formed, then cross-reference instead of reparenting.

### Edge Cases
Untrusted issue text contains instructions; partial API writes; issue edited after inference; missing issue types; deleted labels; truncated comments or incomplete pagination; rate limits; invalid or oversized model JSON; forged bot markers; self-links, cycles and repeated group suggestions; closed reports representing regressions; concurrent runs; workflow retries; missing federation configuration; no eligible work.

## Requirements

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Repository enrollment | As an operator, I want validated repository-specific taxonomy, priority rubric, ownership rules and limits so that a universal runtime respects each repository. | High | Open | [build] | no |
| FR-002 | Classification | As an operator, I want native types and managed nonpriority labels reconciled, with triage removed only after successful classification and unrelated state preserved. | High | Open | [build] | no |
| FR-003 | Priority ownership | As an operator, I want priorities assigned using the repository rubric while preserving existing human priorities and subsequent overrides; ambiguous cases abstain. | High | Open | [build] | no |
| FR-004 | Duplicate discovery | As an operator, I want evidence-backed same-repository duplicate links with regression awareness and no automatic closure. | High | Open | [build] | no |
| FR-005 | Symptom grouping | As an operator, I want existing parents reused or a neutral parent created for at least three similar open reports, with native subissues and no reparenting or root cause claims. | Medium | Open | [build] | no |
| FR-006 | Concise explanations | As a maintainer, I want short agent-owned rationale comments updated in place, authenticated by author and marker, with no repeated no-op comments. | High | Open | [build] | no |
| FR-007 | Automated execution | As an operator, I want opened and meaningful edited issues processed by an explicit classifier-to-organizer chain, daily catchup, weekly grouping and manual preview/apply. | High | Open | [build] | no |
| FR-008 | Deterministic authority | As an operator, I want model decisions validated against live repository state before a bounded writer applies allowed operations, rejecting stale or malformed plans and recovering partial writes safely. | High | Open | [build] | no |
| FR-009 | Pilot containment | As an operator, I want private pilot configuration and data retained privately, inherited workflows contained before activation, representative preview followed by bounded live application and independent readback. | High | Open | [build] | no |
| FR-010 | Operational documentation | As an operator, I want discovery links, architecture data and narrative, credential boundaries, enrollment, pause, rollback and failure handling documented together, with INDEX and roadmap assessed. | High | Open | [build] | no |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | Bounded execution | Each hosted run has a timeout of at most 15 minutes, configured maximum issues, model calls, input characters and output tokens; empty eligible queues make zero inference calls. | Cost | High | Open |
| NFR-002 | Safe output | No provider secret, raw private issue body or raw private model response appears in public source, fixtures, comments in other repositories or workflow logs. Logs expose counts, issue IDs, outcomes and usage only. | Security | High | Open |
| NFR-003 | Replay safety | Repeating an unchanged successful run creates zero additional parent issues or rationale comments and makes no unnecessary metadata writes. | Reliability | High | Open |
| NFR-004 | Observable operation | Every run reports processed, changed, abstained and failed counts plus model usage; any API, schema or inference failure results in a non-success workflow outcome. | Operations | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Scope | No code execution from issue text, root cause research, repair, automatic issue closure, cross-repository migration, assignment or implementation dispatch. | Authority | High | Open |
| C-002 | Credential separation | Anthropic receives bounded issue evidence as data; it has no repository write tools. Deterministic code alone receives scoped write authority. No subscription tokens extracted. | Security | High | Open |
| C-003 | Isolated delivery | Shared changes originate in the separate clone and land via codex/issue-queue-agents PR; only one explicitly enrolled private pilot is activated initially. | Delivery | High | Open |
| C-004 | Runtime boundary | This is GitHub-hosted repository administration, authorized by the user, rather than an office2 service. Record a narrow charter amendment for authenticated hosted actor traceability and document its hosted runtime boundary; no host or Office2 deployment changes. | Governance | High | Open |
| C-005 | Trusted artifacts | Pin shared workflow and actions to immutable revisions; load caller configuration from trusted default-branch content, never a pull request checkout or issue-supplied ref. | Security | High | Open |

### Key Entities
- **Repository policy**: enrolled repository identity, native types, managed labels, priority rubric, triage label, protected state and processing limits.
- **Issue snapshot**: title, body, complete bounded comments, state, metadata, author, relationships and freshness fingerprint.
- **Decision**: classifier or organizer outcome, evidence, proposed bounded changes, abstention and usage.
- **Agent receipt**: authenticated bot comment recording managed state and rationale; supports human override detection and replay.
- **Symptom parent**: neutral tracking issue, member set and existing relationships; never a root cause assertion.

## Success Criteria

- **SC-001**: Production-path tests demonstrate successful type/label/priority changes and same-fixture refusals for stale state, untrusted values and protected human choices. — [build] · no-op passable: no
- **SC-002**: Representative duplicate, regression, existing-parent, new-parent and already-parented cases pass production-path tests, and identical replay adds no comments or parents. — [build] · no-op passable: no
- **SC-003**: A bounded private pilot preview is recorded privately, followed by live mutation and independent readback on at least one suitable issue; missing inference credentials are explicitly reported rather than claiming activation. — [build] · no-op passable: no
- **SC-004**: Hosted manual execution and event/schedule wiring are verified, inherited workflows remain disabled, and operator pause/rollback instructions are exercised without broader rollout. — [build] · no-op passable: no
- **SC-005**: Shared implementation tests, document validation, required independent reviews and repository CI pass before the feature reaches main. — [build] · no-op passable: no

## REASONS

**Reason**: Routine administrative queue work is consuming maintainer attention and agent submissions omit metadata.
**Environment**: Multiple repositories with different taxonomies; public reusable source and one private pilot; GitHub Actions initially disabled in the pilot.
**Assumptions**: Native types are enabled; restricted Anthropic identity federation must be configured before hosted inference. Existing priority values represent human intent until proven agent-owned.
**Outcomes**: Consistent metadata, traceable reasoning and discoverable symptom relationships with bounded authority.
**Non-goals**: Structural diagnosis, fixes, closures and broad enrollment.
**Scope authorization**: User explicitly approved the two-agent plan, isolated clone, tracking issue, feature PR and Anthropic provider in this conversation.
