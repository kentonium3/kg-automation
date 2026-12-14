---
title: Hosted issue queue agents
doc_type: reference
status: approved
last_updated: '2026-12-14'
---

# Hosted issue queue agents

The [JSON record](data/issue-queue-agents.json) is authoritative. The shared
implementation is enabled on agent-bus, kg-automation and rrule-go. All three passed
actual issue-event processing; kg-automation passed on attempt two after reducing
its comparison window to fit the existing input budget.
This is a GitHub-hosted CLI integration, independent of office2, OpenClaw and the
agent bus. See the [operations guide](../../runbooks/issue-queue-agents.md).

All callers now pin `5556f47c6f6dbf3e49c72c01c70f318f9fb59394`. The December 11
reliability rollout passed real inference, preview, application and zero-work
replay on all three repositories. Strict evidence/authority checks remain;
exhausted per-issue rejections are isolated and receive a finite 72-hour checkpoint.
Changed evidence/policy/runtime or manual dispatch permits reconsideration.
The checkpoint holds only public-read-safe IDs, hashes, times and error enums;
it grants no mutation authority and does not suppress pending recovery.

The [#1221 follow-up](https://github.com/kentonium3/kg-automation/issues/1221)
was verified December 14. Optional comparisons can be pruned without truncating
target evidence; completed historical receipts remain readable across policy
changes without granting current write authority; closed classifier abstentions
are counted as skips. Pending intents and stale mutation proposals remain strict.
All three repositories passed live application and unchanged replay; see the
[operations evidence](../../runbooks/issue-queue-agents.md#december-14-bounded-reliability-follow-up).

```mermaid
flowchart LR
  G[Repository issues and default-branch policy] --> C[Collect: read only]
  C --> R[Original snapshot and trusted runtime artifacts]
  R --> I[Infer: OIDC only]
  A[Anthropic federation and Messages API] <--> I
  I --> P[Validated proposal artifact]
  I -->|exhausted rejection including partial batches| D[Bounded untrusted diagnostics: 14 days]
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

One dependency-free prose helper preserves the writer's exact historical guard and
renderer. Writer exceptions remain adapted independently; authenticated receipt
compatibility is unchanged. Every model prose field also retains stricter proposal
URL/reference checks and requires rendered output to equal the original string.
Forbidden diagnostic literals remain banned even in disclaimers; no negation parsing,
rewriting, repair or retry is introduced. This rejects incompatible prose before
writer invocation through existing sanitized diagnostics, bounded evidence and exact
usage accounting. Producer prompts state all field restrictions, desired rationale/
summary lengths 300/80 and unchanged hard maxima 500/120. Private live payloads are
not fixtures, and this correction does not assert unrelated discarded-output causes.

Classifier context includes trusted optional `type_definitions` with exact configured
keys; omission leaves policy/hash unchanged and delivers established six-type meanings
filtered to configured names. Undefined custom meanings are not guessed. Evidence-first
guidance distinguishes measurement before remedy (Research), behavior-preserving cleanup
(Debt), and a known violated contract (Bug); fitting labels remain unless concrete
scope evidence supports change. Model judgment is still nondeterministic.

Collection and classification use `min(max_targets, max_calls // 2)` capacity and
the same rotation stride; explicit grouping retains `max_targets`/one-call semantics.
Original pending/held evidence retains its structural snapshot bound. Manual-only
`issues` provides a bounded unique positive-ID list; malformed controls and nonmanual
use fail before inference, with policy-dependent limits checked after trusted policy
resolution. `expected_actions_digest` is empty or 64 lowercase hexadecimal characters.

The writer prepares all fresh and pending rows read-only before any save/mutation,
hashes canonical effective actions, checks an optional expected digest, then executes
those same rows. Effects include protected effective priority, managed metadata,
duplicate targets, group members/resolved parent, each member's intended group-or-
retained-other-parent outcome, and actual new-parent content. Own completed attachment
prefixes and authenticated creation discovery normalize to the same intended group
relationship. Unparented/already-at-destination states normalize regardless of who
established that destination; a different retained-parent identity or group-versus-
retained outcome changes the digest or invalidates the prepared effects.
Explanatory receipt prose, usage/time/provenance/progress are excluded. New-parent
title/body/labels/type remain bound. Mismatch exposes only current digest, a fixed
boolean and numeric usage and makes zero writes. A matching guard preserves all
independent source/hold/permission/recovery checks and is not a transaction promise.
Only a successful final verified own issue read can advance a later duplicate
reservation whose old hash exactly matches this batch's prepared pre-write hash;
external edits still refuse. Duplicate links are source-receipt references only.

Preview is advisory without a digest-bound later apply. Unchanged collector no-ops
skip infer/apply without forcing new work/digest checks. Automatic callers omit manual
controls. No privileged cross-run retrieval, permissions or authority is added.
Enrolled repositories retain their existing label and priority schemes. Human
priorities and hold labels constrain updates. Grouping is manual; other repositories
are not enrolled automatically. The portable
[manual skill](../../../scripts/skills/issue-queue-maintenance/SKILL.md) uses an interactive
agent session and existing GitHub access, without a GitHub Actions runner or new
API credential. It preserves each repository's conventions and human priorities.
Check mode is read only; an explicit maintenance request authorizes routine writes.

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

Artifacts carry snapshots/proposals with 14-day retention; repository readers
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
distinct diagnostic artifact captures projected application evidence for exhausted
rejections, including partial-success batches, after fresh exclusive creation. Typed projection excludes unknown
keys and wrong-type subtrees; depth 8, 2,048 nodes, 100 array items, 4,096 characters
per string and a 65,536-byte cap per projection bound work/storage. A batch envelope
is bounded to two MB. It never captures provider response
envelopes, thinking, headers or credential metadata. Application strings remain
untrusted issue/model content within the existing snapshot-reader boundary.
Failure capture cannot convert a rejected proposal into a validated bundle, invoke
the writer, retry the model or erase known/unknown usage. The diagnostic artifact
ID is not exposed to apply; logs and summaries remain metadata only.

The dedicated workspace must authorize the federation rule AND contain the service
account as Workspace Developer. Verify the explicit workspace ID and actual OIDC
subject (which may include immutable IDs); neither follows from a legacy subject
example or workspace rule selection alone.

Producer prompts keep collected IDs exclusively in evidence arrays, including
nested duplicate/group evidence. All rationales and group summaries use normal
prose issue references; scheme-shaped strings/colons without a following space,
mentions, HTML and URLs/links remain excluded from prose. Existing validation is
unchanged and model output is never repaired or normalized. A captured preview's
`issue:59` rationale demonstrated this prompt/validator mismatch; its normal-prose
counterpart passes offline. The earlier discarded response's cause remains unknown.
Native repository
concurrency serializes up to 100 pending runs without canceling in-progress work.
Daily bounded catchup processes individual issues; symptom grouping runs only by
explicit manual dispatch. Overflow and ambiguous interrupted work require operator
attention. Actual issue events, federation, writes and replay were exercised on
all three repositories. kg-automation also passed manual preview, write and
zero-call unchanged replay. Scheduled catchup is configured;
these intake canaries do not establish that a scheduled run has fired.
