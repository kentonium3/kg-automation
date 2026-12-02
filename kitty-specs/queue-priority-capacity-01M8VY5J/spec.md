# Mission Specification: Preserve existing priority catalogs during queue enrollment

**Mission Branch**: kitty/mission-queue-priority-capacity-01M8VY5J  
**Created**: 2026-12-02  
**Status**: Confirmed  
**Input**: "Get agent-bus, kg-automation and rrule-go operating. Keep grouping manual and preserve existing label schemes."

## Intent Summary

The operator is enrolling existing repository queues in the shared administrative
agents. One current priority catalog contains sixteen distinct names; the trusted
policy validator rejects it solely because its current maximum is ten. Accept the
catalog without dropping names or changing their meanings, with a bounded maximum
of twenty. Preserve every other validation rule. This is the sole implementation
scope; publication, enrollment, inference and live queue canaries remain parent-owned.

The operator explicitly authorized minimizing discovery and stopping only for
Anthropic settings. This records the already-confirmed actor, trigger, success
outcome and limits; no additional product decision is inferred.

## User Scenarios & Testing

### User Story 1 — Preserve the existing priority scheme (Priority: P1)

As the operator, I can enroll the existing sixteen-label priority catalog without
renaming labels, omitting human priority choices, or changing their descriptions.

**Independent Test**: Submit a valid policy containing the actual sixteen names
and descriptions to the production policy validator. The accepted mapping equals
the input mapping and the input remains unchanged.

**Acceptance Scenarios**:

1. Given the actual sixteen-label catalog, validation succeeds without altering it.
2. Given the same valid fixture extended to twenty priority labels, validation succeeds.
3. Given that fixture extended to twenty-one, validation refuses it.
4. Given the sixteen-label fixture with a malformed description, validation refuses it.

### Edge Cases

- Twenty is inclusive; twenty-one remains an explicit refusal.
- Increasing cardinality does not exempt names, descriptions, catalog membership or
  managed-label disjointness from their existing validation rules.

## Requirements

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | Preserve the current catalog | As an operator, I can validate the actual sixteen-label priority mapping unchanged. | High | Open | [build] | no |
| FR-002 | Keep bounded validation | As an operator, I can validate twenty well-formed priority labels while twenty-one or malformed descriptions are refused on the same fixture. | High | Open | [build] | no |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Narrow runtime change | Change only the priority-label cardinality maximum from ten to twenty; all other runtime and policy contracts remain unchanged. | Scope | High | Confirmed |
| C-002 | No operational writes | This mission performs no GitHub issue/label writes, inference, credential changes, workflow activation or grouping. | Authority | High | Confirmed |
| C-003 | Isolated delivery | Work in the separate clone and confirmed PR topic; the parent owns remote publication and live rollout. | Delivery | High | Confirmed |

### Key Entities

- **Priority catalog**: the configured mapping of existing priority-label names to
  their descriptions, including legacy names combining priority and work category.
- **Policy validation**: the existing acceptance/refusal boundary before runtime use.

## Architecture Impact and Documentation Synchronization

The existing pure policy validator remains the only changed production seam.
There is no new component, dependency, deployment, credential, data flow, network
path, audited surface or operator command. A focused source/document search found
no narrative contract claiming a ten-label limit; architecture JSON, views,
runbooks, INDEX and roadmap therefore need no source update. The mission records
the new twenty-label limit and focused verification. Rebaseline: not required —
no audited host surface changes.

## Assumptions

- Twenty is sufficient for the verified sixteen-label catalog with a small fixed margin.
- Repository enrollment supplies the complete priority mapping; this change does
  not reinterpret individual label meanings or human override ownership.
- Context-only tracking reference: parent issue #1158.

## Success Criteria

- **SC-001**: The existing sixteen-label mapping is accepted in full without mutation. — [build] · no-op passable: no
- **SC-002**: The twenty-label positive and twenty-one-label refusal discriminate on the same fixture, while malformed descriptions remain refused. — [build] · no-op passable: no
