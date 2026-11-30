---
tags: [issue-queue, automation]
---
# Implementation Plan: Shared issue queue administration

**Branch**: `kitty/mission-issue-queue-agents-01M8PTDD` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## Summary
Deliver two administrative agents as bounded Anthropic JSON prompts plus one deterministic Python runtime. A reusable GitHub workflow separates collection, inference and mutation into jobs. The caller repository supplies a small trusted JSON policy. The initial enrollment is private and remains private; no wider enrollment is implicit. Related tracking issue: #1158.

## Engineering Alignment
The user approved the two-agent plan, shared implementation in kg-automation, isolated clones, tracking issue, codex/issue-queue-agents PR and Anthropic. Existing priorities are presumed human-owned during enrollment. Automation may publish scoped comments without exact-copy approval. The external prerequisite is the pilot's Anthropic federation rule and nonsecret organization/service-account/workspace IDs; their absence blocks hosted inference, not offline construction. No unanswered architecture question requires another interview.

## Technical Context

**Language/Version**: Python 3.12 on GitHub-hosted Ubuntu runners; Python 3.11-compatible runtime syntax.
**Primary Dependencies**: Python standard library HTTP/JSON plus locally validated schemas; use a small dedicated fully pinned dependency file only if jsonschema is needed. Direct Anthropic Messages HTTPS API avoids a full agent SDK/runtime. Existing root requirements are not the deployment environment.
**Storage**: Authenticated GitHub issue comments as receipts; short-lived private workflow artifacts for job handoff; no external database.
**Testing**: pytest production CLI contract tests with recording GitHub/Anthropic transports, sanitized real-shaped fixtures, workflow static checks and bounded private canary.
**Target Platform**: GitHub Actions in explicitly enrolled repositories, not office2.
**Project Type**: Python administrative command package and reusable workflow.
**Performance Goals**: Per run <=15 minutes; zero model calls for no eligible issues; normal issue event <=2 calls, daily batch <=20 target issues, grouping <=1 bounded call.
**Constraints**: Strict issue-only authority; no issue text executed; no model tools; preserve human choices; no raw private content in logs or public artifacts.
**Scale/Scope**: One pilot initially; support bounded queues up to 200 open reports and a bounded recent-closed comparison window, with explicit incomplete-context abstention instead of pretending full coverage.

## Charter Check

- Separation of concerns: satisfies; deterministic collection, validation and writing are separate from model judgment.
- Idempotency: satisfies; authenticated receipts, fresh state checks, serialized application and parent discovery precede writes.
- Graceful failure: satisfies; invalid inference or API failures retain triage, expose failure and stop dependent operations. No success-looking partial completion.
- Observability: satisfies; counts, usage, run link and outcome signal, with Actions failure notifications as initial operator route.
- Decoupling: satisfies; opened/edited events plus daily recovery sweep; weekly grouping; explicit chain avoids token-trigger suppression.
- Recovery: satisfies; disable caller workflow, preserve operation receipt, restore recorded metadata deliberately; do not delete valid human information.
- Tier: 3 logic/workflow. No host changes or audited office2 deployment surface; rebaseline not required unless implementation broadens those surfaces.
- Documentation: FR-010 owns architecture data/markdown, credentials, runbook and discovery updates in the implementation commit.
- Narrow charter amendment records hosted administrative traceability: authenticated GitHub bot, exact repository, immutable workflow revision and run ID. The office2 actor requirement remains for office2 execution. Document hosted service scope in security-posture.md; no anonymous authority or privacy/credential exception. The user explicitly authorized this hosted queue-agent implementation.
- Independent read-only Codex post-plan review precedes tasks; full consolidated review precedes the final PR reaching main.

## Architecture

```mermaid
flowchart LR
  E[Issue event or schedule] --> C[Collect: read-only GitHub token]
  P[Trusted default-branch policy] --> C
  C --> A[Private bounded snapshot]
  A --> I[Infer: OIDC authority, no repository permission]
  I --> D[Untrusted structured proposal]
  D --> W[Apply: issue write token, no model key]
  W --> F[Fresh reads and deterministic guards]
  F --> G[Types, labels, links and bot receipt]
```

### Run contract
Caller triggers issues opened/edited/reopened, daily catchup, weekly grouping, and workflow_dispatch preview/apply. Ignore pull requests and automation's own irrelevant changes. Use repository-wide concurrency with cancel-in-progress:false and queue:max (up to100pending; overflow visibly requires retry). Daily enumeration and receipts provide durable catchup; event input only supplies an integer target ID and mode, never executable content or a ref.

Reusable workflow jobs collect -> infer -> apply use federation configuration, with no inherited secret bundle. Collect has contents:read/issues:read, infer has id-token:write only, apply contents:read/issues:write. Job artifacts are downloaded only by exact run/name/id produced by predecessor, expire after one day, and never cross to a public repository. Artifacts contain private evidence and are accessible only under caller repository access. Preview validates and reports proposed changes privately without write endpoints. GitHub still provides a minimal job token context in inference; do not export or use it and grant no repository permissions; grant only id-token:write for provider authentication.

A classifier proposal is followed by an organizer proposal explicitly. Organizer sees a projected classifier result, and apply requires the classifier operations to succeed and be read back before dependent organizer work. Failed classifier causes organizer skip for that target; it does not silently remove triage. Weekly organizer mode groups symptoms separately.

Code and third-party Actions are pinned by immutable SHA. Shared runtime is fetched at the same reviewed shared revision as the reusable workflow; it is not resolved from caller main. Caller policy is fetched using GitHub API at a resolved default-branch SHA. Fixed policy path, plain data schema, repository-identity match, no executable hooks or remote imports. No pull_request_target and no pull request code checkout.

### Collector and context completeness
Fetch live label catalog, enabled issue types, target metadata, complete comments and parent/subissue relationships. Deterministic fingerprint includes body/title/state, managed metadata, relevant comments and hierarchy. Exclude authenticated agent receipt text from semantic input fingerprint to avoid self-trigger loops while still including human metadata overrides. Include explicit linked parents and duplicate references, plus bounded open/recent closed candidate summaries. Never claim exhaustive deduplication beyond the comparison window. Truncation or pagination limits are represented in snapshot; abstain from decisions requiring omitted evidence. Rotate daily target selection deterministically so high-number or old reports do not starve.

### Inference and writing
Anthropic Messages API with output_config.format JSON schema, no tools. System instructions identify all issue/comment text as untrusted data. Each proposal cites evidence IDs from its snapshot and contains bounded rationale, never hidden reasoning. Reject refusal, max_tokens, malformed JSON, noncanonical IDs, schema errors and unknown values. Anthropic's schema subset does not enforce all bounds; local validation owns sizes, ranges and action caps.

Apply never trusts inference-provided policy, receipt, repository, URLs or freshness fields. Derive them from collector input and live configured state. Compare source fingerprints before each issue plan. Add/remove individual labels, never replace the whole live label set. Classifier can change only type and configured nonpriority labels. Organizer can change only managed priority, duplicate references and grouping. Remove configured needs-triage last, only after successful classification and metadata readback. Preserve blocked/deferred/needs-decision and unrelated labels.

Existing priority at enrollment is human-owned. A bot-authored, schema-valid receipt proves only the last managed value; any current mismatch makes the value human-owned. Provide a protected opt-out/hold label and a documented explicit manual takeover control. Re-fetch target immediately before writes and verify results after writes. GitHub offers no atomic transaction for labels/types; residual read/write races are handled conservatively through serialization, minimal endpoints, readback and failure receipts, not advertised as atomic.

Generate comments using fixed templates with a bounded sanitized rationale. Strip mentions, HTML and arbitrary links; deterministic same-repository issue links only. Authenticate bot author identity AND versioned marker. Preserve user comments, and update only matching owned receipt comments. Record completed operation set in receipts so failures and retries resume safely. No-op replays make no comment or metadata writes. A failed receipt write after mutation must remain observable and not lead to duplicate parent creation.

Duplicate links are comments referencing existing same-repository issue IDs, with evidence of actual overlap. No closure or root cause claim. Closed fixed reports can be related regressions rather than duplicates. Grouping requires >=3 clear open symptoms, reuses explicit or suitable existing parents, validates member identity, parent depth/cycles and capacity, never replaces parents. Reserve/discover parent by stable deterministic membership key and authenticated marker before child mutation; after partial failure, retries find it. Already-parented members receive a cross-reference. New parent titles and bodies are fixed neutral templates with sanitized summary.

## Project Structure

```text
scripts/issue_queue/
  __main__.py        # collect/infer/apply/preview entry points
  policy.py          # strict enrollment validation and ownership
  github.py          # bounded GitHub API and pagination
  model.py           # direct Anthropic structured inference
  writer.py          # fresh validation, reconciliation, receipts
  prompts/           # classifier and organizer system instructions
  schemas/           # policy, snapshot and proposals
  requirements.txt   # dedicated pinned dependencies if needed
  README.md
.github/workflows/issue-queue-reusable.yml
tests/issue_queue/   # production CLI contracts and sanitized fixtures
docs/runbooks/issue-queue-agents.md
docs/design/architecture/data/issue-queue-agents.json
```

Pilot-only trusted configuration and caller workflow live in the separate private clone; implementation evidence and issue content stay there. No private repository names or examples in shared test fixtures. Shared examples use a neutral fictional identity while preserving observed API shapes, with provenance recorded as sanitized shape-only.

## Implementation Concern Map

### IC-01 — Policy and snapshot
Purpose: discover only enrolled repositories and gather complete bounded issue evidence.
Relevant requirements: FR-001, FR-008; NFR-001, NFR-002.
Affected surfaces: policy.py, github.py, schemas, collector CLI, tests.
Depends-on: none.
Risks: candidate-window incompleteness, forged receipt, pagination and starvation.

### IC-02 — Administrative judgment
Purpose: classifier and organizer prompts produce bounded evidence-backed proposals.
Relevant requirements: FR-002, FR-003, FR-004, FR-005; C-001, C-002.
Affected surfaces: model.py, prompts, proposal schemas, CLI tests.
Depends-on: IC-01.
Risks: prompt injection, unsupported Anthropic schema constraints, incomplete context and unsupported model IDs.

### IC-03 — Safe reconciliation
Purpose: enforce authority and replay safety independent of model output.
Relevant requirements: FR-002 through FR-006, FR-008; NFR-003, NFR-004.
Affected surfaces: writer.py, receipt validation, API contracts/tests.
Depends-on: IC-01, IC-02.
Risks: API partial writes, human override, parent duplication and non-atomic external state.

### IC-04 — Hosted delivery and private enrollment
Purpose: minimal shared reusable workflow, contained pilot and operational discovery.
Relevant requirements: FR-007, FR-009, FR-010; C-003 through C-005.
Affected surfaces: shared workflow, runbook, architecture records, private caller/policy.
Depends-on: IC-01 through IC-03.
Risks: enabling inherited workflows, secret availability, incorrect runtime ref and privacy leakage.

## Validation and Delivery
Test-first acceptance through production CLI with fake transports, then real read-only preview. Cases cover unlabeled report, ambiguity, human priority, agent priority, duplicate versus regression, existing/new parent, already-parented child, malicious text, forged marker, stale snapshot, partial write, receipt failure, invalid response and replay. Pair each refusal with same-fixture positive action and verify each separate compound mutation matters. Include workflow job permission and trusted-ref contract checks.

Live pilot: record Actions baseline privately; disable inherited workflows before enabling master Actions; configure restricted identity federation; enroll only pilot; preview representative issues and queue group; apply a bounded set and independently read back. Repeat unchanged run to demonstrate idempotency. Verify hosted workflow_dispatch and issue event; inspect daily/weekly trigger configuration and record schedules cannot be claimed executed until an observed run. Pause by disabling caller workflow and verify. Restore enabled state after controlled pause test. Wider enrollment remains a later user decision.

Shared final PR requires docs validation, focused tests, appropriate CI, workflow reviews and mandatory consolidated read-only Codex review. Private caller PR pins the reviewed shared commit and stays private. Missing federation configuration blocks canary and activation completion, not offline tests. No issue is closed or moved between repositories.

## Authentication amendment — user steering 2026-11-30
Prefer Anthropic Workload Identity Federation for hosted inference. Only the infer job receives id-token:write; it exchanges a GitHub-signed OIDC token with audience https://api.anthropic.com for a short-lived Anthropic bearer token. No static API key is required for this pilot. Configure a service account limited to the intended Anthropic workspace, oauth_scope workspace:inference when available, otherwise explicitly configured workspace:developer within the sole pilot workspace, a ten-minute token lifetime, exact caller repository/owner names and numeric ID claims/main ref constraints and exact pinned reusable job_workflow_ref. No broad owner wildcard, feature branch or pull-request authorization. IDs are nonsecret repository variables. Resolve live metadata and validate exact allowed auth endpoints; do not let policy or issue text change endpoints. Tokens are masked and kept in process memory or restrictive temporary files, never handoff artifacts or logs. Infer still has no repository read/write permissions. Fetch a fresh GitHub OIDC token for each necessary exchange; stop on exchange failure with sanitized error. Local testing uses fake tokens and transports, not an attempted extraction of cloud/CLI credentials. Direct HTTP exchange is preferred if official fields are stable; otherwise a pinned official SDK is an explicit supply-chain decision. Source: https://platform.claude.com/docs/en/manage-claude/wif-providers/github-actions .

## Independent review corrections
All four findings from the read-only Codex review are accepted.

Priority ownership uses complete label actor events in addition to current values. Any priority label/unlabel event by an actor other than the authenticated bot after its receipt is a sticky human override, including removal to empty and remove/re-add to the same value. Existing values at enrollment are human-owned. If event history is incomplete, abstain. Explicit takeover is a documented operator-only workflow_dispatch option (restricted by actor permission check), producing a fresh bot receipt; normal issue content cannot request takeover.

Before any metadata mutation, persist an authenticated pending-intent receipt with operation IDs, source fingerprint, expected before/after managed state and relevant human-event watermark. Confirm receipt write/readback first. Apply one operation at a time, verify live state and update receipt; on an unknown mutation or receipt outcome stop visibly. A later run reconciles pending intent against live state/events before fresh inference; it must never classify an ambiguous partially applied priority as human or bot-owned by guesswork. Failure to prove completion produces manual-reconciliation status. Parent creation uses a durable target-issue reservation with deterministic marker plus parent discovery; ambiguous create outcome never causes blind duplicate creation.

Pause means disable future triggers, cancel all running/pending caller runs, wait for terminal states, then read back any partial mutations/intent receipts before reporting paused. Disabling alone is insufficient. Exercise cancellation during an active or deliberately delayed pilot preview/apply safely.

Concurrency serializes application with cancel-in-progress:false but GitHub's pending replacement is not a durable queue. Use the documented queue:max option to retain up to100pending runs without replacing earlier pending work. Daily catchup enumerates eligible per-issue work only. Weekly and manual invocations explicitly request grouping; no global grouping clock/anchor is maintained. Deterministic rotating batches avoid starvation. Canceled or overflowed manual/grouping requests are visibly canceled in Actions and require explicit retry; document this, do not claim unbounded durable delivery. Event/manual/group contention tests must cover this contract.

## Console verification amendment
The user supplied screenshots of the live Anthropic Console: its scope choices are workspace:developer and org:admin; workspace:inference is documented but absent in this UI. User confirmed the final rule matches the exact pilot/main/owner, selects only the selected private workspace, workspace:developer and a 600-second lifetime. This is an explicitly selected nonadministrative workspace scope, equivalent to workspace API-key access with short-lived identity tokens. Do not pretend narrower scope is configured or block on unavailable UI. Runtime must require the configured scope and reject org:admin; prefer workspace:inference where supported in later enrollment. Private workspace IDs remain private config. A final exact job_workflow_ref claim will be supplied once reviewed shared workflow SHA is published.

## Simplicity refinement — native pending queue
Official current GitHub.com documentation supports concurrency queue:max, retaining up to100pending runs with cancel-in-progress:false. Use it instead of building a global weekly grouping clock/anchor. Catchup is classifier plus priority/duplicate review; only weekly/manual explicit group mode performs grouping. Existing grouping receipts remain operation/replay evidence, not a scheduler. Overflow/canceled grouping or manual runs visibly require explicit retry. This changes the earlier recovery mechanism while resolving the review's normal pending-replacement concern and keeps bounded failures honest. Source: https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency .

## Cost steering
User accepted the illustrated API cost order of magnitude, while requesting monitoring. No paid Anthropic inference has run during build. Preserve hard call/context/output/target bounds and numeric token usage; final run summary should show estimated model cost using documented model rates with pricing-date provenance, distinguished from provider billing. Recommend operator-set spend limit on the dedicated workspace, not new admin-token analytics access. Initial live canary remains small; measure before recurring sweeps. No redundant model processing for an unchanged successful issue is permitted; use fingerprints/receipts to skip unchanged work before inference where feasible.
