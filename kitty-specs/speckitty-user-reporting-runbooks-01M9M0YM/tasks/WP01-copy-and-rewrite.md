---
work_package_id: WP01
title: Copy and rewrite the seven documents
dependencies: []
requirement_refs:
- C-001
- C-003
- FR-001
- FR-002
- FR-003
- FR-004
- FR-005
- FR-006
- FR-007
- NFR-001
- NFR-002
- NFR-003
- SC-002
- SC-004
planning_base_branch: feat/speckitty-user-reporting-runbooks
merge_target_branch: feat/speckitty-user-reporting-runbooks
branch_strategy: Planning artifacts for this mission were generated on feat/speckitty-user-reporting-runbooks. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/speckitty-user-reporting-runbooks unless the human explicitly redirects the landing branch.
subtasks:
- T001
- T002
- T003
- T004
- T005
- T006
- T007
- T008
agent: claude
history: []
agent_profile: implementer-ivan
authoritative_surface: docs/runbooks/
create_intent:
- docs/runbooks/spec-kitty-upgrade.md
- docs/runbooks/spec-kitty-implementations.md
- docs/diagnostics/spec-kitty-issues.md
- kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/registry_rows.py
- kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/fragments.py
execution_mode: planning_artifact
owned_files:
- docs/runbooks/spec-kitty-bug-reporting.md
- docs/runbooks/spec-kitty-workflow-fault-protocol.md
- docs/runbooks/spec-kitty-upgrade.md
- docs/runbooks/spec-kitty-implementations.md
- docs/diagnostics/spec-kitty-issues.md
- docs/diagnostics/spec-kitty-bug-report-external-template.md
- docs/diagnostics/spec-kitty-upstream-comment-template.md
- docs/diagnostics/spec-kitty-bug-report-template.md
- kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/**
role: implementer
---

# Work Package Prompt: WP01 — Copy and rewrite the seven documents

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile using the `/spk-charter-profile-load` skill (the profile named in this file's `agent_profile` frontmatter: `implementer-ivan`). Adopt its identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/speckitty-user-reporting-runbooks`
- **Final merge target**: `feat/speckitty-user-reporting-runbooks`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement` provides the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP01 --agent <name> --mission speckitty-user-reporting-runbooks-01M9M0YM`
- No dependencies. WP02 depends on this WP.

## Objective

Spec Kitty the company has ceased operations; the open-source project continues and Kent now
reports spec-kitty bugs **as an outside user**. Copy seven documents from the company QA repo
`spec-kitty/spec-kitty-qa` into kg-automation, and rewrite the **copies** so an agent following
them acts as an outside user. The copies become kg-automation's canonical procedure.

## Read first (authoritative design)

- `kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/spec.md` — FR/NFR/C/SC.
- `kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/plan.md` — **especially the Addendum,
  rulings 1–7, which override the body above them.**
- `research.md` (R1 source revision, R2 reporting posture as amended, R3 layout, R4 gates),
  `data-model.md` (source→copy mapping and the rewrite classification table), `quickstart.md`.
- `.agents/rules/cross-repo-standing-rules.md` — the current scoped-autonomy and detour rules the
  copies must agree with.

## Standing rules for this WP

- **C-001: never modify spec-kitty-qa.** No checkout switch, pull, reset, commit, push or edit
  there. Read sources only with `git -C ~/repos/spec-kitty-qa show <commit>:<path>`. A read-only
  `git -C ~/repos/spec-kitty-qa fetch` is allowed.
- Stay inside `owned_files`. WP02 owns the standing rules, INDEX, portal and other references —
  do not touch them.
- Scoped `git add` of named paths only; never `git add -A`. No `@mentions` of real people in any
  file (write names without `@`).
- Commit with `spec-kitty safe-commit <paths> -m "..."` from the worktree.
- Commit trailers: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_01AFaUqa8yDVBfzch7VWVzn5` (adjust the model line to
  the model you actually are).

## The rewrite rule (apply to every copy)

| Passage class | Action |
|---|---|
| Company-QA requirement: `from:qa`, `status:triage`, `qa:failed`, the QA team's priority/milestone/label rights (e.g. "Stijn has invited QA to set priority"), the team queue, QA pipeline (`cli-qa.md`, `qa-verdict-writer.md`), Slack/Linear routing, QA staging issues in spec-kitty-qa | **remove** |
| Kent's exact-copy approval gate before filing | **replace** with the scoped-autonomy rule (plan ruling 1): investigated technical reports publish without per-action copy approval; keep AI attribution; escalate only decisions beyond authorized scope; never claim Kent reviewed copy he did not |
| User rule: verify before filing, intent check, dedup open **and** closed, closed match → new issue that references it (never comment on a closed issue), no maintainer `@mentions`, attribution, identify a build by provenance/SHA never by version | **keep** |
| History explaining a kept rule (e.g. "measured 2026-09-28 …") | keep, clearly framed as history |
| Machine/hat facts (installer paths, office hosts, uv/pipx) | keep; fix only if demonstrably wrong |

When unsure, keep the rule and drop the team mechanism.

## Subtasks

### T001 — Freeze sources and the provenance-note convention

1. `git -C ~/repos/spec-kitty-qa fetch` (read-only). Confirm `origin/main` is still `0edd8a27`
   (`git -C ~/repos/spec-kitty-qa rev-parse --short origin/main`). If it moved, use the new commit
   everywhere below and note it in the handoff.
2. Extract each source to a scratch directory outside the repo (e.g. `$TMPDIR/qa-src/`):
   `docs/runbooks/spec-kitty-bug-reporting.md`, `docs/runbooks/spec-kitty-workflow-fault-protocol.md`,
   `docs/runbooks/spec-kitty-upgrade.md`, `docs/runbooks/spec-kitty-implementations.md`,
   `docs/templates/spec-kitty-bug-report-external-template.md`,
   `docs/templates/spec-kitty-upstream-comment-template.md`, `docs/spec-kitty-issues.md`; plus
   `git show 68bad769:docs/spec-kitty-issues.md` for the #7993 row.
3. Every copy gets kg-automation frontmatter (required: `title`, `doc_type`, `status`; also `id`,
   `level`, `audience: agents_and_humans`, `owners: [kent]`, `last_validated: 2026-12-11`,
   `version`). Allowed values: `docs/design/standards/allowed-values.json`. Runbooks:
   `doc_type: runbook`, `level: howto`, `status: active`. Templates and registry:
   `doc_type: reference`, `level: reference`, `status: active`.
4. Directly under the H1 of every copy, a provenance note in this shape:

   > **Provenance.** Copied 2026-12-11 from `spec-kitty/spec-kitty-qa` `<source path>` at commit
   > `0edd8a27` and rewritten for reporting as an outside user of the open-source project
   > (kentonium3/kg-automation#1216). The spec-kitty-qa original is unchanged and is not
   > maintained from here. **Link rewrites:** <list each rewritten relative link: old → new>.

   The registry's note also names `68bad769` as the source of the #7993 row.

### T002 — Bug-reporting runbook → `docs/runbooks/spec-kitty-bug-reporting.md`

Replace the existing retired-pointer stub entirely. From the 551-line source:

- **Filing step (plan ruling 5, research R2):** title with upstream's template prefix `[bug] `
  and the template's sections (What happened / What you expected / Steps to reproduce /
  Environment / Logs). **Set no type, labels, priority, milestone or status by CLI or API.**
  Add a short "Why no labels" paragraph: measured 2026-12-11, Kent's account still has
  maintain+triage on spec-kitty/spec-kitty and spec-kitty-open-packs, but reporting as a user means
  not using it; an outside contributor's label/type arguments are dropped by GitHub anyway; the
  web form may apply type Bug itself; maintainers triage. Delete the whole Labels section that
  mandates `from:qa`/`status:triage`, the readback-of-labels step, `qa:failed` handling, the
  planning-repo human-tester contract, and the kitty-core priority/milestone invitation.
- **Intent check (plan ruling 2):** keep it REQUIRED. Replace `scripts/upstream_dedup.py` with
  commands that exist for a user:
  ```bash
  gh search issues --repo spec-kitty/spec-kitty --include-prs=false "<keywords>" --state open
  gh search issues --repo spec-kitty/spec-kitty "<keywords>" --state closed
  rg -n -F -- '<mechanism>' ~/repos/spec-kitty/tests          # Python implementation
  rg -n -F --glob '*_test.go' -- '<mechanism>' ~/repos/<go-checkout>   # Go implementation
  ```
  (Verify each flag with `gh search issues --help` before writing it — memory rule "verify CLI
  flag shape".) Keep "read every hit and its docstring; a behaviour pinned by a green test is a
  decision, not an oversight" and the closed-issue fix-evidence rules.
- **Approval (plan ruling 1):** replace the exact-copy gate (source around line 219 and the
  attribution/approval footer around line 381) with the scoped-autonomy rule; keep an AI
  attribution footer that does not claim human review.
- Keep: dedup (open+closed), the three dispositions (new / recurrence comment / new issue
  referencing a closed one), no maintainer `@mentions`, build identification by provenance.
- Links: `../spec-kitty-issues.md` → `../diagnostics/spec-kitty-issues.md`; `../templates` →
  the two `../diagnostics/spec-kitty-*-template.md` files; `spec-kitty-workflow-fault-protocol.md`
  and `spec-kitty-implementations.md` stay as sibling links; delete links to `qa-verdict-writer.md`
  and `cli-qa.md` with the passages they serve.

### T003 — Fault protocol → `docs/runbooks/spec-kitty-workflow-fault-protocol.md`

Replace the stub. Rewrite per plan ruling 3: the named repo set becomes exactly the standing
rules' set (kg-automation, spec-kitty, spec-kitty-analyzer, spec-kitty-saas, spec-kitty-telescope,
vikunja-harness) — spec-kitty-qa leaves it. Registry path → `../diagnostics/spec-kitty-issues.md`.
The approval stop becomes: decisions outside scoped autonomy, any independent team approval
requirement, and the no-known-workaround decision. Keep the five steps (stop and diagnose;
registry check; upstream dedup with three dispositions; known workaround; STOP when none).
Remove any instruction to open a QA staging issue in spec-kitty-qa.

### T004 — Templates → `docs/diagnostics/`

- `docs/diagnostics/spec-kitty-bug-report-external-template.md` and
  `docs/diagnostics/spec-kitty-upstream-comment-template.md`: replace the pointer stubs with the
  rewritten templates. Remove `from:qa`/label lines and the exact-copy approval line (source
  comment template ~line 122) per ruling 1. Rewrite links: `../runbooks/*` stays valid from
  `docs/diagnostics/`; sibling template links become `./spec-kitty-…-template.md`.
- `git rm docs/diagnostics/spec-kitty-bug-report-template.md` (the 2026-05-28 combined template,
  already a pointer). WP02 removes its INDEX entry.

### T005 — Upgrade runbook → `docs/runbooks/spec-kitty-upgrade.md` (new, 1,325 source lines)

Mostly machine and provenance procedure, which stays. Remove company-QA material (QA pipeline,
team queue, `from:qa`). Registry links → `../diagnostics/spec-kitty-issues.md` (keep `#defects`
fragments only if the heading survives in T007). **Do not weaken** the standing rules in its §0:
version strings identify nothing; always ahead of release; numbers do not identify a line; pin +
`--force`. Work-hat (`~/.claude-work`) passages: keep as machine facts but add one sentence that
the company accounts are being shut down, if the passage instructs using them.

### T006 — Implementations companion → `docs/runbooks/spec-kitty-implementations.md` (new)

Copy and rewrite. Remove the `cli-qa.md#testing-python-and-go-explicitly` link and the QA test
passage it serves. Keep links to `spec-kitty-bug-reporting.md#scope` and
`spec-kitty-upgrade.md#…` — the fragments must match headings that exist after T002/T005.

### T007 — Registry → `docs/diagnostics/spec-kitty-issues.md` (new)

1. Copy the `0edd8a27` registry. Add the #7993 row exactly as it is in `68bad769` (find it with
   `git -C ~/repos/spec-kitty-qa show 68bad769:docs/spec-kitty-issues.md | grep -n 7993`), placed
   where `68bad769` places it.
2. Rewrite the ownership/edit rules (ruling 3): the kg-automation copy is canonical; agents add
   and retire rows **here**; remove "no edits from personal repositories" and any QA staging
   instructions. Keep the retirement sweep and the Python/Go applicability rules.
3. Links: `runbooks/…` → `../runbooks/…`. Keep `#retiring-a-row` working.
4. Do not reword row cells beyond link rewrites listed in the provenance note.
5. Write `kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/registry_rows.py`
   (stdlib only, Python 3.12): read the source with `git -C ~/repos/spec-kitty-qa show
   0edd8a27:docs/spec-kitty-issues.md` and the #7993 row from `68bad769`; parse every data row
   (skip header and `|---|` separator rows) of every table; normalise whitespace; apply the
   link rewrites parsed from the copy's provenance note; assert copy rows == source rows + the
   #7993 row, as multisets; print the differences and exit 1 on mismatch, 0 on match.
   **Positive control:** before committing, prove it can fail — delete one row in a temp copy
   and confirm exit 1 (record the command and output in the handoff note).

### T008 — Fragment checker and validation

1. Write `kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/fragments.py` (stdlib):
   for every markdown link with a fragment — `](path#frag)`, `](<path#frag>)`, `](#frag)` — in the
   seven copies and in any repo file that links to one of them (`git grep -l` on their
   filenames), skipping fenced code, resolve the target file and check the fragment equals a
   GitHub-style slug of one of its headings (lowercase; drop punctuation except `-` and `_`;
   spaces → `-`; duplicate headings get `-1`, `-2`). Exit 1 listing misses. Positive control as
   in T007.
2. Run, from the worktree, and fix until clean:
   ```bash
   git add -N docs/runbooks/spec-kitty-upgrade.md docs/runbooks/spec-kitty-implementations.md docs/diagnostics/spec-kitty-issues.md
   python3 tooling/scripts/validate_docs.py
   python3 tooling/scripts/check_doc_links.py
   python3 kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/registry_rows.py
   python3 kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/checks/fragments.py
   ```
   Then quickstart steps 1–3. Step 2 (`from:qa|status:triage|qa:failed`) must return zero hits or
   only history-framed ones; list any kept hit with its justification in the handoff note.
   Note: links from files WP02 will edit (INDEX, standing rules) may still point at old paths —
   that is WP02's job; report them, don't fix them.
3. `git -C ~/repos/spec-kitty-qa status --short --branch` must still show
   `registry/upgrade-dryrun-plan-count` at `68bad769` with no new changes caused by you.

## Definition of Done

- Seven copies present with valid frontmatter and provenance notes; combined template removed.
- `registry_rows.py` and `fragments.py` committed, each with a demonstrated failing positive control, each exiting 0.
- `validate_docs.py` passes; the link gate passes for the files this WP owns.
- Zero current company-QA requirements in the copies; user rules from the rewrite table present (quickstart step 3).
- spec-kitty-qa unchanged.
- Handoff note lists: source commits used, every kept `from:qa`-family hit with justification, positive-control evidence, and any inbound links WP02 must fix.

## Reviewer guidance

- Diff each copy against its source (`git -C ~/repos/spec-kitty-qa show 0edd8a27:<path>`): every
  deletion must be a company-QA mechanism, never a user rule. Spot-check the dedup, intent-check,
  closed-match and provenance sections word by word.
- Confirm the filing step sets no type or labels and states why.
- Run both checkers and their positive controls yourself.
- Confirm no edit outside `owned_files` and nothing in spec-kitty-qa.
