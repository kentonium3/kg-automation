---
title: Bounded issue-queue reliability repair
doc_type: design
status: approved
audience: agents_and_humans
last_updated: '2026-12-11'
---

# Bounded issue-queue reliability repair

Tracking: [#1207](https://github.com/kentonium3/kg-automation/issues/1207).
Vehicle: kitty-light, Tier 3 hosted logic/workflow change. Separate clone, focused
regressions, independent review, PR and green CI precede the three-repo rollout.
No office2 change, grouping automation, taxonomy migration or broader enrollment.

## Contract

- Preserve literal intraword identifiers such as `for_review`; reject actual
  unsafe prose, links, mentions, control characters and prohibited diagnosis.
- Constrain generated evidence IDs to the actual bounded request context. Keep
  deterministic target-citation, uniqueness, scope and authority checks mandatory.
- At most one fresh regeneration per issue, only when the existing call ceiling
  can also fund every remaining target's base work. Do not raise policy budgets,
  starve later targets, retry ambiguous provider calls, or silently repair citations.
- An exhausted classification/organization rejection produces a validated
  `rejections` record, not a successful abstention or completed receipt. Its entire
  issue decision is discarded; valid sibling decisions remain applicable. Keep
  exactly one validated decision or rejection for every eligible target.
- A rejection record is `{issue, error_code, stage}` with fixed safe enums and
  no model prose. Optional detailed projected evidence stays in private artifacts.
  Infrastructure/authentication/unknown-call failures remain hard failures.
- Suppress unchanged exhausted targets for 72 hours using a small Actions cache
  checkpoint keyed by caller repository and immutable runtime revision. Match
  issue fingerprint and policy hash; changed evidence/policy/runtime and explicit
  manual dispatch bypass it. Cache contains no issue prose or credentials and is
  safe for public-repository cache access. Invalid/expired cache cannot grant write authority or
  suppress indefinitely. Never create a public failure/no-op issue comment.
- Preserve pending-intent recovery independently of inference cooldown. Preserve
  the original collection snapshot and freeze the prior cache in its handoff so
  all jobs validate against the same target scope. Save new rejection state only
  for subsequent runs. Grouping stays on its existing explicit manual path.
- Report partial work and rejection counts in safe summaries. Apply valid sibling
  work; if every eligible target is rejected, surface failure after the writer's
  pending recovery opportunity. No completed receipt is written for a rejection.
- Retain rejected diagnostic artifacts for 14 days, including partial successes;
  use finite safe error codes for other boundaries rather than raw exception text.
- Visible issue comments explain actual type/label/priority changes and new links,
  without ticket summaries or unchanged-state recaps. Keep hidden authenticated
  recovery/ownership/provenance receipts intact. No new comment for a no-op.

## Verification and rollout

Regress exact underscore failure, invalid evidence, budget-aware regeneration,
valid siblings beside a rejection, rejection checkpoint expiry/invalidation,
no rejection receipts, concise change-only comments, and pending recovery. Run the
issue-queue suite and required CI, then independent security/authority review.

Publish reviewed shared code first while existing callers retain their old pins.
Prepare caller PRs for agent-bus, kg-automation and rrule-go using one immutable
tested revision. Operator-updated Anthropic `job_workflow_ref` claims must match
that revision before caller activation. Preview real queue work before application;
read back actual changes and comment text. Preserve manual grouping and label sets.

Completed December 11: shared PR 1208 and caller PRs agent-bus 165,
kg-automation 1209 and rrule-go 32 merged after review/green CI and operator claim
updates. All three actual preview/apply/replay paths passed; each applied one
issue change and each replay made zero calls/writes. The operations runbook and
JSON enrollment record retain exact run IDs. The empty rrule-go queue used one
explicitly identified verification issue, now closed. Automatic intake is enabled
for all three; grouping remains manual. Observed comments are change-focused, with
minor retained-label/type wording left as an incremental prompt refinement.
