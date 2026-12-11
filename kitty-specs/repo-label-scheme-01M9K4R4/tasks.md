# Tasks: Repo label scheme — priority, area, status and spec as separate axes

**Mission**: `repo-label-scheme-01M9K4R4` (kentonium3/kg-automation#1201)
**Planning base / merge target**: `feat/repo-label-scheme`
**Inputs**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/label-migration-cli.md](contracts/label-migration-cli.md), [quickstart.md](quickstart.md), [occurrence_map.yaml](occurrence_map.yaml)

The live rollout (create, rename, plan, Kent's review, apply, verify, delete, re-enable, probe) is an operator step after the PR merges (plan.md, Live rollout). No WP writes labels on the real repository.

## Why two WPs (lead ruling, 2026-12-11)

The first draft had six WPs (taxonomy; migration helper; workflows and config; doc-audit; Felix filers; docs and guard), chained serially. `finalize-tasks --validate-only` reported it would settle the mission to `lanes_with_coord` (six code lanes: lanes split on file ownership, not on dependencies). That topology carries several open defects on the installed build (spec-kitty-qa registry: #7916, #7747, #7759 and others), while ≤ 2 WPs settle to `single_branch`, as in the previous mission (office4-backup-backoff-alert). The six parts are kept, in order, as sections inside the two WPs. Subtasks were consolidated to stay at ≤ 10 per WP.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | Capture current labels; write `label-taxonomy.json` | WP01 | |
| T002 | Loader `scripts/repo_labels/taxonomy.py` + tests | WP01 | |
| T003 | `gh api` client with pacing/backoff + in-memory fake | WP01 | |
| T004 | `create-labels`, `rename-labels` | WP01 | |
| T005 | `plan` (dry run) | WP01 | |
| T006 | `apply` (saved plan, one PATCH per item, resumable) | WP01 | |
| T007 | `verify`, `delete-retired` | WP01 | |
| T008 | Migration tests | WP01 | |
| T009 | Spec Lifecycle: promotion by type, cleanup, closed skip, reconcile, priority sync | WP02 | |
| T010 | doc-audit workflows, `issue-queue.json` (+`Task`), issue templates | WP02 | [P] |
| T011 | Catalog and workflow consistency tests | WP02 | |
| T012 | doc-audit driver, helpers, signal source + tests | WP02 | [P] |
| T013 | felix-doc-auditor prompts and skill | WP02 | [P] |
| T014 | Felix filers: `hard_fail.py`, `felix-file-issue.py`, credential health check + tests | WP02 | [P] |
| T015 | Felix agent prompts, skills, remaining mentions | WP02 | [P] |
| T016 | Taxonomy reference doc + agent instructions | WP02 | [P] |
| T017 | Runbooks, governance, architecture docs | WP02 | [P] |
| T018 | Retired-label guard with positive control; sweep to green | WP02 | |

## WP01 — Label taxonomy and migration helper

**Prompt**: [tasks/WP01-migration-engine.md](tasks/WP01-migration-engine.md)
**Goal**: one authoritative taxonomy file with a validating loader, and the migration helper's six commands, safe and resumable, tested on a fake GitHub. Priority P1.
**Independent test**: `python3 -m pytest -q tests/repo_labels`.
**Dependencies**: none.

T001 Capture current labels; write `label-taxonomy.json` (WP01)
T002 Loader + tests (WP01)
T003 `gh api` client + fake (WP01)
T004 `create-labels`, `rename-labels` (WP01)
T005 `plan` (WP01)
T006 `apply` (WP01)
T007 `verify`, `delete-retired` (WP01)
T008 Migration tests (WP01)

Risks: wrong `rename` flags; a label removed without its replacement and type; incomplete pagination; secondary rate limits.

## WP02 — Consumers, docs and retired-label guard on the new scheme

**Prompt**: [tasks/WP02-consumers-docs-guard.md](tasks/WP02-consumers-docs-guard.md)
**Goal**: every workflow, config, template, Felix filer, agent prompt and live doc on the new names; promotion by issue type with a reconcile job; `Task` type; taxonomy reference; guard. Priority P1.
**Independent test**: `python3 -m pytest -q tests/repo_labels tests/issue_queue tests/doc_audit tests/escalation tests/openclaw tests/security scripts/openclaw/observation/tests`.
**Dependencies**: WP01.

T009 Spec Lifecycle (WP02)
T010 doc-audit workflows, issue-queue config, templates (WP02)
T011 Consistency tests (WP02)
T012 doc-audit pipeline + tests (WP02)
T013 felix-doc-auditor prompts and skill (WP02)
T014 Felix filers + tests (WP02)
T015 Felix prompts, skills, remaining mentions (WP02)
T016 Taxonomy reference + agent instructions (WP02)
T017 Runbooks, governance, architecture docs (WP02)
T018 Guard + sweep (WP02)

Risks: promotion trusting payload labels/type; closed-issue churn; history rewritten by accident; agent prompt size caps.
