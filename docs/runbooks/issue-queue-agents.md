---
title: Issue queue agents operations
doc_type: runbook
status: approved
last_updated: '2026-12-14'
---

# Issue queue agents operations

The shared runtime is enabled on agent-bus, kg-automation and rrule-go. All three
passed actual issue-event processing and replay checks; kg-automation's event
passed on attempt two after reducing its comparison window to fit the existing
input budget. Grouping is operator initiated in all three repositories.
See the [architecture](../design/architecture/issue-queue-agents.md) and
[CLI reference](../../scripts/issue_queue/README.md).

## Current operation

New, reopened and title/body-edited issues trigger per-issue maintenance. Daily
catchup is configured at 04:17 UTC; the current four-call budget permits at most
two issues per catchup run. This is a gradual backlog pass, not a claim that all
open issues have been reviewed. Scheduled execution was subsequently reviewed for
December 3–10; recurring validation failures are tracked in
[#1207](https://github.com/kentonium3/kg-automation/issues/1207).

The repository's label scheme is the [label taxonomy](label-taxonomy.md); the
queue's triage label is `status/needs-triage` and its hold label `status/blocked`
(#1201). Human priorities are preserved. All three repositories use runtime
`5556f47c6f6dbf3e49c72c01c70f318f9fb59394`, including numeric cursor pagination.
The input budget remains 150,000 characters. Optional closed comparisons, then
optional open comparisons, are trimmed at collection and actual request preparation;
omitted coverage is explicit. Full target evidence and policy remain intact, and
irreducibly oversized targets still fail before paid inference.

Actual intake evidence: [agent-bus](https://github.com/kentonium3/agent-bus/actions/runs/46962876907),
[rrule-go](https://github.com/kentonium3/rrule-go/actions/runs/46962707473), and
[kg-automation attempt 2](https://github.com/kentonium3/kg-automation/actions/runs/46973189154/attempts/2).
Synthetic fixtures were closed after verification. These runs verify administration,
not a diagnosis of product defects or exhaustive duplicate coverage.

## December 14 bounded reliability follow-up

[#1221](https://github.com/kentonium3/kg-automation/issues/1221) was published in
shared PR #1222 and caller PRs agent-bus #185, kg-automation #1223 and rrule-go #37.
Independent review, all 518 queue/retired-label checks, and full Python 3.12/3.13 CI
passed before activation. A test-only fixture correction left the reviewed runtime
and operator-authorized federation revision unchanged.

| Repository | Live application | Unchanged replay |
|---|---|---|
| agent-bus | [49410508898](https://github.com/kentonium3/agent-bus/actions/runs/49410508898) | [49410936851](https://github.com/kentonium3/agent-bus/actions/runs/49410936851) |
| kg-automation | [49410494008](https://github.com/kentonium3/kg-automation/actions/runs/49410494008) | [49410948829](https://github.com/kentonium3/kg-automation/actions/runs/49410948829) |
| rrule-go | [49410513673](https://github.com/kentonium3/rrule-go/actions/runs/49410513673) | [49410959455](https://github.com/kentonium3/rrule-go/actions/runs/49410959455) |

Each live run changed one issue. kg-automation #1185 and #1186 both passed the
historical-receipt check: #1185 needed no change and #1186's type changed to Task.
Both existing label sets, including P2 priorities, were preserved. Temporary
documentation canaries agent-bus #190 and rrule-go #39 retained P3 and had only
their triage labels removed; their comments state that rationale briefly.

Replays of completed work (#190, #1186 and #39) skipped inference/apply with zero
model calls. Independent readback confirmed unchanged issue metadata and comment
IDs, timestamps and contents across all four observed issues. Actual artifact
timestamps confirm 14-day retention. The canaries were closed after verification.
Eight model calls cost an estimated $0.0184317; provider billing is authoritative.

Comparison pruning reports incomplete coverage and never truncates target evidence.
Completed history from another policy cannot grant new priority authority; pending
operations still validate against current policy. Closed abstentions skip without
writes, while stale mutation proposals still fail. Budgets, label schemes and
manual grouping are unchanged; no additional repositories were enrolled.

## December 11 reliability rollout

The [#1207](https://github.com/kentonium3/kg-automation/issues/1207) reliability
rollout was verified on December 11 after independent review, full Python 3.12
and 3.13 CI, green caller CI and operator-updated federation claims.

| Repository | Live preview | Applied and read back | Unchanged replay |
|---|---|---|---|
| agent-bus | [48829623328](https://github.com/kentonium3/agent-bus/actions/runs/48829623328) | [48830186368](https://github.com/kentonium3/agent-bus/actions/runs/48830186368) | [48830842857](https://github.com/kentonium3/agent-bus/actions/runs/48830842857) |
| kg-automation | [48829637938](https://github.com/kentonium3/kg-automation/actions/runs/48829637938) | [48830199779](https://github.com/kentonium3/kg-automation/actions/runs/48830199779) | [48830858396](https://github.com/kentonium3/kg-automation/actions/runs/48830858396) |
| rrule-go | [48829652860](https://github.com/kentonium3/rrule-go/actions/runs/48829652860) | [48830213943](https://github.com/kentonium3/rrule-go/actions/runs/48830213943) | [48830869990](https://github.com/kentonium3/rrule-go/actions/runs/48830869990) |

Each apply changed one issue and preserved its existing priority. The old
kg-automation rejection case, issue 710, also passed without a no-op comment.
Replays skipped inference/apply with zero model calls and unchanged comment IDs
and timestamps. rrule-go had no open issues, so its clearly named verification
issue 33 was closed afterward; automatic intake is enabled on all three repos.
Actual artifact timestamps confirm 14-day retention. The verification used 24
model calls, estimated at $0.0691052; provider billing remains authoritative.

Comments are shorter and focused on metadata changes. Some model rationales still
mention a retained label or type; that minor wording refinement is recorded rather
than claiming a stricter semantic guarantee than the observed output supplies.

Strict evidence and authority checks remain while exhausted per-issue rejections
are isolated. Each eligible target has one validated decision or separate rejection
record; invalid targets never become successful abstentions or completed receipts.
Valid sibling work can proceed. If every target rejects, the writer first gets its
pending-recovery opportunity, then the run surfaces failure. Infrastructure,
credential acquisition and ambiguous provider-call failures remain hard failures.

Evidence IDs are constrained to the actual bounded request context and still
pass local required-target, uniqueness and scope checks. At most one fresh
regeneration per issue may use existing spare call capacity, reserving base work
for remaining targets and the next stage. Budgets do not increase. No evidence is
silently repaired, no ambiguous paid call is repeated, and grouping stays manual.

A small Actions cache checkpoint suppresses an unchanged exhausted target for
72 hours. It contains only public-read-safe bounded hashed metadata and is scoped
by repository and immutable runtime revision; it is not confidential storage or
write authority. Target evidence, policy or runtime changes invalidate it;
organizer failures also invalidate on changed comparison context. Expiry and
explicit manual dispatch allow retry. The original cache is frozen into the
collection handoff for consistent current-run scope; newly recorded state affects
subsequent runs. Pending receipt recovery does not depend on this cooldown.

Visible comments explain only actual type/label/priority changes and new links,
without restating the ticket or unchanged metadata. New no-op/abstaining decisions
create no comment. Hidden authenticated recovery/provenance data remain intact;
existing pending intents still reconcile normally. Successful no-ops without a
receipt can be reconsidered later. All run artifacts retain diagnostics for
14 days, including rejection evidence from partial-success batches.

Review, CI, updated exact workflow pins and corresponding operator-updated
Anthropic `job_workflow_ref` claims precede activation. Then preview and verify
real queue work in agent-bus, kg-automation and rrule-go. Preserve the existing
label schemes and manual grouping; other repos remain outside this rollout.

## Manual private-repository maintenance

Use the portable [issue-queue-maintenance skill](../../scripts/skills/issue-queue-maintenance/SKILL.md).
It uses the current Codex or Claude session and authenticated GitHub access. It
does not run Actions, exchange OIDC tokens, or require another API key. Current
agent usage limits and charges still apply. The hosted `infer` command remains
Actions-OIDC-only; this skill is a separate interactive path, not a local mode for it.

Copy `scripts/skills/issue-queue-maintenance/` to the host's shared skill directory
`~/.agents/skills/`. For Claude Code, link that folder from
`~/.claude/skills/issue-queue-maintenance`. The skill is self-contained; it does not
require a clone of each target repository or a configured hosted caller.

Examples:

- “Use $issue-queue-maintenance to check up to ten pending issues in OWNER/PRIVATE-REPO.”
- “Use $issue-queue-maintenance to maintain issues 12 and 18 in OWNER/PRIVATE-REPO.”
- “Use $issue-queue-maintenance to group these selected symptom reports.”

Check defaults to read only; maintain/apply authorizes the routine administrative
writes for the named target and batch. Grouping is always explicit. Private plans
and issue evidence stay private, and unchanged sweeps produce no comment spam.

Observe costs in the infer job's numeric usage and dated estimate, then compare
with the Anthropic workspace console. Preview/apply repeat proposal usage; do not
count it again. Recorded verification so far totals 40 calls, estimated USD 0.1144064;
the provider's billing is authoritative.

## Enroll one repository

1. Review its issue types, labels, priority rubric and hold convention. Create
   those catalog entries separately; the agents never create labels or types.
2. Add `.github/issue-queue.json`, following the strict policy contract in
   `scripts/issue_queue/policy.py`. Set `enabled: false` initially. Supply the exact
   repository identity, permitted native types, label descriptions,
   `classifier_labels`, `priority_labels` with actionable definitions,
   `triage_label`, `hold_label`, `bot_login: github-actions[bot]`, fixed model
   `claude-haiku-5-5`, and all bounded `limits`. Unrecognized policy fields fail.
3. Add a repository caller pinned to the reviewed shared commit. Configure nonsecret
   federation IDs as repository variables. Select one dedicated Anthropic
   workspace and its service account. Restrict the federation rule to the exact
   repository, owner, default branch and pinned reusable workflow identity.
   Validate the actual `sub` and `job_workflow_ref` claims in GitHub OIDC/provider
   history before enabling inference. Do not assume a legacy name-only subject:
   GitHub may include immutable owner/repository IDs in the subject. A ref
   restricted rule requires default-branch runs; issue events need to be checked
   against that actual subject. No identity wildcard is needed. Separately open
   Anthropic Console **Service accounts → Add to workspace**, and make the service
   account a **Workspace Developer** in the selected dedicated workspace. Rule
   authorization for a workspace does not create this service-account membership.
4. Run a read-only federation canary without logging tokens or response bodies.
   Keep `ISSUE_QUEUE_AUTOMATION_ENABLED=false`, enable the bounded policy on the default branch,
   and dispatch with `apply_changes: false`. Review private artifacts and the
   aggregate preview summary. Perform a small manual write canary only when that
   preview is acceptable, verify actual state and receipts, then repeat it to
   confirm no duplicate writes or paid unchanged calls.
5. Set `ISSUE_QUEUE_AUTOMATION_ENABLED=true` only for the intended caller, then
   verify an actual issue-event canary. Restore false if it fails.
   Keep inherited unrelated workflows disabled.
   Expand to other repositories only after reviewing pilot evidence and costs.

Generic caller (replace every placeholder; never commit tokens):

```yaml
name: issue-queue
on:
  issues:
    types: [opened, edited, reopened]
  schedule:
    - cron: '17 7 * * *' # catchup only
  workflow_dispatch:
    inputs:
      mode:
        type: choice
        options: [catchup, group]
        default: catchup
      apply_changes:
        type: boolean
        default: false
      takeover:
        type: boolean
        default: false
      issues:
        type: string
        default: ''
      expected_actions_digest:
        type: string
        default: ''
permissions: {}
jobs:
  queue:
    if: >-
      ${{ github.ref == 'refs/heads/main' &&
          (github.event_name == 'workflow_dispatch' ||
           vars.ISSUE_QUEUE_AUTOMATION_ENABLED == 'true') }}
    permissions:
      contents: read
      issues: write
      id-token: write
    uses: kentonium3/kg-automation/.github/workflows/issue-queue-reusable.yml@FULL_REVIEWED_COMMIT_SHA
    with:
      mode: ${{ github.event_name == 'issues' && 'event' || inputs.mode || 'catchup' }}
      issue: ${{ github.event.issue.number || 0 }}
      issues: ${{ inputs.issues || '' }}
      expected_actions_digest: ${{ inputs.expected_actions_digest || '' }}
      apply_changes: ${{ github.event_name != 'workflow_dispatch' || inputs.apply_changes }}
      takeover: ${{ github.event_name == 'workflow_dispatch' && inputs.takeover || false }}
      anthropic_organization_id: ${{ vars.ANTHROPIC_ORGANIZATION_ID }}
      anthropic_federation_rule_id: ${{ vars.ANTHROPIC_FEDERATION_RULE_ID }}
      anthropic_service_account_id: ${{ vars.ANTHROPIC_SERVICE_ACCOUNT_ID }}
      anthropic_workspace_id: ${{ vars.ANTHROPIC_WORKSPACE_ID }}
      anthropic_expected_scope: workspace:developer
```

The caller grants a ceiling; each reusable job reduces it. The narrower documented
inference scope can be used when available. Where the console offers only
`workspace:developer` or `org:admin`, explicitly accept developer access to one
dedicated workspace. Never select org admin. Prefer an explicit workspace ID
verified from the selected workspace's settings. The optional ID may be omitted
when the rule selects exactly one workspace, but membership is still required.
Federation config values
are not credentials; keep actual pilot identifiers and issue content private.

For the first preview, use a manual dispatch on the default branch with policy
enabled, `apply_changes: false`, `takeover: false`, and the automation variable false.
The sample writes on issue/schedule events only when that variable is true.

## Observe and control

For a manual reviewed batch, dispatch a bounded comma-separated `issues` list in
catchup/group mode with `apply_changes: false`. Copy its `actions_digest` and supply
that exact 64-character lowercase-hex value as `expected_actions_digest` for apply
of the same targets. Invalid format/nonmanual controls fail before inference. A
valid but different digest permits inference/read-only preparation, then refuses
all writes with the current digest and `actions_digest_mismatch: true`. A fresh
independent preview does not approve newly inferred effects without this guard.
Explainable bot prose can vary; actual new-parent content and each member's reserved
group-or-retained-other-parent outcome are digest-bound. Own partial attachments and
authenticated lost-parent discovery preserve the original intended outcome.
Unparented/already-at-destination states share that outcome regardless of who
established the matching destination. A different retained-parent identity or
group-versus-retained outcome requires a fresh reviewed action set.

Classification capacity is `min(max_targets, max_calls // 2)` and rotation uses that
stride; grouping keeps `max_targets`. Preserve original snapshots for pending
recovery. Optional trusted `type_definitions` exactly covers configured names with
bounded 1000-character meanings; absence preserves policy/hash compatibility and
supplies only established six-type fallback meanings. Research gathers evidence
before choosing a remedy; Debt is concrete behavior-preserving cleanup; a violated
known contract remains Bug. Fitting area/platform labels are retained on evidence,
while wrong scope labels remain correctable. No keyword or issue-ID rule or type
freeze is used. These instructions are guidance, not deterministic accuracy.

The writer prepares the whole batch without mutations, checks effective actions,
then executes those exact rows with existing live safety/recovery checks. Matching
digest does not waive holds, human priority, stale source, permissions or uncertain
pending outcomes. Verified own metadata changes can advance only exact later
duplicate reservations; external edits remain conflicts. Duplicate links are
source-receipt references, not reciprocal comments on comparison issues. An unchanged
collector no-op skips inference/apply without forcing a new digest check. Automatic
callers keep manual controls empty. No cross-run artifact lookup or added permission
is introduced. Only the three named repositories are enrolled; extending automatic
execution to other repositories is a separate operator decision. office2 is unaffected.

The classifier sets native type and approved labels, then removes the triage
label only after verified classification. The organizer handles priority and
duplicate links without closing issues. Grouping is operator initiated,
requires at least three unheld issues, reuses matching parents and never claims
root cause. Human priority overrides, unrelated labels and existing parents are
protected. Actual changes have a short bot-owned receipt with change rationale;
new no-op decisions do not create comments in the pending update.

Every hosted intent records immutable origin provenance in the authenticated
receipt before mutations: exact repository, shared workflow repository/revision,
run ID and run attempt. The CLI derives these from trusted GitHub context and the
verified original handoff, never issue text or model output. The pending update
keeps run identity in hidden receipt data rather than visible comment boilerplate.
Recovery preserves origin and all
subsequent resumption attempts in encounter order, saving/read-checking the new
attempt before mutations. At most 16 distinct resumptions are supported per
pending intent; exhaustion fails visibly before further writes and requires
reviewed recovery, not history deletion. Same run/attempt with a different revision
is contradictory; a rerun of an older run with a new attempt is valid.

A fresh decision after completed work starts a new origin and recovery budget;
ordinary issue edits do not accumulate toward the pending-intent bound. Current
intent provenance is retained in the current receipt. Previous completed intent
versions are subject to GitHub's comment edit history (original plus latest 99
edits), not an unlimited audit archive. See
[GitHub comment history](https://docs.github.com/en/communities/moderating-comments-and-conversations/tracking-changes-in-a-comment).

Runs serialize per repository with `queue: max` and cancellation disabled. GitHub
retains at most 100 pending runs; overflow or manually canceled runs require an
explicit retry. Daily catchup repairs missed per-issue work, not missed grouping.
Retry a canceled manual group by dispatching `mode: group`. Catchup is
bounded, so inspect repeated limit failures instead of assuming the queue drained.

Artifacts contain issue context and model proposals. Repository readers can
access run artifacts; on public repositories that includes public readers. The
snapshot, validated bundle and optional rejected-proposal diagnostics share this
readership boundary. Only the collector's
runtime is executable. All downloads use exact same-run artifact IDs and fail on
digest mismatch. The pending reliability update retains all run artifacts for
14 days; the listed old caller pins still use one-day retention until replaced.
Copy evidence needed beyond retention to an appropriately restricted location.
Never attach private artifacts to a public
tracking issue. Summary output contains counters and numeric usage, not content.

Each job times out (3/9/3 minutes, at most 15 minutes of job execution). A timeout,
API ambiguity or stale state is a failure requiring review; it is not a completed
classification. The runtime checks live state and authenticates receipt ownership
before writes. Ordinary retries reconcile matching pending intents where safe.

### Diagnose inference acquisition failures

Read the fixed `error_code`, derived `error_stage` and optional integer
`http_status` in the aggregate log or step summary. The
[CLI diagnostic table](../../scripts/issue_queue/README.md) lists the finite
categories. An HTTP rejection, a returned-token validation failure and invalid
local configuration are separate categories; none alone proves the underlying
provider cause. Unknown errors remain `inference_failed`. Never enable raw HTTP
or exception logging to investigate: URLs, bodies, headers and token values are
deliberately excluded. Preserve the failed run and its numeric usage before
retrying. Malformed/deeply nested JSON also fails through this sanitized path.

When publishing a diagnostics/runtime revision, update the caller to its exact
reviewed shared commit and replace only that SHA in the provider rule's exact
`job_workflow_ref` claim. The previous pinned rule cannot authorize a different
workflow SHA. Keep repository/owner IDs, default-branch claims, dedicated workspace,
scope and token lifetime restrictions intact. After the operator confirms the
saved pin, dispatch one default-branch manual preview with `apply_changes: false`.
Do not claim authentication or full pilot success from local fixtures. The original
public preview failed before any Messages calls; its specific cause was unverified.

### Diagnose rejected application proposals

Candidate prose validation preserves intraword identifiers such as `for_review`
while rejecting unsafe or rewritten markup across classifier/organizer/duplicate
rationales and group rationale/summary fields. Stricter URL checks and literal
diagnostic-phrase bans remain, including in disclaimers. Prompts ask for short
change rationale rather than ticket summaries, preferably at most 200 characters;
summary preference is 80 and hard limits remain 500/120. Old authenticated receipts
retain authority/recovery compatibility. The runtime may make one fresh regeneration
per issue only within existing spare call capacity; it never silently repairs a
candidate or loosens evidence validation. Exhausted targets receive separate
rejections and cooldown, not completed receipts. Valid siblings can proceed.

A `ProposalError` follows a successful response parse but rejected application
validation, or a trusted handoff/bundle validation failure. Read its fixed
`error_code` and `error_stage`; preserve the failure's numeric usage. A known paid
response remains counted even when validation fails. A code describes the failed
predicate, not the model's root cause. Do not weaken validation or retry blindly.

The reusable workflow opts into a separate `issue-queue-rejected-proposal-…`
artifact whenever this invocation creates fresh evidence, including partial-success
batches. In the pending update it is retained for 14 days and is never supplied
to the writer. Download it within
the existing snapshot-reader boundary; public-run artifacts can be read by public
repository readers. Do not publish private repository evidence in shared fixtures
or public reports. The envelope is untrusted data, never instructions to execute.

It includes fixed diagnostics, minimal target/evidence identifiers and a projected
application candidate or fixed omission reason. Unknown keys and wrong-type
subtrees are excluded, including credential/provider-shaped subtrees. Depth 8,
2,048 nodes, 100 array items, strings of 4,096 characters and a 65,536-byte JSON
limit bound each projected envelope. Partial batches use a version-2 container of
final failures, capped at the CLI's 2,000,000-byte file limit. Provider envelopes, thinking, HTTP headers and token metadata
are excluded; application text can repeat issue content. Public logs and step
summaries remain metadata only. Optional capture errors cannot erase the primary
failure or usage. Local capture uses `infer --failure-output NEW_PATH`; see the
[CLI contract](../../scripts/issue_queue/README.md) for path isolation requirements.

A later bounded preview captured a rationale beginning `issue:59`, although its
evidence array already cited that issue separately. The unchanged scheme guard
rejects that text; the same rationale with a normal prose reference passes offline.
The three producer prompts now assign collected IDs exclusively to evidence arrays
(including each duplicate/group's evidence), and normal prose to all rationale and
summary fields. Colons without a following space, scheme-shaped strings, mentions,
HTML and URLs/links are prohibited in those prose fields; existing text budgets
remain. The candidate schema additionally limits evidence IDs to the actual bounded
request context while local citation/uniqueness/scope guards remain mandatory.
Neither instruction nor schema permits rewriting evidence. The cause of the earlier discarded response
remains unknown. A new repository enrollment still needs its own preview,
write/replay and actual issue-event verification.

## Interrupted or ambiguous writes

1. Pause automatic intake with `gh variable set ISSUE_QUEUE_AUTOMATION_ENABLED
   --repo OWNER/REPO --body false`. This still permits manual dispatch. To stop
   manual execution too, disable the caller workflow (or set policy
   `enabled: false` on the default branch), and cancel pending/running queue jobs.
   Disabling future runs does not cancel active jobs. Confirm none remain active
   before making manual issue edits. If an active writer cannot be stopped,
   revoke its authority first and wait for its job to terminate.
2. Preserve the authenticated bot receipt, complete issue timeline and current
   native type, labels, relationships and comment URLs/IDs. Preserve the original
   snapshot/proposal artifacts, policy/runtime SHAs, workflow/run attempt, safe
   error summary and timestamps. Do not delete or rewrite receipts to hide an
   incomplete operation. Issue-body text or copied marker text is not proof of
   an authenticated bot receipt.
3. Compare the pending intent's expected before/after state and action identity
   with current state and timeline. Check whether a response was lost after a
   successful write, a person changed the issue, or only some writes completed.
   Review every affected child/parent and reciprocal duplicate link, plus the
   human actor and bot comment authorship. Never infer success from a timeout.
4. If current state still matches a supported, unambiguous pending reconciliation,
   restore the policy/workflow and rerun the same supported event/catchup/group
   surface, preserving original history. Observe the verified receipt and state
   before resuming schedules. Use preview first if the effect is unclear.
5. If the writer reports stale or ambiguous intent, leave the workflow paused
   and the evidence intact. This MVP has **no administrative reset or receipt
   repair surface**. Manual takeover intentionally reclassifies completed work;
   it does not override ambiguous pending history. Do not manufacture a success
   receipt, discard history, or repeatedly rerun hoping it clears. Resolve via a
   reviewed runtime fix or a separately designed recovery procedure before
   restarting that issue. A hold label can exclude an issue from ordinary work,
   but does not certify or erase the interrupted operation.

## Costs and rollback

Completed unchanged targets are filtered before paid calls; empty inference needs
no provider authentication. Usage reports calls/input/output per call and unknown
calls even on failure. For `claude-haiku-5-5`, rates checked 2026-11-30 are
$0.10/$0.50 per million input/output tokens for calls with at most 100,000 input
tokens; above that threshold the **whole call** costs $0.50/$2.50. Summaries use
the per-call tier, never an aggregate tier. Unknown usage makes the total estimate
unknown. Apply repeats proposal usage but makes zero new model calls; do not sum
its repeated estimate with infer. Provider console billing is authoritative.
See [official model pricing](https://platform.claude.com/docs/en/models/haiku-5-5/overview).
Track provider spend by dedicated workspace; configure available budget/alert
controls there. GitHub Actions charges, if applicable, are separate.

To stop: disable caller, cancel jobs, set policy disabled and, if needed, disable
the federation rule. Preserve receipts/artifacts first. Revert the caller to a
previous reviewed immutable shared SHA only after checking compatibility with
pending receipts. Rolling back code does not reverse public issue writes. Review
and correct those explicitly, preserving the action history. No office2 deployment,
daemon, static Anthropic key or host backup change is part of this integration.
