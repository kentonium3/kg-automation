---
work_package_id: WP02
title: Consumers, docs and retired-label guard on the new scheme
dependencies:
- WP01
requirement_refs:
- C-002
- C-003
- C-004
- C-006
- FR-007
- FR-008
- FR-009
- FR-010
- FR-011
- FR-012
- FR-013
- FR-014
- NFR-004
- NFR-005
- SC-001
- SC-004
- SC-005
planning_base_branch: feat/repo-label-scheme
merge_target_branch: feat/repo-label-scheme
branch_strategy: Planning artifacts for this mission were generated on feat/repo-label-scheme. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/repo-label-scheme unless the human explicitly redirects the landing branch.
subtasks:
- T009
- T010
- T011
- T012
- T013
- T014
- T015
- T016
- T017
- T018
agent: claude
history: []
agent_profile: python-pedro
authoritative_surface: scripts/
create_intent:
- tests/repo_labels/test_issue_queue_catalog.py
- tests/repo_labels/test_spec_lifecycle_workflow.py
- docs/runbooks/label-taxonomy.md
- tests/repo_labels/test_retired_label_guard.py
execution_mode: code_change
owned_files:
- .github/workflows/spec-lifecycle.yml
- .github/workflows/doc-audit-weekly.yml
- .github/workflows/doc-audit-trigger.yml
- .github/issue-queue.json
- .github/ISSUE_TEMPLATE/bug.md
- .github/ISSUE_TEMPLATE/feature.md
- .github/ISSUE_TEMPLATE/infra.md
- .github/ISSUE_TEMPLATE/rfc.md
- .github/ISSUE_TEMPLATE/research.md
- .github/ISSUE_TEMPLATE/docs-debt.md
- tests/issue_queue/test_policy.py
- tests/repo_labels/test_issue_queue_catalog.py
- tests/repo_labels/test_spec_lifecycle_workflow.py
- scripts/doc_audit/run.py
- scripts/doc_audit/signals/gh_issue.py
- scripts/doc_audit/helpers/handle_audit_routing.py
- scripts/doc_audit/helpers/handle_drift_events.py
- scripts/doc_audit/helpers/cutover_362.py
- scripts/doc_audit/routing/drift_moment0.py
- scripts/doc_audit/prompts/debt_body_generation.prompt.md
- scripts/openclaw/agents/felix-doc-auditor/AGENTS.md
- scripts/openclaw/agents/felix-doc-auditor/TOOLS.md
- scripts/openclaw/agents/felix-doc-auditor/USER.md
- scripts/openclaw/agents/felix-doc-auditor/SOUL.md
- scripts/openclaw/skills/doc-audit/SKILL.md
- tests/doc_audit/test_run_unit.py
- tests/doc_audit/test_integration_edge_cases.py
- tests/doc_audit/test_integration_tick_outcomes.py
- tests/doc_audit/signals/test_gh_issue.py
- tests/doc_audit/routing/test_drift_moment0.py
- tests/doc_audit/fixtures/gh_responses/issue_label_add_in_progress.json
- tests/doc_audit/helpers/fixtures/signal_to_doc_map_sample.json
- scripts/escalation/hard_fail.py
- tests/escalation/test_hard_fail.py
- scripts/security/credential_health_check/orchestrator.py
- scripts/security/credential_health_check/github_writer.py
- tests/security/test_github_writer.py
- scripts/openclaw/agents/main/felix-file-issue.py
- tests/openclaw/agents/main/test_felix_file_issue.py
- scripts/openclaw/observation/tests/test_filer.py
- scripts/deploy/reschedule-felix-admin-habits-weekly-cron.py
- scripts/openclaw/agents/felix-admin-habits/AGENTS.md
- scripts/openclaw/agents/felix-admin-escalation/AGENTS.md
- scripts/openclaw/agents/felix-admin-capture/AGENTS.md
- scripts/openclaw/agents/felix-admin-calendar/AGENTS.md
- scripts/openclaw/skills/escalation/SKILL.md
- scripts/skills/issue-queue-maintenance/SKILL.md
- CLAUDE.md
- CODEX.md
- ai-agents/gemini-instructions.md
- .agents/autopilot/adapters/kg-automation.md
- docs/runbooks/github-issues-workflow.md
- docs/runbooks/repo-governance.md
- docs/runbooks/doc-auditor-ops.md
- docs/runbooks/doc-auditor-driver-ops.md
- docs/runbooks/habits-ops.md
- docs/runbooks/tasker-ops.md
- docs/runbooks/signal-driven-monitoring-ops.md
- docs/runbooks/escalation-soak-window.md
- docs/runbooks/escalation-ops.md
- docs/runbooks/issue-queue-agents.md
- docs/runbooks/governance/incident-postmortem-template.md
- docs/runbooks/felix-calendar-subagent-extraction-01KTTA33-smoke.md
- docs/runbooks/credential-rotation-ops.md
- docs/runbooks/label-taxonomy.md
- docs/DEVELOPER_PORTAL.md
- docs/INDEX.md
- docs/constitution/FELIX-CONSTITUTION.md
- docs/design/architecture/service-inventory.md
- docs/design/architecture/data-flows.md
- docs/design/architecture/data-flows.view.md
- docs/design/architecture/data/service-inventory.json
- docs/design/architecture/data/data-flows.json
- docs/design/architecture/data/signal-to-doc-map.json
- tests/repo_labels/test_retired_label_guard.py
role: implementer
tags: []
tracker_refs: []
---

# Work Package Prompt: WP02 — Consumers, docs and retired-label guard on the new scheme

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile using the `/spk-charter-profile-load` skill (the profile named in this file's `agent_profile` frontmatter: `python-pedro`). Adopt its identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/repo-label-scheme`
- **Final merge target**: `feat/repo-label-scheme`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement` provides the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP02 --agent <name> --mission repo-label-scheme-01M9K4R4`
- Depends on WP01 (taxonomy file and loader).

## Read first (authoritative design)

- `kitty-specs/repo-label-scheme-01M9K4R4/spec.md` — approved mapping table, FR/NFR/C, and the 2026-12-11 addendum.
- `kitty-specs/repo-label-scheme-01M9K4R4/plan.md` — rulings 1–8 and the post-plan review rulings 9–22 (these supersede anything earlier that conflicts).
- `kitty-specs/repo-label-scheme-01M9K4R4/data-model.md`, `contracts/label-migration-cli.md`, `research.md`, `occurrence_map.yaml`.

## Standing rules for this WP

- `.github/` edits are approved for this mission only where this WP owns the file (Decision 01M9K4S7CRCNYKJS917YYHQA1N).
- History is preserved (C-002): never edit `kitty-specs/**`, `docs/diagnostics/**`, `docs/research/**`, `docs/design/research/**`, `docs/design/coherence/decisions.jsonl`, `docs/design/architecture/baselines/**`, `docs/design/architecture/adr/**`, `docs/archive/**`, `scripts/openclaw/agents/tests/fixtures/*-pre-1143.txt`. In live JSON, `updated_by` / history strings are history: append to them, do not rewrite old label names inside them.
- No live GitHub writes from this WP. Nothing here creates, renames, deletes or applies a label on the real repository; the rollout is an operator step after merge.
- No secrets (C-007). Scoped `git add`/`spec-kitty safe-commit` of your own files only.
- Python invocations follow the repo convention `python3 -m scripts.<pkg>.<mod>`.
- Before handoff: `python3 -m pytest -q <your test files>` green, the full `python3 -m pytest -q -x` suite green, and `ruff check` on the changed `.py` files exit 0. Paste the commands and exit codes into the handoff note.

## Why two WPs (lead ruling, 2026-12-11)

The draft had six WPs with disjoint files. spec-kitty counts each as its own code lane, and more than one code lane settles the mission to `lanes_with_coord`, which carries several open defects on the installed build (spec-kitty-qa registry: #7916, #7747, #7759 and others). At most two WPs settle to `single_branch`. The draft's dependency chain was serial anyway, so nothing is lost. The six parts are kept as sections below, in order; finish and commit each part before the next.

## Part: Workflows, issue-queue config and issue templates

#### Objective

Switch the GitHub-side automation to the new names: Spec Lifecycle Labels (promotion by issue type, closed-issue skip, ready cleanup, priority sync, new reconcile job), the doc-audit workflows, the issue-queue config (new labels, `Task` type), and the issue templates. Covers FR-007–FR-010, FR-012, NFR-004, C-003, C-006.

#### Subtasks

##### T009 — `spec-lifecycle.yml`: promotion, cleanup, closed skip (plan rulings 3, 16, 21)

- Triggers: keep `issues: [labeled, unlabeled, opened, reopened]`; add `schedule` (daily, e.g. `'41 5 * * *'`) and `workflow_dispatch` with an input `job` (choice: `reconcile`).
- **priority-promotion**: fires on `labeled` with `P1` or `P2` (exact names). In the script, fetch the issue fresh by GraphQL (`repository.issue(number) { state labels(first:100){nodes{name}} issueType{name} }`) — never trust payload labels/type (ruling 21). Skip if state is CLOSED (NFR-004), if `issueType` is not Feature or Task, or if `spec/ready` or `spec/pending` is present. Otherwise add `spec/pending` and remove `spec/brief` if present.
- **spec-ready-cleanup**: on `labeled` `spec/ready`: remove `spec/pending` and `spec/brief`; skip closed issues.
- **reconcile** job (schedule / dispatch): list open issues with label `P1` or `P2` (search or paginated list), fetch type; for Feature/Task issues lacking `spec/ready` and `spec/pending`, apply the promotion. Log each change. Bounded (≤ 200 issues per run).
- Keep the `GITHUB_TOKEN` + `issues: write` model for these jobs.

##### T009 — `spec-lifecycle.yml`: priority field sync (ruling 4)

Read plain `P0`–`P3` from fresh labels (not payload): `P0`→the `P1` option id, `P1`/`P2`/`P3` → their ids, none → `none`. Highest priority wins if two are present (P0 > P1 > P2 > P3). Trigger condition: `labeled`/`unlabeled` where the label name matches `^P[0-3]$` (use `contains(fromJSON('["P0","P1","P2","P3"]'), github.event.label.name)`), plus opened/reopened. Skip closed issues. Keep `PROJECT_SYNC_PAT` and IDs unchanged.

##### T010 — doc-audit workflows

`.github/workflows/doc-audit-weekly.yml` and `doc-audit-trigger.yml`: `P2-debt` → `P2`, and set the issue type with `gh issue create --type Debt` (the `gh` on GitHub-hosted runners is current and supports `--type`). Keep `doc-audit`.

##### T010 — `.github/issue-queue.json` (FR-010, ruling 17)

- `labels` catalog: every live label in the taxonomy with its description; no retired name.
- `priority_labels`: `P0`,`P1`,`P2`,`P3` (descriptions from taxonomy).
- `triage_label`: `status/needs-triage`; `hold_label`: `status/blocked`.
- `classifier_labels`: unchanged (`area/*`, `spec-kitty`).
- `types`: add `Task` and a `type_definitions.Task` entry ("Planned work that is neither a bug nor a feature: infrastructure, maintenance, migration, chores."). Confirm `policy.validate_policy` still passes (`python3 -c "import json; from scripts.issue_queue.policy import validate_policy; validate_policy(json.load(open('.github/issue-queue.json')))"`).
- Update `tests/issue_queue/test_policy.py` fixtures/expectations that name retired labels.

##### T011 — Consistency tests

- `tests/repo_labels/test_issue_queue_catalog.py`: the config's `labels` keys equal the taxonomy's live labels (and descriptions match); `priority_labels` == taxonomy priority axis; `triage_label`/`hold_label` are live status labels; no retired name anywhere in the file; `types` ⊆ the seven native types and contains `Task`.
- `tests/repo_labels/test_spec_lifecycle_workflow.py`: parse the YAML; assert triggers include schedule + dispatch; the promotion script references `spec/pending`, `spec/brief`, `issueType`, and `CLOSED`; no retired label name appears in any workflow under `.github/workflows/`; the priority map contains `P0`. (Static checks; behaviour is proven by the post-merge probe SC-005.)

##### T010 — Issue templates (FR-012)

`.github/ISSUE_TEMPLATE/*.md`: frontmatter `labels:` use new names (`spec/brief`, plain priorities only where a template sets one — prefer none and let triage set it), and set `type:` (bug→Bug, feature→Feature, infra→Task, rfc→RFC, research→Research, docs-debt→Debt or Documentation per its content). Body text that teaches old labels is updated to the new scheme.

#### Definition of Done

Tests green, ruff clean, `actionlint` if available (else `python3 -c 'import yaml,sys; yaml.safe_load(open(sys.argv[1]))'` per workflow). No retired name in any owned file. No other workflow file edited.

#### Reviewer guidance

Walk SC-005 mentally through the new script: Feature issue with `spec/brief` + `P1` → `spec/pending`, `spec/brief` removed; Bug issue + `P1` → nothing; closed Feature + `P1` → nothing; `spec/ready` → cleanup. Check the reconcile job cannot touch closed issues.

## Part: doc-audit pipeline and felix-doc-auditor on the new labels

#### Objective

The doc-audit pipeline (driver, signal source, routing helpers) and the felix-doc-auditor agent prompts and skill apply and query labels by name. Move every live use to the new names. Covers FR-011 (doc-audit part), FR-013 (agent-prompt part).

#### Subtasks

##### T012 — Driver and helpers

Find every retired name: `grep -nE "P[0-3]-(bug|feature|infra|debt|rfc|candidate)|P3 - feature|spec: (brief|pending|ready)|status:(blocked|in-progress|triage|judgment-required)|won.t fix" scripts/doc_audit -r`. Map with the taxonomy: `P2-debt`→`P2` (+ the issue type Debt where the code creates an issue: office2's `gh` is 2.45, which has no `--type`; set the type with a follow-up `gh api -X PATCH repos/{repo}/issues/{n} -f type=Debt`, or create the issue via `gh api` POST with `type` — research R3), `status:in-progress`→`status/in-progress`, `spec: brief`→`spec/brief`, `P3-candidate`→`status/needs-triage`. Prefer importing names from `scripts.repo_labels.taxonomy` constants **only** if the module is importable on office2 without new deps (it is stdlib-only); otherwise literal strings are fine.

`cutover_362.py` is a one-shot historical cutover helper: if nothing calls it any more (`grep -rn cutover_362 scripts tests`), leave its logic but update the query string so a rerun still finds issues (`label:status/needs-triage`), and note it in the handoff.

##### T012 — Signal source `signals/gh_issue.py` and routing

The signal reads label add/remove events (e.g. `status:in-progress`); update the names it matches and its fixture `tests/doc_audit/fixtures/gh_responses/issue_label_add_in_progress.json` (this fixture models a live event shape, so it moves to the new name).

##### T013 — Agent prompts and skill

`scripts/openclaw/agents/felix-doc-auditor/{AGENTS,TOOLS,USER,SOUL}.md`, `scripts/openclaw/skills/doc-audit/SKILL.md`, `scripts/doc_audit/prompts/debt_body_generation.prompt.md`: teach the new labels; where they told the agent to apply `P2-debt`, say `P2` and type Debt. Respect the AGENTS.md size cap (12k chars) — check `wc -c` before and after. Do not touch the `*-pre-1143.txt` fixtures.

##### T012 — Tests

Update `tests/doc_audit/**` expectations listed in owned_files; `tests/doc_audit/helpers/fixtures/signal_to_doc_map_sample.json` moves only where it mirrors live behaviour. Add one test asserting the issue-creation path sets type Debt (fake subprocess). Full `python3 -m pytest -q tests/doc_audit` green.

#### Definition of Done

`grep` above returns nothing in owned files; tests green; ruff clean; agent prompt sizes within cap.

#### Reviewer guidance

Check every `gh` argument list built in code (labels joined with commas, `--label` repeated) and that no path still creates a `P2-debt` issue.

## Part: Felix filers, escalation and agent prompts on the new labels

#### Objective

Every Felix script that files or labels issues, and every agent prompt that tells an agent which labels to apply, moves to the new scheme. Fixes `area/escalation` → `area/task-intel`. Covers FR-011, FR-013 (these prompts), and plan ruling 2 / 16 (type at creation).

#### Subtasks

##### T014 — `hard_fail.py` (`area/escalation` bug)

Replace `area/escalation` with `area/task-intel` and `P2-bug` with `P2` + type Bug. First establish, from the code and its tests, what happens today when the missing label is passed (does `gh issue create` fail and is that handled?). Record the finding in the handoff note — it is evidence for research R10. Add a test that fails on the old label set and passes on the new one.

##### T014 — `felix-file-issue.py` (type at creation, ruling 16)

- `VALID_TYPES` keeps `bug, feature, infra, research`; map to issue types Bug/Feature/Task/Research.
- `VALID_PRIORITIES`: `P1`, `P2` (comment says P3 excluded because `P3-<type>` doesn't exist — rewrite the comment: Felix files at P1/P2; P3 and triage are human decisions).
- Labels: `P1`/`P2` (no kind suffix), `spec/brief` or `spec/ready`, `area/<area>`.
- Create the issue **with its type in the same call**: use `gh api -X POST repos/{REPO}/issues --input -` with JSON `{title, body, labels, type}` (office2's `gh` 2.45 has no `--type`). Keep identity verification (`kg-felix-bot`) and JSON output shape unchanged except the label values.
- Update `tests/openclaw/agents/main/test_felix_file_issue.py`.

##### T014 — Credential health check

`orchestrator.py` `labels=("P1-bug", "area/infrastructure")` → `("P1", "area/infrastructure")` plus type Bug through `github_writer.py` (inspect how it creates issues; add a `type` parameter if it uses REST/`gh api`; if it uses `gh issue create`, switch to `gh api` POST as in T014). Update `tests/security/test_github_writer.py`.

##### T015 — Agent prompts and skills

`felix-admin-{habits,escalation,capture,calendar}/AGENTS.md`, `skills/escalation/SKILL.md`, `scripts/skills/issue-queue-maintenance/SKILL.md`: teach `P0`–`P3` + issue type, `status/*`, `spec/*`. Keep each AGENTS.md under the 12k cap. Never edit `scripts/openclaw/agents/tests/fixtures/*-pre-1143.txt`.

##### T015 — Remaining mentions and tests

`scripts/openclaw/observation/tests/test_filer.py` (sample text `"labels": ["P2-bug"]` → `["P2"]`), `scripts/deploy/reschedule-felix-admin-habits-weekly-cron.py` docstring (`P3-bug` → "P3 bug"). Run `grep -rnE "P[0-3]-(bug|feature|infra|debt|rfc|candidate)|P3 - feature|spec: (brief|pending|ready)|status:(blocked|in-progress|triage|judgment-required)|won.t fix|area/escalation"` over owned files: empty. Also `grep -rn "file_inbox_quality_issue" scripts` and confirm `scripts/inbox/file_inbox_quality_issue.py` uses only `area/content` (unchanged; no edit needed — say so in the handoff).

#### Definition of Done

Owned files free of retired names; tests green (`python3 -m pytest -q tests/escalation tests/openclaw scripts/security/credential_health_check/tests scripts/openclaw/observation/tests`); ruff clean; agent prompt caps respected. Agent prompts reach office2 through agent-prompt-sync after merge (no manifest needed — plan Charter Check).

#### Reviewer guidance

Confirm each filer sets the type in the creating call (no window where a `P1` issue exists untyped, which would miss promotion), and that `kg-felix-bot` identity checks are unchanged.

## Part: Live docs, taxonomy reference and retired-label guard

#### Objective

Update every remaining live document and agent instruction to the new scheme, publish the taxonomy reference, and add the retired-label guard that keeps old names from coming back. Covers FR-013, FR-014, FR-015, NFR-005, SC-004.

#### Subtasks

##### T016 — Taxonomy reference `docs/runbooks/label-taxonomy.md` (FR-015)

Reference doc (Divio: reference): each axis, its labels and meaning, when to apply/remove each status label, kind ↔ native issue type (and that kind is never a label), the spec lifecycle (`spec/brief` → `spec/pending` (auto on P1/P2 for Feature/Task) → `spec/ready` (manual)), the old→new mapping table (for reading history), and that `docs/design/architecture/data/label-taxonomy.json` is authoritative. Short Mermaid state diagram for the spec lifecycle. Link it from `docs/INDEX.md` and `docs/DEVELOPER_PORTAL.md`.

##### T016 — Agent instructions

`CLAUDE.md` (Feature Development Workflow: label lifecycle `spec: brief|pending|ready` → `spec/*`; the `gh issue list --label P1-feature` example → `--label P1` plus `--search "type:Feature"` or the `type` filter; "Issue types and their workflows" section rewritten as priority × issue type), `CODEX.md`, `ai-agents/gemini-instructions.md`, `.agents/autopilot/adapters/kg-automation.md`. Keep the rewrite minimal and accurate; do not restructure unrelated sections.

##### T017 — Runbooks, governance, architecture docs

All runbooks and docs in owned_files. Architecture JSON (`service-inventory.json`, `data-flows.json`, `signal-to-doc-map.json`): rename label names in behaviour descriptions; **append** to `updated_by` / `last_updated` per the file's convention; do not rewrite old names inside existing history strings (occurrence_map: serialized_keys = manual_review). Validator: `python3 tooling/scripts/validate_architecture_data.py --strict` exit 0. `docs/constitution/FELIX-CONSTITUTION.md` one mention.

##### T018 — Retired-label guard `tests/repo_labels/test_retired_label_guard.py` (FR-014, NFR-005)

- Enumerate tracked files with `git ls-files` (text files only; skip binaries), exclude `taxonomy.is_historical()` and `taxonomy.is_guard_exempt()` paths and `.kittify/**`.
- Pattern: built from `taxonomy.retired_names()` plus `area/escalation`, matched as label tokens (e.g. `P2-bug` but not `P2-bugfix`; `spec: ready`; `status:blocked`; `won't fix`). Report `path:line: name` for every hit; fail if any.
- **Positive control** (same machinery): run the scanner on a temp tree containing an ordinary live file with `P1-feature` and one with `status:blocked` → both reported; a file under a historical path → not reported; the taxonomy file → not reported.
- Runtime < 10 s on the real repo (assert with a generous timer or just measure and report).

##### T018 — Sweep to green

Run the guard; fix any remaining live hit in owned files. If a hit is in a file no WP owns, it is either history (add its glob to `historical_paths` via a note to the lead — do not edit WP01's file without saying so) or a missed consumer (stop and report it in the handoff). Full `python3 -m pytest -q` green; `python3 tooling/scripts/validate_docs.py` (or the repo's docs validator) green for new links.

#### Definition of Done

Guard green on the real tree, positive control green, docs validators green, taxonomy reference linked from INDEX and the portal.

#### Reviewer guidance

Spot-check that history was not rewritten (diff should not touch excluded paths or old `updated_by` text), and that CLAUDE.md still reads coherently for a new session.
