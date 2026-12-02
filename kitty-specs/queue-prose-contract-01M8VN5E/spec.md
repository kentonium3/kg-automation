# Mission Specification: Align queue proposal and writer prose safety

**Created**: 2026-12-02. **Status**: Confirmed scope.

## Intent Summary

Kent explicitly authorized minimal/skip discovery and the full continuing arc.
Actor: queue operator. Trigger: grouping canary accepted a negated forbidden
diagnostic phrase in a proposal then failed the writer's stricter prose guard.
Outcome: earlier rejection with safe diagnostics, exact producer guidance and a
neutral same-fixture success. Invariant: literal forbidden diagnostic phrases
remain forbidden even as disclaimers. Evidence IDs are separate from prose.
Existing tracking1158 is parent-owned; no new issue or issue migration.

## User Scenarios & Testing

### User Story 1 — Compatible safe prose (Priority: P1)

Generated prose containing the observed negated phrase must fail at inference
proposal validation with the existing finite diagnostic, accurate usage and
bounded rejected-proposal evidence; no writer call. A neutral sentence replacing
only that text must validate and pass the writer boundary unchanged.

### User Story 2 — Field-local producer rules (Priority: P1)

All three actual request prompts explicitly forbid literal diagnostic phrases
even as disclaimers, writer-disallowed syntax and formatting the writer would
rewrite. Plain symptom wording and shorter desired lengths are encouraged;
hard rationale500/summary120 and evidence IDs remain unchanged.

### Edge Cases

Mixed case/root-cause separators, caused-by/structural-fix phrases, standalone
brackets/backslash/numeric scheme, controls/URLs/mentions and text rewritten by
the writer. All classifier/organizer/duplicate/group rationales and group summary.
Existing stricter proposal checks stay; no output repair/normalization.

## Requirements

### Functional Requirements

| ID | Title | Requirement | Priority | Status | Delivery | No-op passable? |
|---|---|---|---|---|---|---|
| FR-001 | Prose parity | Reject model prose refused or rewritten by existing writer safety across every administrative prose field, including negated literal diagnostic phrases; retain stricter proposal checks. | High | Open | [build] | no |
| FR-002 | Producer guidance | Actual classifier/organizer/grouping payloads contain explicit field-local bans including disclaimers and shorter desired lengths within unchanged hard bounds. | High | Open | [build] | no |
| FR-003 | Safe refusal | Actual inference/CLI reports existing allowlisted validation code/stage, bounded rejection evidence and accurate usage without raw public-log leaks or writer calls. | High | Open | [build] | no |
| FR-004 | Positive preservation | Neutral same-fixture counterparts validate and reach writer unchanged with evidence/metadata/relationships intact; malicious and overlength content still refuses. | High | Open | [ratchet] | yes — paired with FR-001/003 positives |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|---|---|---|---|---|---|
| NFR-001 | Bounded change | Zero new calls, retries, dependencies, permissions or authority. | Safety | High | Open |
| NFR-002 | Verification | Existing394 queue tests plus meaningful new controls, lint/types/docs/architecture and mandatory independent plan/WP/whole-diff reviews pass. | Quality | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|---|---|---|---|---|---|
| C-001 | Protect writer | No weakening writer guard, negation parsing, generated-output rewriting, retry or repair. | Security | High | Open |
| C-002 | Narrow scope | No workflow/schema/API/policy/budget change; child makes no remote/live call. | Scope | High | Open |
| C-003 | Hosted gates | Parent owns publication/CI/new immutable pin and live canaries; enable agent-bus only if pass; wider rollout held. | Operations | High | Open |

### Key Entities

Untrusted prose; field hard bound; collected evidence ID; validated proposal;
writer receipt; finite diagnostic; separate bounded rejected-proposal artifact.

## Success Criteria

- **SC-001**: Observed mismatch rejects before any write while neutral same-fixture text succeeds. — [build] · no-op passable: no
- **SC-002**: Every administrative prose field and actual producer payload uses the protected contract. — [build] · no-op passable: no
- **SC-003**: Existing usage/privacy/writer authority remain intact with zero added model calls. — [ratchet] · no-op passable: yes, paired with SC-001

## Architecture Impact

Tier3 queue runtime/prompt maintenance. Review existing signal-to-doc map; update
queue README/runbook and architecture narrative/data. No new doc surface,
credential/network/host/deploy change or workflow edit; no timing exception needed.

## Assumptions and Non-Goals

Local live evidence is not committed. Neutral fixtures preserve exact failure
shape and class. No guarantee every future model output is valid, diagnosis of
issue content, unsupported schema experiment, repair or wider activation.
