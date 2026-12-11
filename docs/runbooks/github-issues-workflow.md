---
title: GitHub Issues Workflow
doc_type: runbook
audience: agents_and_humans
status: approved
last_updated: '2026-12-11'
revision: v1.0
---

# GitHub Issues Workflow

GitHub Issues is the planning record for all Felix features, bugs, and
infrastructure changes. This runbook covers the full issue lifecycle from
creation to closure.

## Issue anatomy

Every issue has:
- **Title**: `<Type>: <Short description>` (e.g., `Feature: Remote diagnostics via WhatsApp`)
- **Type**: GitHub native issue type — Bug, Feature, Task (infrastructure,
  maintenance, migration), Documentation, Research, RFC or Debt. Kind lives
  here, never in a label.
- **Priority label**: Exactly one of `P0`–`P3` once triaged
- **Area label**: One or more domain labels (e.g., `area/ea`, `area/infrastructure`)
- **Optional** `status/*` and `spec/*` labels — see the
  [label taxonomy](label-taxonomy.md)
- **Milestone**: The capability cluster this issue belongs to
- **Body**: The spec — written using the appropriate issue template

Issues carrying `status/needs-triage` (or no priority label) are untriaged.
Assigning a priority and removing `status/needs-triage` is the triage decision.

## Creating an issue

### Via GitHub UI (preferred for feature/RFC creation)

Go to https://github.com/kentonium3/kg-automation/issues/new/choose
and select the appropriate template. Templates are at `.github/ISSUE_TEMPLATE/`.

### Via gh CLI

Post the issue as a JSON body through `gh api`; this is the form the Felix
filers use, and it works on office2's gh 2.45, which has no `gh issue create
--type`:

```bash
gh api -X POST repos/kentonium3/kg-automation/issues --input - <<'JSON'
{
  "title": "Bug: <description>",
  "body": "## Summary\n...",
  "labels": ["P1", "area/task-intel"],
  "type": "Bug"
}
JSON
```

`type` takes the issue type name (Feature, Bug, Task, ...). To set a
milestone, add `"milestone": <number>` (the milestone's number, not its
title). Labels named here must already exist: REST issue creation silently
creates any unknown label, so a typo becomes a new label.

On a newer gh (e.g. the 2.100 on office4), `gh issue create --type Bug
--label "P1,area/task-intel" ...` does the same.

### Via WhatsApp (once F022 is live)

Dictate the issue description to Felix. Felix will propose labels,
milestone, and issue type, then create the issue on confirmation.

## Triage

New issues arrive with `status/needs-triage` from the template default (and
the issue type the template sets). Triage assigns the priority:

1. Read the issue body
2. Confirm the issue type and area/ label(s)
3. Assign to the appropriate milestone
4. Add the priority label (`P0`–`P3`) and remove `status/needs-triage`
5. Add to the Felix Roadmap project board

Adding `P1` or `P2` to a Feature or Task issue moves `spec/brief` to
`spec/pending` automatically (Spec Lifecycle Labels workflow).

```bash
# Relabel (gh 2.45 on office2 lacks --type; use `gh api` there to set a type)
gh issue edit <number> \
  --repo kentonium3/kg-automation \
  --add-label "P1" \
  --remove-label "status/needs-triage"

# Assign milestone
gh issue edit <number> \
  --repo kentonium3/kg-automation \
  --milestone "EA-Calendaring"
```

## Finding the next work item (Claude Code)

```bash
# Find highest priority open features in active milestone
gh issue list \
  --repo kentonium3/kg-automation \
  --label P1 \
  --search "type:Feature" \
  --state open \
  --limit 5 \
  --json number,title,body,labels,milestone

# Find all P1 items across types
gh issue list \
  --repo kentonium3/kg-automation \
  --label P1 \
  --state open \
  --json number,title,labels,milestone
```

Read the full issue body before starting — it is the spec.

## Issue body as spec

The issue body replaces the old `docs/func-spec/F0NN_*.md` files.
The body follows the template structure:

- **Feature issues**: Executive summary, problem statement, study these
  files first, assumptions, functional requirements with acceptance
  criteria checkboxes, out of scope, architecture impact, constitutional
  compliance
- **Research issues**: Research purpose, research questions (RQ-X) with
  acceptable answer forms, known sources, evaluation criteria (if
  comparative), expected outputs, success criteria including downstream
  readiness
- **Bug issues**: Summary, reproduction, expected vs actual, root cause,
  suggested fix, success criteria
- **RFC issues**: Question, options, recommendation, decision record
- **Infra issues**: Summary, risk tier, services affected, pre-flight,
  rollback, verification

GitHub tracks checkbox completion percentage automatically — this is the
progress indicator replacing success criteria checklists in old func-specs.

## Closing an issue

Close when the implementing PR is merged:

```bash
gh issue close <number> \
  --repo kentonium3/kg-automation \
  --comment "Resolved in <commit-hash>. <Brief note on what was done.>"
```

For RFC issues, record the decision in the Decision record section before
closing:

```bash
gh issue edit <number> \
  --repo kentonium3/kg-automation \
  --body "<updated body with decision record filled in>"
gh issue close <number> --repo kentonium3/kg-automation
```

## Project board

The Felix Roadmap project at https://github.com/users/kentonium3/projects/1
provides three views: Board (by milestone), Table (by priority), Roadmap.

Add an issue to the project after creation:

```bash
# List projects (prefix clears Claude Code's token, falls through to keyring)
GITHUB_TOKEN= gh project list --owner kentonium3

# Add issue to project
GITHUB_TOKEN= gh project item-add 1 \
  --owner kentonium3 \
  --url https://github.com/kentonium3/kg-automation/issues/<number>
```

Note: Claude Code injects a `GITHUB_TOKEN` with `repo` scope only — it
lacks `project` scope. The `GITHUB_TOKEN=` prefix clears it for that
command so `gh` uses the keyring token (from `gh auth login`) which has
the required scopes. See `docs/runbooks/repo-governance.md` for details.

## Issue templates reference

| Template | Use for | Issue type | Default labels |
|----------|---------|------------|----------------|
| feature.md | New capabilities (software-dev missions) | Feature | status/needs-triage, spec/brief |
| research.md | Investigations that must complete before a feature can be specced | Research | status/needs-triage |
| bug.md | Defects | Bug | status/needs-triage |
| rfc.md | Design decisions | RFC | status/needs-triage |
| infra.md | Infrastructure changes | Task | status/needs-triage, spec/brief |
| docs-debt.md | Documentation gaps or outdated content | Documentation | status/needs-triage |

Templates enforce consistent structure. The `config.yml` disables blank
issues — all issues must use a template.

### Choosing between feature and research templates

Use **feature** when the work produces code, config, or infrastructure
changes — the body becomes the input to `/spec-kitty.specify` for a
`software-dev` mission.

Use **research** when the work produces findings and a recommendation
that unblock a subsequent feature — the body becomes the input to
`/spec-kitty.specify --mission research`. Research issues define
research questions (RQ-X) with acceptable answer forms, not functional
requirements (FR-X).

Use **docs-debt** when an audit or review identifies a documentation
gap — these are typically created automatically by the doc-audit
workflows or manually during review.

## Label reference

See `docs/runbooks/repo-governance.md` for the full label taxonomy.
