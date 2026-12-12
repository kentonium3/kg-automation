---
work_package_id: WP02
title: Repoint live references, hand off, verify
dependencies:
- WP01
requirement_refs:
- C-002
- C-004
- FR-008
- FR-009
- NFR-001
- SC-001
- SC-003
planning_base_branch: feat/speckitty-user-reporting-runbooks
merge_target_branch: feat/speckitty-user-reporting-runbooks
branch_strategy: Planning artifacts for this mission were generated on feat/speckitty-user-reporting-runbooks. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into feat/speckitty-user-reporting-runbooks unless the human explicitly redirects the landing branch.
subtasks:
- T009
- T010
- T011
- T012
- T013
agent: claude
history: []
agent_profile: implementer-ivan
authoritative_surface: .agents/rules/
create_intent:
- docs/handoff/2026-12-11-global-claude-md-speckitty-pointers.md
execution_mode: code_change
owned_files:
- .agents/rules/cross-repo-standing-rules.md
- .github/ISSUE_TEMPLATE/config.yml
- docs/INDEX.md
- docs/DEVELOPER_PORTAL.md
- docs/runbooks/spec-kitty-per-repo-upgrade.md
- docs/runbooks/spec-kitty-coord-flatten-workaround.md
- docs/diagnostics/spec-kitty-workflow-journal.md
- docs/handoff/2026-12-11-global-claude-md-speckitty-pointers.md
role: implementer
---

# Work Package Prompt: WP02 — Repoint live references, hand off, verify

## ⚡ Do This First: Load Agent Profile

Before reading anything else, load your assigned agent profile using the `/spk-charter-profile-load` skill (the profile named in this file's `agent_profile` frontmatter: `implementer-ivan`). Adopt its identity, governance scope and boundaries for the whole work package.

## Branch Strategy

- **Planning/base branch**: `feat/speckitty-user-reporting-runbooks`
- **Final merge target**: `feat/speckitty-user-reporting-runbooks`
- Execution worktrees are allocated per computed lane from `lanes.json`; `/spec-kitty.implement` provides the actual worktree and base branch. Never pick a base branch yourself.
- Implement command: `spec-kitty agent action implement WP02 --agent <name> --mission speckitty-user-reporting-runbooks-01M9M0YM`
- Depends on WP01 (the copies must exist before references point at them).

## Objective

Point every live rule and document that sends an agent to spec-kitty-qa's procedure at the
kg-automation copies WP01 created, hand off the out-of-repo pointer change, and prove the whole
mission with the quickstart checks and repo gates.

## Read first

- `kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/spec.md`, `plan.md` (Addendum rulings
  3, 6, 7), `research.md` R5 (the reference classification), `occurrence_map.yaml` (what to edit
  and what is excepted), `quickstart.md`.
- WP01's handoff note (inbound links it flagged for you).

## Standing rules for this WP

- **C-002: do not edit the historical set** listed in `occurrence_map.yaml` exceptions
  (`.agents/autonomous-run-guard/**`, `docs/design/architecture/**`, `scripts/decommission/**`,
  `deploys/applied/**`, `docs/handoff/**` except your new file, the QA-pipeline and work-hat
  runbooks, `tooling/scripts/check_doc_links.py`, `kitty-specs/**`).
- **C-001: never modify spec-kitty-qa.** **C-004: never edit `~/.claude/CLAUDE.md`** — T012 hands
  it off.
- Never touch `.github/workflows/`. Scoped `git add`; no `@mentions`; trailers as in WP01.
- "Copy", never "move": the spec-kitty-qa originals still exist and are spec-kitty's.

## Subtasks

### T009 — `.agents/rules/cross-repo-standing-rules.md`

This file is imported into every agent session (both accounts) through `~/.claude/CLAUDE.md`.
Keep it short and imperative; change only what this mission requires.

- **Build identification section:** full-procedure pointer →
  `~/repos/kg-automation/docs/runbooks/spec-kitty-upgrade.md`. Keep "if that runbook's paths do not
  match the machine you are on, that is the bug — fix the runbook".
- **Issue reporting — SINGLE-TRACK section:** canonical procedure →
  `~/repos/kg-automation/docs/runbooks/spec-kitty-bug-reporting.md`; templates →
  `~/repos/kg-automation/docs/diagnostics/spec-kitty-{bug-report-external,upstream-comment}-template.md`;
  registry → `~/repos/kg-automation/docs/diagnostics/spec-kitty-issues.md`. Rewrite the ⛔ bullet that
  calls the kg-automation runbooks "retired pointers": they are canonical again since 2026-12-11.
  Keep "do not create kg-automation tracking issues for spec-kitty defects" (single-track still
  holds; only the procedure's home changed). Add one line: reports are filed as an outside user
  of the open-source project (no team labels or triage; see the runbook).
- **Detour protocol section:** protocol and registry paths → the kg-automation copies. The
  "⚠ Canonical procedure lives in ONE place" line names the kg-automation runbook. The registry
  sentence about committing rows without review now refers to the kg-automation registry.
- Add one dated sentence at the top of the issue-reporting section: "Moved home 2026-12-11
  (#1216): the procedure was copied from spec-kitty-qa, whose originals remain there unchanged."
- After editing: `grep -n 'spec-kitty-qa' .agents/rules/cross-repo-standing-rules.md` — any
  remaining hit must be that history sentence.

### T010 — `.github/ISSUE_TEMPLATE/config.yml`

Contact link URL → `https://github.com/kentonium3/kg-automation/blob/main/docs/runbooks/spec-kitty-bug-reporting.md`;
"about" text: spec-kitty bugs are filed upstream as a user following the kg-automation runbook;
no kg-automation tracking issue; other tooling bugs use the Bug form with `area/tooling`.
Validate YAML (`python3 -c "import yaml,sys;yaml.safe_load(open('.github/ISSUE_TEMPLATE/config.yml'))"`).

### T011 — Navigation and remaining live text

- `docs/INDEX.md`: entries for all seven canonical documents (four runbooks under the runbooks
  group; registry and two templates under diagnostics) with one-line descriptions saying they are
  canonical and user-voice; drop the "superseded pointer" wording; remove the combined template's
  entry (WP01 deleted the file); fix line ~186 that names the spec-kitty-qa upgrade runbook.
  Leave the office4 work-hat runbook entry alone.
- `docs/runbooks/spec-kitty-per-repo-upgrade.md`: its pointer (~line 19) → `spec-kitty-upgrade.md`
  (relative sibling link). If its frontmatter/title says DEPRECATED-pointer, keep it a short
  pointer but to the kg-automation runbook.
- `docs/diagnostics/spec-kitty-workflow-journal.md` line ~16 → the kg-automation runbook.
- `docs/runbooks/spec-kitty-coord-flatten-workaround.md:134`: "dual-track bug filing" →
  describe it as the single-track user-voice procedure.
- `docs/DEVELOPER_PORTAL.md`: regenerate with `python3 tooling/scripts/build_runbook_filter.py --write`
  (do not hand-edit the generated block). Check the result lists the restored runbooks without
  SUPERSEDED/DEPRECATED labels; if a non-generated part names them as superseded, fix that by hand.

### T012 — FR-009 handoff: `docs/handoff/2026-12-11-global-claude-md-speckitty-pointers.md`

A short note for the agent-bus lead (cross-machine rollout of `~/.claude/CLAUDE.md`, which lives
in dotfiles and is read by both accounts on every machine). Frontmatter per repo standards
(`doc_type: note`, `status: active`). Contents: the exact current text of `~/.claude/CLAUDE.md`
lines naming spec-kitty-qa runbooks/templates (currently ~390–391, in the work-account section:
"Issue-reporting doctrine and templates for work repos live in ~/repos/spec-kitty-qa/docs/…"),
the proposed replacement pointing at the kg-automation copies, and why (#1216; Kent now files as a
user). Read `~/.claude/CLAUDE.md` to quote it; do not edit it. Also list which agent-memory files
name spec-kitty-qa procedure paths (`grep -rl 'spec-kitty-qa/docs' ~/.claude/projects/*/memory/`)
so the lead session can update them after merge.

### T013 — Full verification sweep

Run every quickstart step (1, 2, 3, 4, 5, 6, 6b, 7) from the worktree, after `git add -N` of any
new file, plus `python3 -m pytest -q` (the link gate lives in pytest). All must pass. For step 5,
the only allowed remaining hits are the copies' provenance notes and the T009 history sentence.
Paste each command with its exit code into the handoff note.

## Definition of Done

- No live rule or doc points at a spec-kitty-qa procedure path (quickstart step 5 clean apart from the allowed hits).
- INDEX lists the seven documents; the portal is regenerated; YAML valid.
- Handoff note for the global CLAUDE.md exists and quotes current text accurately.
- Quickstart 1–7 and 6b pass; `validate_docs.py`, `check_doc_links.py` and `pytest -q` pass.
- Nothing in the C-002 historical set, spec-kitty-qa or `~/.claude/CLAUDE.md` changed.

## Reviewer guidance

- Read the standing-rules diff in full: every changed sentence must be required by FR-008, and
  the single-track, scoped-autonomy and no-`@mention` rules must be intact.
- Re-run quickstart step 5 and `pytest -q` yourself.
- Check the handoff quotes the real current CLAUDE.md text.
