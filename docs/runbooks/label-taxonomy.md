---
title: GitHub Label Taxonomy (reference)
doc_type: reference
audience: agents_and_humans
status: approved
last_updated: '2026-12-11'
updated_by: repo-label-scheme-01M9K4R4 (#1201 — label scheme split into priority, status, spec, area, closure and tracking axes; kind moved to native issue types)
---

# GitHub Label Taxonomy

The label scheme for `kentonium3/kg-automation`. Each label belongs to exactly
one **axis**; an issue carries at most one label per single-valued axis.

**Authoritative source:**
[`docs/design/architecture/data/label-taxonomy.json`](../design/architecture/data/label-taxonomy.json).
It holds the live label set (name, axis, description, colour), the retired-label
mapping below, and the paths the retired-label guard treats as history. It is
read by `scripts/repo_labels/` (migration helper), by
`tests/repo_labels/test_retired_label_guard.py` (no live file names a retired
label) and by `tests/repo_labels/test_issue_queue_catalog.py` (the issue-queue
config's label catalog agrees with it). When this page and the JSON disagree,
the JSON wins.

## Kind is the issue type, never a label

What kind of work an issue is lives in GitHub's native **issue type**:

| Issue type | Use for |
|---|---|
| Bug | Existing behaviour violates an intended or documented contract |
| Feature | Adds or changes a user-facing capability |
| Task | Planned work that is neither a bug nor a feature: infrastructure, maintenance, migration, chores |
| Documentation | Changes documentation without changing behaviour |
| Research | Gathers evidence to resolve an uncertainty or evaluate options |
| RFC | Proposes a concrete design or policy for decision |
| Debt | Improves internal structure or maintainability, preserving behaviour |

Infrastructure work is a **Task**; `area/infrastructure` keeps the infra signal.
Pull requests have no type; they carry labels only.

Scripts that file issues set the type in the creating call where they can
(`gh api -X POST repos/{owner}/{repo}/issues` with a `type` field, because
office2's `gh` 2.45 has no `gh issue create --type`), or with a REST `PATCH`
right after creation. Untyped issues are classified by the issue-queue
automation.

## Priority — exactly one per prioritised issue

| Label | Meaning |
|---|---|
| `P0` | Critical, blocking active work. Fix now. |
| `P1` | Planned for the current cycle. |
| `P2` | Backlog, after the current cycle. |
| `P3` | Low priority, someday. |

Felix filers apply only `P1` or `P2`; `P0`, `P3` and triage are human
decisions. The Felix Roadmap project's Priority field mirrors the label
(`P0` maps to the field's `P1` option). The mirror is event-driven; to
re-sync every open issue (for example after the workflow was disabled), run
`gh workflow run spec-lifecycle.yml -f job=priority-backfill`.

## Status — optional disposition; remove when it no longer applies

| Label | Apply when | Remove when |
|---|---|---|
| `status/needs-triage` | Classification, priority or labels need review (default on new issues from templates) | Triaged |
| `status/needs-decision` | Waiting on an operator decision or judgment call | Decided |
| `status/blocked` | Blocked on an external or upstream dependency (the issue queue's hold label) | Unblocked |
| `status/deferred` | Deliberately postponed | Picked up again |
| `status/in-progress` | An automated agent is processing the issue (the doc-auditor's lock) | Processing ends; clear manually if older than 30 minutes |

## Spec lifecycle — spec-kitty readiness

```mermaid
stateDiagram-v2
    [*] --> brief: issue filed (template default)
    brief --> pending: P1 or P2 on an open Feature/Task issue (automatic)
    brief --> ready: body meets the template (manual)
    pending --> ready: body formalised (manual)
    ready --> [*]: /spec-kitty.specify
    state "spec/brief" as brief
    state "spec/pending" as pending
    state "spec/ready" as ready
```

- `spec/brief` — captured, not yet structured for spec-kitty.
- `spec/pending` — added by the Spec Lifecycle Labels workflow when `P1` or
  `P2` lands on an **open** issue of type **Feature** or **Task** that has
  neither `spec/pending` nor `spec/ready`; `spec/brief` is removed. A daily
  reconcile job applies the same rule to issues whose type was set after
  their priority. Bug, Debt, RFC, Research, Documentation and untyped issues
  are never promoted. Closed issues are never touched.
- `spec/ready` — applied by a human when the body meets the template; the
  workflow then removes `spec/pending` and `spec/brief`. Required before
  `/spec-kitty.specify`.

## Area — subsystem; one or more

`area/biz-ops`, `area/content`, `area/docs`, `area/ea`, `area/felix-core`,
`area/infrastructure`, `area/security`, `area/task-intel` (Vikunja, task
enrichment, the escalation engine), `area/tooling`. There is no
`area/escalation`; escalation work is `area/task-intel`.

## Closure — why an issue closed without the work

`wontfix` (obsolete, permanently deprioritised, not a fit, not a real issue)
and `duplicate`.

## Tracking — automation and upstream markers

`doc-audit` (gates the doc-audit driver's signal source),
`audit-pending-approval`, `audit-approve`, `audit-reject`, `audit-skip`,
`ci-failing`, `spec-kitty`, `upstream-filed`, `upstream-pr-submitted`,
`upstream-pending-release`, `upstream-released`.

## Retired labels (for reading history)

These names were retired on 2026-12-11 (#1201). Historical records — mission
artifacts, diagnostics, research, ADRs, baselines — keep them. Each old label
maps to the new labels shown, plus the issue type it implied.

| Old label | New labels | Implied issue type |
|---|---|---|
| `P0-bug` / `P1-bug` / `P2-bug` / `P3-bug` | `P0` / `P1` / `P2` / `P3` | Bug |
| `P1-feature` / `P2-feature` / `P3 - feature` | `P1` / `P2` / `P3` | Feature |
| `P0-infra` / `P1-infra` / `P2-infra` | `P0` / `P1` / `P2` | Task |
| `P1-debt` / `P2-debt` / `P3-debt` | `P1` / `P2` / `P3` | Debt |
| `P1-rfc` / `P2-rfc` | `P1` / `P2` | RFC |
| `P3-candidate`, `status:triage` | `status/needs-triage` | — |
| `status:blocked` | `status/blocked` | — |
| `status:in-progress` | `status/in-progress` | — |
| `status:judgment-required` | `status/needs-decision` | — |
| `spec: brief` / `spec: pending` / `spec: ready` | `spec/brief` / `spec/pending` / `spec/ready` | — |
| `won't fix` | `wontfix` | — |

The retired-label guard fails CI if any live file names one of these. To add a
historical location, extend `historical_paths` in the taxonomy JSON.

## Related

- [GitHub Issues Workflow](github-issues-workflow.md) — issue lifecycle, templates, triage, project board
- [Repository Governance](repo-governance.md) — git workflow, milestones, issue management
- [Issue queue agents operations](issue-queue-agents.md) — the automation that classifies issue types
