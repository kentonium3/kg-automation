# Mission Specification: Gmail helper, inference seam and email spend cap

**Mission Branch**: `kitty/mission-gmail-helper-inference-seam-01M9WC1X` (merges into `feat/gmail-helper-inference-seam`)
**Created**: 2026-12-15
**Status**: Draft
**Input**: kentonium3/kg-automation#1225 (email mission 1 of 3 under epic #165), plus specify-time decisions by Kent on 2026-12-15.

## Intent Summary (confirmed by Kent, 2026-12-15)

- **Primary actor:** Felix code running on office2. The first consumer is mission 2's triage (#121), and #1224's local-model research run is the first consumer that isn't Anthropic. This mission has no schedule, so nothing runs unless something calls it.
- **Outcome:**
  - Felix can list, read, label, archive and move Kent's personal Gmail to Trash.
  - Any LLM step is requested by function name, so configuration alone decides whether it runs on Claude or a local model.
  - Email inference stops cold at a daily spend cap.
- **Invariant:** the Gmail helper and the inference seam expose no path to send, draft, reply to or permanently delete mail; the Gmail token is used by nothing else; and no email content is ever written to a log or to the ledger. *(Narrowed 2026-12-15 by Kent, decision DM-01M9WF12ERP8DN46WT86E0H882, after the post-plan review: `gmail.modify` permits sending, and gog still reaches Gmail from `main`. Felix-wide "cannot send" is reached when gog's Gmail access is retired, scheduled once this mission and mission 2 work.)*
- **Exception path:** token failure, budget exhaustion and schema-invalid model output each produce a typed failure and an alert, never a silent fallback. A model that cannot decide returns an explicit, recorded "undecided" outcome. Undecided outcomes are kept apart from both decisions and failures, and remain accessible for refining the reasoning or for a second pass.

### Decisions recorded at specify

1. **Prune means Trash** (decision `01M9WC2JDW041BPGPMEJXKAKSY`): "prune promotional mail older than 30 days" means move to Gmail Trash, which keeps mail recoverable for 30 days. The helper exposes no permanent-delete path at all.
2. **Undecided is a first-class outcome** (Kent, 2026-12-15): "I don't know what to do with this one" must be distinguishable from a decision and from a failure. Every instance is recorded and accessible, because these cases are the targets for refined reasoning, escalation, or a second pass with a stronger model.
3. **Truncation is visible:** a cut-off message body is reported as cut off, so a consumer can treat it differently.

Decisions inherited from #1225 (Kent, 2026-12-13) are not reopened here:
- personal account only;
- allowed mail actions are labels, Trash and marking items for Vikunja tasks;
- no drafts, replies or send;
- email content may go to the Anthropic API for the personal account;
- Haiku-class models for classification, with a Sonnet-class model reserved for harder cases;
- a daily spend cap applies;
- three full missions.

```mermaid
flowchart LR
  C[Caller: mission 2 triage] -->|function name + input + schema| S[Inference seam]
  S -->|budget check| B{Under cap?}
  B -- no --> R[Typed refusal + 1 alert/day]
  B -- yes --> P[Provider from config]
  P --> V{Schema valid?}
  V -- no, after 1 retry --> F[Failed]
  V -- yes --> O{Outcome}
  O --> D[Decided]
  O --> U[Undecided + reason code]
  U --> L[(Undecided record)]
  D & U & F & R --> G[(Usage ledger: no content)]
  C -->|decided only| H[Gmail helper: label / archive / trash]
```

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Felix reads and sorts personal mail safely (Priority: P1)

A Felix component lists inbox messages, reads one, applies labels, archives it or moves it to Trash, all on Kent's personal account. Nothing it can call sends, drafts, replies or deletes permanently.

**Why this priority**: every email capability in missions 2 and 3 depends on a controlled mail path, and the no-send property is the main safety guarantee.

**Independent Test**: against a recorded or fake Gmail API, exercise list, read, label, archive and trash, plus a dry-run of each modify call. Then run one read-only live smoke test on office2.

**Acceptance Scenarios**:

1. **Given** a personal-account token, **When** a caller lists inbox messages with a query, **Then** it receives IDs and header metadata, with paging, and no body content.
2. **Given** a message whose text exceeds the body ceiling, **When** it is read, **Then** the result is cut at the ceiling and reports `truncated: true` and the full size.
3. **Given** a label already on a message, **When** the same label is applied again, **Then** nothing changes and no error occurs.
4. **Given** dry-run mode, **When** a caller requests archive or trash, **Then** it receives the change it would make, and the Gmail API receives zero modify calls.
5. **Given** a request naming any account other than personal, **When** the helper is invoked, **Then** it refuses.

### User Story 2 - Any LLM step can move between providers by configuration (Priority: P1)

A caller asks for `email.classify` with an input and a schema. Configuration says which provider and model serve it, and changing that configuration changes the provider without changing the caller.

**Why this priority**: this is the north-star surface from RFC #986. Without it, every new LLM step hardcodes a vendor.

**Independent Test**: one caller's test suite passes unchanged against a mocked Anthropic adapter and against a stub OpenAI-compatible server.

**Acceptance Scenarios**:

1. **Given** a config mapping `email.classify` to provider A, **When** the mapping is changed to provider B, **Then** the same caller code succeeds with no code change.
2. **Given** an unknown function name, **When** a caller requests it, **Then** the call fails with a typed error and no provider is contacted.
3. **Given** a model reply that doesn't match the schema, **When** the seam validates it, **Then** it retries at most once, then returns a typed failure. It never coerces the reply.
4. **Given** a model reply that is the explicit undecided outcome with a reason code, **When** the seam returns it, **Then** the caller sees `undecided`, distinct from both a decision and a failure.

### User Story 3 - Kent can see every "I don't know" (Priority: P1)

Kent, or a later reasoning pass, lists every case where a model could not decide, grouped by function, reason and model. Each one can be found again in Gmail and re-run with a stronger model.

**Why this priority**: undecided cases are where the reasoning needs improving. Losing them loses the learning signal.

**Independent Test**: drive a decision function to return undecided for a sample message, then query the undecided record by function, reason and date, and confirm the message ID and reason are present while message content is absent.

**Acceptance Scenarios**:

1. **Given** an undecided outcome, **When** it is returned, **Then** an undecided record is written with the message ID, function, provider, model, reason code, truncation flag and time.
2. **Given** several undecided records, **When** Kent runs the query command with a filter, **Then** the matching records and counts are listed.
3. **Given** a function configured with an escalation link, **When** the config is loaded, **Then** the link is exposed to callers, and the seam itself does not follow it automatically.

### User Story 4 - Email inference cannot drain the shared budget (Priority: P1)

Email inference has its own daily cap and its own Anthropic key with a console spend limit. Past the cap, calls are refused before reaching the provider, and Kent gets one alert.

**Why this priority**: a workload of this shape drained the shared monthly Anthropic cap twice in May (#296), taking Felix's other agents offline.

**Independent Test**: seed the ledger with spend at the cap, make a call, and confirm the refusal, that the provider was not contacted, and that exactly one alert fired that day.

**Acceptance Scenarios**:

1. **Given** today's spend for a budget group is at or over its cap, **When** a call is made, **Then** it is refused with a typed budget-exhausted error before any provider request.
2. **Given** several refused calls on the same day, **When** alerts are counted, **Then** exactly one alert has fired for that group that day.
3. **Given** a function served by a local provider, **When** it is called past the cap, **Then** it is not blocked, and it is recorded at zero marginal cost.
4. **Given** an email function, **When** it authenticates to Anthropic, **Then** it uses the email key, not the shared key.

### User Story 5 - A dead Gmail token is noticed (Priority: P2)

If the Gmail token is revoked or stops refreshing, the generic liveness runner alerts.

**Why this priority**: gog has no probe today, so a revoked token would go unnoticed. Only P2 because nothing consumes Gmail on a schedule in this mission.

**Independent Test**: point the probe at a revoked or missing token in a test and confirm it reports unhealthy, not unknown. Then confirm it reports healthy live after deploy.

**Acceptance Scenarios**:

1. **Given** a missing or revoked token, **When** the probe runs, **Then** it reports unhealthy, verified-false, and never "could not check".
2. **Given** a working token, **When** the probe runs, **Then** it reports healthy.

### Edge Cases

- A message body larger than the ceiling is cut off, the cut is reported, and the caller can tell.
- A message with HTML only is converted to text before the ceiling applies.
- The provider times out: typed failure, recorded as `failed`, no retry beyond the single schema retry.
- The model returns undecided with a reason outside the fixed list: treated as schema-invalid, retried once, then failed.
- The ledger or the undecided record can't be written: the call fails closed rather than going unrecorded.
- The budget day rolls over mid-run: the cap resets at a fixed UTC boundary, and the alert-once rule is per group per UTC day.
- The token expires during a run: refresh is attempted once, and if it fails the call fails loudly. No silent re-mint.
- Mutations act on single messages, never whole threads, because a thread mutation would change every message in it (post-plan review).
- A token with extra scopes or for a different Google account is rejected, even if it sits in the personal directory (post-plan review).

## Requirements *(mandatory)*

### Functional Requirements

| ID | Title | User Story | Priority | Status | Delivery | No-op passable? |
|----|-------|------------|----------|--------|----------|-----------------|
| FR-001 | List mail by query | As a Felix component, I want to list messages and threads by Gmail query with paging, receiving IDs plus header metadata (from, to, subject, date, labels, Gmail category, whether an unsubscribe header is present) and no body, so that I can select mail to act on. | High | Open | [build] | no |
| FR-002 | Read one message, bounded | As a Felix component, I want one message as plain text (HTML converted), cut at a fixed ceiling, with its metadata, a `truncated` flag and the full size, so that I can reason over it and know when I have only part of it. | High | Open | [build] | no |
| FR-003 | Labels, idempotent | As a Felix component, I want to create a label if it is missing and add or remove labels on messages, where repeating a call changes nothing, so that categorization is safe to retry. *(2026-12-15, post-plan review R12 #12: messages only. Thread mutations were dropped because they change every message in a thread.)* | High | Open | [build] | no |
| FR-004 | Archive and Trash | As a Felix component, I want to archive (remove from Inbox) and move to Trash, so that mail can be tidied while staying recoverable. | High | Open | [build] | no |
| FR-005 | Dry-run on every modify | As Kent, I want every modify call to support a dry-run that reports the change without making it, so that new rules can be checked before they touch mail. | High | Open | [build] | no — paired with a same-fixture non-dry-run call that does produce a modify call |
| FR-006 | No send, draft, reply or permanent delete | As Kent, I want the helper to contain no path to send, draft, reply or permanently delete, enforced by a test that fails if one appears, so that the safety property can't erode unnoticed. | High | Open | [build] | no — the test must go red on a fixture that adds such a reference |
| FR-007 | Personal account only | As Kent, I want the helper to refuse any account other than personal, so that the other three contexts can't be touched by accident. | High | Open | [build] | no — paired with the personal account succeeding on the same fixture |
| FR-008 | Gmail credential, loud failure | As Felix, I want the Gmail token to load and refresh the way the calendar token does, failing loudly rather than re-minting silently, so that an auth problem is visible. | High | Open | [build] | no |
| FR-009 | Gmail token liveness probe | As Kent, I want a liveness probe for the Gmail token registered through the generic runner (#845), so that a revoked token raises an alert. | Medium | Open | [build] | no — must report unhealthy on a revoked-token fixture and healthy on a valid one |
| FR-010 | Inference by function name | As a caller, I want to request inference by function name with an input and a JSON schema, never naming a provider or model, where an unknown function is an error with no fallback, so that provider choice lives in one place. | High | Open | [build] | no |
| FR-011 | Function config, validated at load | As Kent, I want a config file mapping each function to provider, model and parameters (max tokens, temperature, timeout, budget group), rejected at load if a provider is unknown, a model is missing or a field is invalid, so that bad config fails before any call. | High | Open | [build] | no |
| FR-012 | Schema validation, one retry | As a caller, I want replies validated against the schema, retried at most once, then returned as a typed failure and never coerced, so that malformed output can't drive an action. | High | Open | [build] | no |
| FR-013 | Explicit undecided outcome | As Kent, I want every decision function's schema to carry an explicit undecided outcome with a reason code from a fixed list, returned to the caller as `undecided`, distinct from a decision and from a failure, so that "I don't know" is never disguised as either. | High | Open | [build] | no |
| FR-014 | Two adapters, one caller | As Kent, I want an Anthropic adapter for production and an OpenAI-compatible adapter (proven against a stub server, not deployed to office2), with the same caller code passing against both, so that a local model can be swapped in by config (#1224). | High | Open | [build] | no |
| FR-015 | Escalation link in config | As Kent, I want a function's config to optionally name an escalation function (for example a stronger model), exposed to callers but not followed by the seam itself, so that mission 2 can escalate immediately or set a case aside for a second pass with only a config change. | Medium | Open | [build] | no — a config with the link exposes it; the same config without it exposes none |
| FR-016 | Usage ledger, no content | As Kent, I want every call recorded with time, function, provider, model, input/output/cache tokens, computed cost and outcome (decided, undecided, failed, refused), and never any prompt or reply content, so that cost and behaviour are auditable without exposing mail. | High | Open | [build] | no |
| FR-017 | Undecided record | As Kent, I want every undecided outcome written to a durable record holding the message ID, function, provider, model, reason code, truncation flag and time, and no message content, so that each case can be found again and re-run. | High | Open | [build] | no |
| FR-018 | Undecided query command | As Kent, I want a command that lists undecided records, filterable by function, reason, model and date range, with counts, so that I can see where reasoning needs refining. | High | Open | [build] | no |
| FR-019 | Daily budget guard | As Kent, I want each call checked against its budget group's daily cap before any provider request, refused with a typed budget-exhausted error when over, with one alert per group per day, and with local-provider calls exempt and recorded at zero marginal cost, so that email inference can't drain the shared budget. | High | Open | [build] | no |
| FR-020 | Daily spend summary | As Kent, I want a command that prints the day's spend per function from the ledger, so that I can see cost without reading raw records. | Medium | Open | [build] | no |
| FR-021 | Separate email Anthropic key | As Kent, I want email functions to authenticate with their own Anthropic key, protected by a spend limit I set in the Anthropic console, so that there is an outer guard behind the daily cap. | High | Open | [build] | no — key selection must pick the email key on the same fixture where a non-email function picks the shared key |

### Non-Functional Requirements

| ID | Title | Requirement | Category | Priority | Status |
|----|-------|-------------|----------|----------|--------|
| NFR-001 | No content at rest | Zero bytes of message body, subject or prompt/reply text appear in logs, the ledger or the undecided record. A test asserts this on a sample call whose content contains a unique marker string, and a positive control proves the probe can see that marker when it is present. | Security | High | Open |
| NFR-002 | Refuse before spend | 100% of over-cap calls are refused before any request leaves the host, and at most 1 alert fires per budget group per UTC day. | Reliability | High | Open |
| NFR-003 | Dry-run is inert | A dry-run of any modify call makes 0 Gmail modify requests. | Reliability | High | Open |
| NFR-004 | Bounded body | The helper returns at most 64 KB of message text per read. This is a safety ceiling: mission 2 chooses how much it actually sends to a model. | Performance | Medium | Open |
| NFR-005 | Bounded call time | Every inference call ends within its configured timeout (default 60 s) plus at most one schema retry. No call is unbounded. | Reliability | Medium | Open |
| NFR-006 | Fail closed on record loss | If the ledger or the undecided record cannot be written, the call returns a typed failure. 0 calls complete unrecorded. | Reliability | High | Open |

### Constraints

| ID | Title | Constraint | Category | Priority | Status |
|----|-------|------------|----------|----------|--------|
| C-001 | Personal account only | Only the personal Gmail account is in scope. The Intentional, spec-kitty and PointerHealth accounts come later. | Business | High | Open |
| C-002 | Narrowest workable scope | Request the `gmail.modify` scope only, never the full mail scope that permits permanent deletion. Because `gmail.modify` also allows sending, "no send" is enforced by FR-006, not by the scope. | Technical | High | Open |
| C-003 | Capability only, no schedule | Autonomy level 1. This mission adds no schedule, triage run, pruning run, digest or Vikunja task creation; those are mission 2 (#121). | Business | High | Open |
| C-004 | Out of scope | Not in scope: migrating the existing hardcoded LLM callers onto the seam; removing `gog gmail` from `main` (#680); running a local model on office2 or deploying to office4; and the model governor (#986). | Technical | High | Open |
| C-005 | Deploy discipline | Deploys go through a `deploys/queued/` manifest. A Restic backup within the last 24 hours is confirmed before the credential step (Tier 2). Rollback removes the token and key files and reverts the manifest. | Technical | High | Open |
| C-006 | Kent-only actions | Kent performs the Gmail OAuth re-consent on the Mac. Kent creates the email Anthropic key or workspace and sets its console spend limit. Agents never create accounts or keys, and never read, print or move credential files. | Regulatory | High | Open |
| C-007 | Unsure means no action | A downstream consumer must take no mail action on an undecided or failed outcome. The message stays as it is until a later pass, or Kent, decides. Mission 2 inherits this as a hard rule, and this mission's interfaces must make it the natural default. | Business | High | Open |
| C-008 | Fixed reason codes | The undecided reason is a code from a fixed list (initially: ambiguous intent, body truncated, conflicting signals, unfamiliar sender pattern, other). It is never free text, because free text could quote the email and break NFR-001. | Security | High | Open |

### Key Entities

- **Function**: a named inference step (for example `email.classify`). Holds its provider, model, parameters, budget group and optional escalation function.
- **Inference outcome**: one of decided, undecided (with reason code), failed (with a typed cause) or refused (budget exhausted).
- **Usage record**: one per call. Holds time, function, provider, model, token counts, cost and outcome. No content.
- **Undecided record**: one per undecided outcome. Holds message ID, function, provider, model, reason code, truncation flag and time. No content.
- **Budget group**: a set of functions sharing one daily cap and one alert-per-day rule.
- **Message reference**: a Gmail message ID plus header metadata. The only way records refer to mail.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After deploy, a read-only live check on office2 lists 5 personal inbox messages with metadata only and modifies nothing. — [build] · no-op passable: no
- **SC-002**: One caller's test suite passes unchanged against both provider adapters, with no code change between the runs. — [build] · no-op passable: no
- **SC-003**: With spend at the cap, the next call is refused before contacting the provider, and exactly 1 alert fires that day. — [build] · no-op passable: no
- **SC-004**: Every undecided outcome in a test run of 20 mixed outcomes appears in the undecided query exactly once, with the correct reason. Decided and failed outcomes never appear there. — [build] · no-op passable: no
- **SC-005**: The Gmail liveness probe reports healthy live after deploy, and unhealthy (not unknown) against a revoked token. — [build] · no-op passable: no
- **SC-006**: A scan of logs, the ledger and the undecided record after the test run finds 0 occurrences of the content marker string. — [build] · no-op passable: no — paired with the positive control in NFR-001

## Assumptions

- The Google Cloud OAuth client used for the personal calendar can be granted the Gmail scope. The plan confirms this, or names the client to use.
- office2 already has the Google API client libraries that calendar uses. The plan confirms whether any dependency changes. If they do, the rebaseline obligation applies.
- A budget alert goes through the existing alert path (ntfy or `alert_bus`). The plan picks it.
- The ledger and undecided records live in a Felix-owned state path on `/data`. The plan names the path and the retention period.
- The fixed UTC day boundary for budgets is midnight UTC unless the plan finds an existing convention.

## Architecture Impact

Change classes: `credential-added-or-modified`, `data-flow-added-or-modified`, `service-added-or-modified` (liveness probe registration and state paths), and `runbook-added` (Gmail re-consent and email key provisioning). The plan unions the `doc_targets` from `docs/design/architecture/data/signal-to-doc-map.json` for these classes.

- `data/credential-manifest.json`: add the Gmail personal token and the email Anthropic key, and reconcile the contradictory gog entries.
- `data/data-flows.json`: Gmail API → office2 helper, and office2 → Anthropic API for email functions.
- `data/service-inventory.json`: probe registration, ledger and undecided-record state paths.
- `data/network-topology.json`: expected no change (outbound HTTPS only). The plan confirms.

Risk tier: Tier 2 for credential provisioning on office2. Tier 3 for helper and seam code.

Rebaseline: likely not required, unless the Python dependency manifests change. The plan decides.

Security property for every reviewer's brief: **"The Gmail helper and the inference seam expose no send, draft, reply or permanent-delete path; the Gmail token is used only by the helper; and no email content is logged or persisted by the helper, the seam or the journal."** (Narrowed 2026-12-15, DM-01M9WF12ERP8DN46WT86E0H882.)
