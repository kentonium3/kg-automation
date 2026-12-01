---
title: Hosted issue queue agents
doc_type: reference
status: approved
last_updated: '2026-12-01'
---

# Hosted issue queue agents

The [JSON record](data/issue-queue-agents.json) is authoritative. The shared
implementation is undergoing a manual pilot; no automated enrollment is asserted here.
This is a GitHub-hosted CLI integration, independent of office2, OpenClaw and the
agent bus. See the [operations guide](../../runbooks/issue-queue-agents.md).

```mermaid
flowchart LR
  G[Repository issues and default-branch policy] --> C[Collect: read only]
  C --> R[Original snapshot and trusted runtime artifacts]
  R --> I[Infer: OIDC only]
  A[Anthropic federation and Messages API] <--> I
  I --> P[Validated proposal artifact]
  I -->|validation failure only| D[Separate bounded untrusted diagnostic artifact]
  R --> W[Apply: issue write only]
  P --> W
  W --> G
```

The classifier owns approved native types and nonpriority labels. The organizer
owns rubric-based priorities, duplicate links and explicit symptom grouping.
Neither executes tools from issue text. Policy is strict nonexecutable JSON read
from the resolved default-branch SHA. Human overrides, holds, relationships and
unmanaged labels constrain writes. No root cause assertion, issue closure,
assignment, implementation or cross-repository operation is authorized.

The collector verifies the reusable workflow's `job.workflow_repository` against
the hardcoded shared repository and checks out exactly `job.workflow_sha` without
persisted credentials. It records hashes for the trusted runtime package. Later
jobs download that original runtime by exact same-run artifact ID and require
both artifact digest and package provenance checks. Infer never checks out private
caller code or receives a GitHub repository token. Apply receives no OIDC/provider
authority. The original snapshot reaches apply; only the eligible view reaches
inference. Pending intents are reconciled separately from new paid work.

GitHub authenticates as `github-actions[bot]` with per-job repository tokens.
Anthropic uses an independent service account via short-lived federation. The
dedicated workspace's accepted scope is configured explicitly; org admin is
prohibited. Tokens stay in job/process memory, never artifacts or logs. Receipts
bind repository/action/state and authenticated author; untrusted text cannot
forge completion. Partial writes retain intent and fail visibly.

Before mutations, each hosted issue/group receipt records the intent's immutable
origin repository, shared workflow revision and run ID/attempt. Up to 16 distinct
resumption contexts are preserved in encounter order and saved/read back before
further mutations. Invalid, contradictory or unrecordable hosted context fails
before writes. A fresh completed-intent replacement starts a new origin/budget;
earlier completed versions follow GitHub's bounded comment history. This supplies
current-intent traceability without promising a permanent audit archive.

Artifacts carry snapshots/proposals with one-day retention; repository readers
can access them, including public repository readers. Summaries
contain counters, dated per-call cost estimates and fixed inference diagnostics.
Diagnostics are allowlisted `error_code` / derived `error_stage`, with a bounded
integer HTTP status only for HTTP failure categories. They distinguish OIDC,
federation, returned-token validation and Messages failures without exposing
exception text, request URLs, headers, token values or provider responses. Unknown
metadata falls back to a generic code. JSON nesting exhaustion is converted at the
parser boundary so failure reporting and paid/unknown usage accounting remain
intact. See the [CLI contract](../../../scripts/issue_queue/README.md).

Proposal validation also emits finite allowlisted codes/stages. An optional
distinct diagnostic artifact captures projected application evidence only after
failed inference and fresh exclusive creation. Typed projection excludes unknown
keys and wrong-type subtrees; depth 8, 2,048 nodes, 100 array items, 4,096 characters
per string and a complete 65,536-byte JSON cap bound work/storage. It never captures provider response
envelopes, thinking, headers or credential metadata. Application strings remain
untrusted issue/model content within the existing snapshot-reader boundary.
Failure capture cannot convert a rejected proposal into a validated bundle, invoke
the writer, retry the model or erase known/unknown usage. The diagnostic artifact
ID is not exposed to apply; logs and summaries remain metadata only.

The dedicated workspace must authorize the federation rule AND contain the service
account as Workspace Developer. Verify the explicit workspace ID and actual OIDC
subject (which may include immutable IDs); neither follows from a legacy subject
example or workspace rule selection alone.
Native repository
concurrency serializes up to 100 pending runs without canceling in-progress work.
Daily bounded catchup processes individual issues; weekly/manual grouping is
explicit. Overflow and ambiguous interrupted work require operator attention.
Authenticated federation/Messages has been observed in the manual pilot; proposal
validation stopped the run before issue writes. Exact rejection cause is unknown.
Successful preview, write, repeat-run and cancellation/recovery observations remain
required before automated enrollment or wider rollout.
