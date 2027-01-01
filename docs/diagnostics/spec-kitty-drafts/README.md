---
title: Spec-Kitty Parked Upstream Drafts
doc_type: reference
status: active
id: spec-kitty-drafts
level: reference
audience: agents_and_humans
owners: [kent]
last_validated: 2026-12-31
version: "1.0"
---

# Spec-Kitty Parked Upstream Drafts

Upstream reports about spec-kitty (and sibling tooling) faults wait here until Kent reviews them.
Agents draft; they do **not** post (Kent, 2026-12-31, kentonium3/kg-automation#1285). For these
reports this replaces the 2026-11-30 scoped-autonomy permission to publish without review. The rule
is `.agents/rules/cross-repo-standing-rules.md` § "Spec-kitty workflow faults"; the procedure is
step 5 of [the fault protocol](../../runbooks/spec-kitty-workflow-fault-protocol.md).

## What goes here

One file per upstream artifact: a new issue, a new issue that references a closed one, or a
recurrence comment on an open issue. Write it from the usual templates:
[new report](../spec-kitty-bug-report-external-template.md) or
[comment](../spec-kitty-upstream-comment-template.md). Include the evidence, the diagnosis, the
workaround applied, and any hand-edit of workflow state with its before and after (fault protocol,
step 3a).

## Public copy

**kg-automation is a public repository**, so a draft is visible as soon as it is committed, before
Kent has reviewed it. Write every draft as public copy: no secrets, no private repository names,
paths or content. Keep the raw evidence in the mission record and summarise it here.

## Naming

`<YYYY-MM-DD>-<slug>.md` — the date the fault was captured and a short kebab-case slug for the
symptom, e.g. `2026-12-31-spec-commit-drops-path.md`. A recurrence comment names the upstream issue
it is for (`owner/repo#number`) in its first line.

## The register row

Every draft has a row in [the register](../spec-kitty-issues.md). Its upstream column reads
`Not filed (target <owner/repo>; draft parked for Kent's review)` with a link to the draft, or, for
a recurrence comment, the existing `owner/repo#number` plus "comment draft parked for Kent's review".
Register rows need no review.

## Landing a draft

From any repo, land the draft and its register row through a **separate kg-automation worktree and
branch plus a PR**, never a push to `main`. The kg-automation lead merges it. Keep working on your
own task meanwhile.

## After Kent approves

File the draft per [the reporting runbook](../../runbooks/spec-kitty-bug-reporting.md) (*Filing as
a user*: no type, labels, priority, milestone or status). Then update the register row with the
upstream `owner/repo#number`, clear the parked status, and delete the draft file in the same commit.
The git history keeps it.
