# Implementation Plan: Repo label scheme: priority, area, status and spec as separate axes

**Branch**: `kitty/mission-repo-label-scheme-01M9K4R4` → `feat/repo-label-scheme` → PR to `main` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/repo-label-scheme-01M9K4R4/spec.md`

## Summary

Replace kg-automation's combined priority-and-kind labels with separate axes
(plain `P0`–`P3`, `status/*`, `spec/*`, unchanged `area/*`), switch every
workflow, script, agent prompt, template and live document to the new names,
and migrate every open and closed issue and pull request with a tested,
idempotent helper that has a dry run, a change log and a guarded deletion
step. One machine-readable taxonomy file is the single source of truth for
the label set, the old-to-new mapping and the historical allowlist; the
migration helper, the retired-label guard and the issue-queue catalog check
all read it.

## Technical Context

**Language/Version**: Python 3.12 (repo standard; CI runs 3.12 and 3.13); JavaScript inside `actions/github-script@v8` for the workflow edits.
**Primary Dependencies**: standard library only; `gh` CLI (Kent's existing authenticated session) for GitHub REST and GraphQL calls. No new package.
**Storage**: `docs/design/architecture/data/label-taxonomy.json` (new, authoritative); the migration's change log is a JSONL file at an operator-chosen path outside the repo.
**Testing**: pytest. The migration helper is tested against an in-memory fake GitHub (no network). The retired-label guard runs over the real repository with a planted positive control. Workflow script logic is extracted into a small testable shape where practical, otherwise checked by a live sandbox-issue probe after merge.
**Target Platform**: GitHub (repository labels, issues, issue types, Actions workflows); scripts run on office2 (Felix filers) and wherever Kent's `gh` runs (the migration, run from office4 by the lead).
**Project Type**: single repository (existing layout).
**Performance Goals**: guard under 10 s on the full repository (NFR-005); migration bounded by GitHub's rate limits, not by local compute.
**Constraints**: dry run reviewed by Kent before the live run (C-001); history untouched (C-002); new labels exist before the PR merges and old labels are deleted only after verification (C-006); Spec Lifecycle Labels workflow disabled for the live window (Decision 01M9K570ZBXZMQJM4D4WRYBPYV).
**Scale/Scope**: about 1,250 issues and pull requests carry a label to migrate; about 60 live files name a retired label (404 mentions across 80 files, measured 2026-12-11, of which the historical set is left alone).

## Charter Check

- **Testing Standards.** The migration helper and the taxonomy loader ship with pytest coverage against a fake GitHub whose fixtures mirror real `gh api` responses. Every filer whose labels change has its existing tests updated to assert the new names. The guard carries a same-fixture positive control. **Pass.**
- **Quality Gates, integration verification.** Form (b): a post-merge operator verification, defined under Live rollout below (dry run, apply, per-priority count check, sandbox-issue probe of the spec workflow). **Pass.**
- **Deployment Constraints.** No `deploys/queued/` manifest: no office2 service, unit, credential, port or data flow changes. Felix scripts and agent prompts reach office2 through the existing checkout pull and agent-prompt-sync / agent-skill-sync, as in #1210. **Pass.**
- **Change-Risk Tier.** Labels, templates, docs: Tier 4. Workflows, issue-queue config, scripts, agent prompts: Tier 3. Nothing is Tier 0–2. **Pass.**
- **Rebaseline obligation.** Agent prompts (`openclaw-agent-prompts`) change, but audit.sh does not hash them (#621), so no baseline drifts. No systemd unit, deploy script, dependency manifest or Docker file changes. The merge records `Rebaseline: not required — agent prompt text only, not hashed (#621)`. **Pass.**
- **`.github/` edits.** Approved by Kent for this mission (Decision 01M9K4S7CRCNYKJS917YYHQA1N). **Pass.**

Post-design re-check: unchanged.

## Rulings made during planning (lead, under lean-delivery@1; dated 2026-12-11)

1. **One taxonomy file, three readers.** `label-taxonomy.json` holds the live label set (name, axis, description, colour), the retired-label mapping (old → new labels, plus the issue type it implies), and the guard's historical allowlist. The migration helper, the guard and a consistency test on `.github/issue-queue.json` read it. The issue-queue catalog keeps its own copy (its runtime is pinned and reads only that file), and a test asserts the two agree.
2. **Kind for newly filed issues comes from issue types, set by the filer where it can, and otherwise by the issue-queue automation.** The issue-queue automation already classifies type on `opened`. Felix filers that know the kind (`felix-file-issue.py` takes `--type`) set the issue type at creation through `gh api` (office2's `gh` 2.45 has no `--type`); others rely on the queue plus the reconcile job (ruling 16). No filer encodes kind in a label any more.
3. **Spec promotion keys on issue type.** `P1`/`P2` added to an open issue of type Feature or Task, with no `spec/ready` or `spec/pending`, adds `spec/pending` and removes `spec/brief`. Bug, Debt, RFC, Research, Documentation and untyped issues are skipped, which matches today's skip list (bug, debt, rfc, candidate) and today's trigger list (feature, infra; infra maps to Task). Closed issues are always skipped (permanent, NFR-004). Labels, state and type are always fetched by GraphQL (ruling 21).
4. **Roadmap Priority field.** `P0` maps to the field's `P1` option (the field has P1, P2, P3 and none; adding an option is out of scope). The sync reads plain `P0`–`P3`.
5. **Rollout order is forced by the issue-queue automation**, which refuses to run when its config names a label that does not exist (`snapshot._catalog`). Sequence in Live rollout below (superseded detail: see rulings 9–22).
6. **Two priorities on one issue.** Mapped as-is (both labels applied) and listed in the dry run as a conflict for Kent; the helper does not choose between them.
7. **Type conflicts.** An issue whose existing type disagrees with its old label's kind keeps its type; the dry run lists it.
8. **Historical files keep old names** (C-002). The allowlist covers `kitty-specs/**`, `docs/diagnostics/**`, `docs/research/**`, `docs/design/research/**`, `docs/design/coherence/decisions.jsonl`, `docs/design/architecture/baselines/**`, `docs/design/architecture/adr/**`, `docs/archive/**`, and test fixtures that are frozen copies of historical prompts (`*-pre-1143.txt`). Everything else is live.

## Live rollout (operator steps, lead with Kent; after WP approval and post-merge review)

*Revised 2026-12-11 after the Codex post-plan review (rulings 9–20 below). The original sequence is superseded.*

```mermaid
flowchart LR
  A[create new labels] --> B[disable Spec Lifecycle + Issue queue]
  B --> C[merge PR to main]
  C --> D[office2 converged]
  D --> E[rename 1:1 labels]
  E --> F[plan: dry run saved]
  F --> G{Kent reviews}
  G -->|go| H[apply saved plan]
  H --> I[verify per item]
  I --> J[delete retired]
  J --> K[re-enable both + reconcile]
  K --> L[probe]
```

1. `create-labels`: creates only the *new* names that are not renames (`P0`–`P3`, `status/needs-triage`, `status/deferred`). Additive, idempotent.
2. Disable both label-sensitive workflows: `gh workflow disable "Spec Lifecycle Labels"` and `gh workflow disable "Issue queue administration"`. Confirm no run of either is in progress (`gh run list --workflow … --status in_progress` empty).
3. Merge `feat/repo-label-scheme` → `main` by PR, CI green.
4. office2 convergence: the office2 checkout is at the merge SHA (felix-deployer tick) and agent-prompt-sync / agent-skill-sync have run for the changed prompts. Recorded with the SHA.
5. `rename-labels`: renames each one-to-one label in place (`status:blocked` → `status/blocked`, `status:in-progress` → `status/in-progress`, `status:judgment-required` → `status/needs-decision`, `spec: brief|pending|ready` → `spec/…`, `won't fix` → `wontfix`). One call per label; every issue keeps it; reversible by renaming back. `status:triage` is not renamed, because `P3-candidate` also maps to `status/needs-triage`; both go per item.
6. `plan --out FILE`: dry run over every issue and PR (`state=all`, exhaustive pagination), saved; shown to Kent (C-001). Mandatory stop.
7. `apply --plan FILE --log FILE`: applies exactly the saved plan. Per item: precondition check (current labels and type equal the plan's `before`; a mismatch is skipped and reported, never improvised); then a single `PATCH` setting the full label set and, for untyped issues, the type. Paced under GitHub's secondary limits; resumable.
8. `verify --plan FILE`: per item, current state equals the plan's `after` (labels, type, unrelated labels untouched). Writes a verification record.
9. `delete-retired --verified FILE`: refuses without a passing verification record newer than the last apply, and refuses if any item carries a retired label.
10. Re-enable both workflows; run the spec reconcile job once (`workflow_dispatch`) so open issues changed during the window get their spec labels.
11. Probe (SC-005): sandbox Feature issue with `spec/brief`, add `P1` → `spec/pending` replaces `spec/brief`; add `spec/ready` → `spec/pending` removed; close it.

Rollback: renames are undone by renaming back. Per-item changes are reversed from the change log, which records each item's exact `before` and `after` sets; reversal restores `before` only where the item's current state still equals `after`, and reports the rest. Retired labels are re-created from the log's recorded name, colour and description. Not automated.

## Post-plan review rulings (Codex, 2026-12-11; lead, under lean-delivery@1)

Codex (cross-vendor, read-only) returned 12 findings and "REVISE". Dispositions:

9. **Both label-sensitive workflows are disabled for the window** (finding 1). The issue queue uses `status/blocked` as its hold label and P-labels for ownership, so it is paused alongside Spec Lifecycle from before the merge until after deletion. This extends Kent's Decision 01M9K570ZBXZMQJM4D4WRYBPYV (option A) to the second workflow for the same reason.
10. **office2 convergence is a rollout step** (finding 2): checkout SHA and prompt sync confirmed before the relabel; a stale filer that slips through is caught by `verify`, which runs over every item.
11. **Per-item verification against the saved plan** (finding 3) replaces count-only checks; NFR-001's count comparison stays as a summary. `delete-retired` depends on a passing verification record.
12. **One atomic write per item** (findings 4, 7). `PATCH /issues/{n}` with the full `labels` set and `type` replaces add/remove sequences, so there is no window in which the kind-bearing label is gone but the type is not set. About 1,250 writes instead of about 4,000.
13. **The change log records exact deltas and label metadata** (finding 5); rollback restores `before` only where the item is still at `after`.
14. **`apply` consumes the saved, reviewed plan** (finding 6), with per-item preconditions; drift is skipped and reported for Kent.
15. **Pacing**: at most one write per 2 s by default (≤ 30/min, under the 80/min secondary limit), exponential backoff on 403/429 with or without `Retry-After`, bounded retries, resumable from the change log. The window may take about 1–2 hours.
16. **Late typing** (finding 8): the queue writes types with the Actions token, which does not trigger other workflows. So Spec Lifecycle gains a scheduled and dispatchable **reconcile job**: open issues with `P1`/`P2`, type Feature or Task, and no `spec/*` readiness label get `spec/pending`. `felix-file-issue.py` sets the type at creation (`gh api` POST with `type`), so its issues are typed when the priority label lands.
17. **`Task` added to the issue-queue type vocabulary** with a definition (finding 9), so the classifier cannot overwrite a backfilled Task.
18. **Post-window reconcile** (finding 10): step 10 above. Roadmap Priority values need no reconcile, because P1–P3 keep their meaning.
19. **PRs** (finding 11): labels only, no type; the change log keeps each PR's original labels, which is the record of its old kind. Enumeration uses `state=all` with exhaustive pagination over the Issues endpoint, distinguishing PRs by `pull_request`.
20. **Guard exemptions are narrow** (finding 12): `label-taxonomy.json`, `scripts/repo_labels/**`, `tests/repo_labels/**` and the historical paths; the positive control is a planted retired name in an ordinary live file, which must fail.
21. **`issue.type` is optional in the payload** (Codex note on Q4): the workflow always fetches labels, state and type together by GraphQL and never relies on the payload's labels or type.
22. **In-place rename for one-to-one labels** (Codex simplification, adopted): step 5 above. It cuts per-item writes to the priority and triage merges, keeps every issue's status and spec labels without per-item work, and is reversible. The implementer confirms on a sandbox label that a rename emits no per-issue `labeled` events (the workflows are disabled during the window either way).

## Post-merge review rulings (Codex full-diff + Sonnet mission review, 2026-12-11; lead)

23. **Doc-auditor not running across the rename** (Codex PM-1): the office2 doc-auditor must not tick between the merge and `rename-labels`. It is currently suspended (timer disabled), so the rollout only checks and records that; if it is active at rollout time, it is stopped before the merge and restarted after the rename and office2 convergence. A suspended timer is never started. Chosen over transition-compatible locking, which would put a retired name back into live code.
24. **Rename runs immediately after the merge** and falls back to per-item migration when both labels exist (Sonnet F1): a Felix filer's REST create can make the new label first.
25. **`create-labels` runs from the reviewed feature checkout, with `--log`** (Codex PM-2).
26. **Roadmap backfill job** after re-enabling (Codex PM-3): `job=priority-backfill` re-syncs every open issue's Priority field, covering the disabled window and P0 issues.
27. **Probe proves type-at-creation** (Sonnet F2) with a Felix-style REST create.
28. **delete-retired freshness counts apply records only** (WP01 review cycle 2, Codex PM-4): resumable deletion.

The Live rollout sequence above is superseded in detail by quickstart.md § Rollout commands (revised 2026-12-11).

## Project Structure

### Documentation (this mission)

```
kitty-specs/repo-label-scheme-01M9K4R4/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── occurrence_map.yaml
├── contracts/label-migration-cli.md
└── tasks.md            (created by /spec-kitty.tasks)
```

### Source Code (repository root)

```
docs/design/architecture/data/label-taxonomy.json   # new, authoritative
scripts/repo_labels/
├── __init__.py
├── taxonomy.py        # load + validate label-taxonomy.json
├── github.py          # thin gh api wrapper (paginate, retry on rate limit)
└── migrate.py         # CLI: create-labels | plan | apply | verify | delete-retired
tests/repo_labels/
├── fake_github.py     # in-memory GitHub double
├── test_taxonomy.py
├── test_migrate.py
├── test_retired_label_guard.py   # scans live files; positive control
└── test_issue_queue_catalog.py   # .github/issue-queue.json agrees with taxonomy
```

Edited (WP for consumers): `.github/workflows/spec-lifecycle.yml`, `.github/workflows/doc-audit-weekly.yml`, `.github/workflows/doc-audit-trigger.yml`, `.github/issue-queue.json`, `.github/ISSUE_TEMPLATE/*.md`; `scripts/escalation/hard_fail.py`, `scripts/security/credential_health_check/orchestrator.py`, `scripts/doc_audit/**` (run.py, signals/gh_issue.py, helpers, prompts), `scripts/openclaw/agents/main/felix-file-issue.py`, `scripts/deploy/reschedule-felix-admin-habits-weekly-cron.py`, agent prompts and skills under `scripts/openclaw/` and `scripts/skills/`; their tests; `CLAUDE.md`, `CODEX.md`, `ai-agents/gemini-instructions.md`, `.agents/autopilot/adapters/kg-automation.md`, live runbooks and design/architecture docs listed in `occurrence_map.yaml`.

**Structure Decision**: a new `scripts/repo_labels/` domain package (helper-script conventions: domain-co-located helper, `python3 -m scripts.repo_labels.migrate`), tests under `tests/repo_labels/`.

## Implementation Concern Map

- **IC-01 Taxonomy and migration engine.** The taxonomy file and loader; the migration helper with create-labels, plan, apply, verify and delete-retired; change log; rate-limit handling; fake-GitHub tests. Covers FR-001 (tooling side), FR-002–FR-006, NFR-001–NFR-003, C-007.
- **IC-02 Automation consumers.** Workflows (spec promotion by type, closed-issue skip, priority sync), issue-queue config and its catalog-consistency test, issue templates. Covers FR-007–FR-010, FR-012, NFR-004.
- **IC-03 Felix filers and prompts.** Every script, agent prompt and skill that applies labels, plus their tests; `area/escalation` fix. Covers FR-011.
- **IC-04 Live docs, taxonomy reference and guard.** Agent instructions, runbooks, architecture docs, the taxonomy narrative, and the retired-label guard over live files. Covers FR-013–FR-015, NFR-005.

IC-02 to IC-04 all depend on IC-01's taxonomy file and are mechanical once it exists; the guard (IC-04) can only pass when IC-02 and IC-03 are done.

## Complexity Tracking

None.
