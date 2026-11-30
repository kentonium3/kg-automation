---
title: Safe queue authentication diagnostics
doc_type: spec
status: approved
---
# Mission Specification: Safe queue authentication diagnostics

Created 2026-11-30. Confirmed intent: the operator approved sanitized diagnostics and a retry of the public preview after run 46536792690 failed before inference. Follow-up: #1158 remains the live-pilot tracker.

## User Scenarios & Testing
### Operator diagnoses failed authentication (P1)
Given failed OIDC or federation acquisition, when the queue command fails, the operator sees a fixed diagnostic code and a valid HTTP status where available. The process still fails and cannot relax authentication or perform issue writes.

Given a failure containing secrets or issue text, when the command reports it, none appears in stdout, stderr or the step summary. Unknown diagnostics become generic. Given valid inference, validated proposals and numeric usage remain unchanged.

### Edge Cases
Malformed token type, scope, lifetime or credential; invalid/oversized JSON; transport failure; invalid HTTP status; unrecognized exception text/code; failure after a paid request; missing configuration.

## Requirements
### Functional Requirements
| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|---|---|---|---|---|---|---|
| FR-001 | Identify failure stage | As an operator I can distinguish fixed OIDC, federation and returned-token validation categories, including HTTP status when known. | High | Open | build | no |
| FR-002 | Safe fallback | As an operator I receive a generic fixed diagnostic for unknown failures without exception or provider content. | High | Open | ratchet | yes, paired FR-001 |
| FR-003 | Preserve accounting and controls | As an operator I retain failure exits, paid/unknown-call accounting, strict authentication checks and separate write gates. | High | Open | ratchet | yes, paired valid fixture |
| FR-004 | Operator guidance | As an operator I can discover the diagnostic contract and required exact provider rule pin update before retrying. | Medium | Open | build | no |

### Non-Functional Requirements
| ID | Title | Requirement | Category | Priority | Status |
|---|---|---|---|---|---|
| NFR-001 | Confidentiality | Zero canary secrets, provider bodies, URLs, headers, raw exception messages or token values in command and summary outputs across adversarial fixtures. | Security | High | Open |
| NFR-002 | Bounded diagnostics | Finite fixed code allowlist; HTTP status is integer 100 through 599 only for HTTP failure. No new network requests. | Reliability | High | Open |

### Constraints
| ID | Title | Constraint | Category | Priority | Status |
|---|---|---|---|---|---|
| C-001 | Authority | No permissions, claim restrictions, scopes, token validation, endpoints, classification or write behavior changes. | Security | High | Open |
| C-002 | Deployment | Separate clone, reviewed PR, immutable runtime pin; read-only preview first after operator updates the exact federation pin. | Operational | High | Open |

## Architecture Impact and Documentation Synchronization
Existing library only. Update CLI reference, runbook, architecture narrative and JSON as applicable. Review INDEX and roadmap; no new discovery surface. No office2 deployment, host or dependency changes, credentials or data flows. Tier 3 code and Tier 4 docs.

## Success Criteria
- **SC-001**: Representative authentication failures are distinguishable using only fixed diagnostics. — build · no-op passable: no
- **SC-002**: Confidentiality and accounting fixtures pass alongside the existing issue queue suite. — ratchet · no-op passable: yes, paired SC-001
- **SC-003**: Published diagnostics revision supports a read-only retry after the operator saves its exact provider rule pin. — build · no-op passable: no
