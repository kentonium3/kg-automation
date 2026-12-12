# Implementation Plan: Spec-kitty bug reporting as a user: copy runbooks into kg-automation

**Branch**: `feat/speckitty-user-reporting-runbooks` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/spec.md`

## Summary

Copy seven documents from `spec-kitty/spec-kitty-qa` (bug-reporting runbook, workflow-fault
protocol, upgrade runbook, implementations companion, two report templates, issue registry) into
kg-automation, rewrite the copies for an outside user of the open-source project, make them the
canonical procedure, and repoint every live rule and doc at them. spec-kitty-qa is read, never
written. This is a documentation and rules mission: no code, no deploy, no audited surface.

## Engineering Alignment

- **Source of truth**: spec-kitty-qa `origin/main`, fetched at copy time; the commit is recorded in
  each copy's provenance note (C-003). At planning time `origin/main` is `0edd8a27`. The local
  checkout sits on an unpushed branch (`registry/upgrade-dryrun-plan-count`, commit `68bad769`)
  whose only extra content is the spec-kitty/spec-kitty#7993 registry row; that row is taken from
  `68bad769` (FR-007). The local checkout is not switched, reset or pulled (C-001); reads use
  `git show origin/main:<path>` after a read-only `git fetch`.
- **Reporting posture (FR-005, research R2)**: Kent's account still has maintain + triage on
  spec-kitty/spec-kitty and spec-kitty-open-packs (measured 2026-12-11). Reporting as a user means
  **not using** those retained rights: file with upstream's own bug template (title prefix
  `[bug] `, issue type Bug, its section headings), apply no labels, priority, milestone or status,
  and leave triage to the maintainers. The runbook records both the measurement and the posture.
- **Layout (research R3)**: runbooks go to `docs/runbooks/`; the registry and the two templates go
  to `docs/diagnostics/` (this repo's home for active troubleshooting material, where the
  template pointer stubs already live). Relative links are rewritten for that layout.
- **Rewrite rule (FR-003/FR-004)**: remove a company-QA requirement; keep a user rule. Historical
  rationale that names company practice may stay only when framed as history. When unsure, keep
  the rule and drop the team-specific mechanism.

## Technical Context

**Language/Version**: Markdown (CommonMark + GitHub-flavoured tables), YAML frontmatter per `docs/design/standards/allowed-values.json`; Python 3.12 only for the existing repo gates
**Primary Dependencies**: none added. Existing gates: `tooling/scripts/validate_docs.py` (pre-commit + Docs CI), `tooling/scripts/check_doc_links.py` (pytest link gate), `validate_architecture_data.py`
**Storage**: files in git
**Testing**: Docs CI, `pytest` (the link gate lives in pytest — see memory "Docs CI green ≠ CI green"), plus mission-specific grep checks in `quickstart.md`
**Target Platform**: kg-automation repo docs, read by agents on office4, the Mac and office2
**Project Type**: single (documentation)
**Performance Goals**: N/A
**Constraints**: C-001 spec-kitty-qa untouched; C-002 historical mentions untouched; C-003 provenance per copy; C-004 global CLAUDE.md via agent-bus lead only
**Scale/Scope**: ~2,600 source lines across 7 documents; ~6 live reference files repointed; 3 pointer stubs replaced, 1 removed

## Charter Check

- **Directive 5 (machine-readable wins, docs current)**: the copies become the single canonical
  source; stubs are replaced rather than duplicated. Pass.
- **DIRECTIVE_035 (bulk edit)**: `change_mode: bulk_edit`; `occurrence_map.yaml` classifies every
  category and lists the C-002 exceptions. Pass.
- **Change-risk tier**: Tier 4 (docs/metadata) for the copies; `.github/ISSUE_TEMPLATE/config.yml`
  is a repo config link, Tier 4. No `.github/workflows/` change. No audited surface, so no
  rebaseline (`Rebaseline: not required — documentation only`).
- **Architecture docs standing requirement**: no service, credential, port or data flow changes.
  `docs/INDEX.md` is updated (signal-to-doc-map `runbook-added`).
- **Issue-First**: kentonium3/kg-automation#1216.

No violations; Complexity Tracking not needed.

## Project Structure

### Documentation (this mission)

```
kitty-specs/speckitty-user-reporting-runbooks-01M9M0YM/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── occurrence_map.yaml
└── checklists/requirements.md
```

### Source (repository root)

```
docs/runbooks/spec-kitty-bug-reporting.md            # stub → canonical (copy + rewrite)
docs/runbooks/spec-kitty-workflow-fault-protocol.md  # stub → canonical (copy + rewrite)
docs/runbooks/spec-kitty-upgrade.md                  # new (copy + rewrite)
docs/runbooks/spec-kitty-implementations.md          # new (copy + rewrite)
docs/runbooks/spec-kitty-per-repo-upgrade.md         # repoint
docs/diagnostics/spec-kitty-issues.md                # new (registry copy)
docs/diagnostics/spec-kitty-bug-report-external-template.md  # stub → canonical template
docs/diagnostics/spec-kitty-upstream-comment-template.md     # stub → canonical template
docs/diagnostics/spec-kitty-bug-report-template.md   # removed (superseded combined template)
docs/diagnostics/spec-kitty-workflow-journal.md      # repoint
docs/INDEX.md                                        # entries updated/added
.agents/rules/cross-repo-standing-rules.md           # repoint (issue reporting, detour, build ID)
.github/ISSUE_TEMPLATE/config.yml                    # contact link → kg-automation runbook
docs/handoff/2026-12-11-global-claude-md-speckitty-pointers.md  # FR-009 handoff for the bus lead
```

**Structure Decision**: keep the source's runbook/registry/template split, mapped onto this repo's
`docs/runbooks/` and `docs/diagnostics/` directories (research R3).

## Implementation Concern Map

### IC-01 — Bug-reporting set

- **Purpose**: Make the bug-reporting runbook, the fault protocol and the two templates kg-automation's canonical user-voice procedure.
- **Relevant requirements**: FR-001, FR-003, FR-004, FR-005, FR-006, NFR-001, NFR-003, C-003
- **Affected surfaces**: `docs/runbooks/spec-kitty-bug-reporting.md`, `docs/runbooks/spec-kitty-workflow-fault-protocol.md`, `docs/diagnostics/spec-kitty-bug-report-external-template.md`, `docs/diagnostics/spec-kitty-upstream-comment-template.md`, `docs/diagnostics/spec-kitty-bug-report-template.md` (removed)
- **Sequencing/depends-on**: none
- **Risks**: the 551-line runbook interleaves team mechanics with user rules; over-deletion loses dedup/evidence rules (FR-004 guard). Links to `qa-verdict-writer.md`/`cli-qa.md` must go.

### IC-02 — Upgrade set

- **Purpose**: Make the upgrade runbook and its implementations companion canonical in kg-automation without weakening the provenance-not-version rule.
- **Relevant requirements**: FR-001, FR-002, FR-003, FR-004, NFR-001, C-003
- **Affected surfaces**: `docs/runbooks/spec-kitty-upgrade.md`, `docs/runbooks/spec-kitty-implementations.md`
- **Sequencing/depends-on**: none
- **Risks**: 1,325 lines; machine/hat specifics (work hat, office3, Windows) are facts about machines, not company QA, and mostly stay. Overlap with `spec-kitty-per-repo-upgrade.md` is resolved by keeping that file as the per-repo companion and pointing it at the new runbook (no merge of the two).

### IC-03 — Registry

- **Purpose**: Bring every registry row and workaround into kg-automation as the canonical registry.
- **Relevant requirements**: FR-007, NFR-002, C-003
- **Affected surfaces**: `docs/diagnostics/spec-kitty-issues.md`
- **Sequencing/depends-on**: none
- **Risks**: row-count proof must use the same row definition on source and copy; the #7993 row comes from a different commit than the rest.

### IC-04 — Live references and handoff

- **Purpose**: Point every live rule and doc at the kg-automation copies and hand off the out-of-repo pointers.
- **Relevant requirements**: FR-008, FR-009, SC-001, SC-003, C-002, C-004
- **Affected surfaces**: `.agents/rules/cross-repo-standing-rules.md`, `.github/ISSUE_TEMPLATE/config.yml`, `docs/INDEX.md`, `docs/runbooks/spec-kitty-per-repo-upgrade.md`, `docs/diagnostics/spec-kitty-workflow-journal.md`, `docs/handoff/2026-12-11-global-claude-md-speckitty-pointers.md`
- **Sequencing/depends-on**: IC-01, IC-02, IC-03 (targets must exist for the link gate)
- **Risks**: the standing-rules file is imported into every session's global CLAUDE.md; wording must stay imperative and short. Memory updates and the bus message happen after merge (not repo work).

## Addendum 2026-12-11 — post-plan Codex review (rulings 1–7)

Codex (`codex exec`, read-only, personal account, 2026-12-11) returned CHANGES REQUESTED with
seven significant findings; all were verified against the files and accepted. These rulings
amend the plan; where they conflict with text above, the ruling wins.

1. **Approval gates follow the current standing rule.** The sources mandate Kent's exact-copy
   approval before filing (bug-reporting §219, fault protocol §53, comment template §122). The
   copies replace that with the scoped-autonomy rule in `.agents/rules/cross-repo-standing-rules.md`
   (investigated technical reports publish without per-action copy approval). Keep AI attribution;
   keep "escalate decisions beyond authorized scope"; never state that Kent reviewed copy he did not.
2. **Intent check without QA tooling.** `scripts/upstream_dedup.py` is spec-kitty-qa tooling and is
   not copied. The copy keeps the intent check as a required step, with executable commands:
   `gh search issues` / `gh issue list --search` over open **and** closed upstream issues, and
   `rg` over the selected implementation's tests in the local clone (Python `tests/`, Go
   `*_test.go`), reading each hit and its docstring/comment. Closed-issue fix evidence stays.
3. **Authority sections rewritten for the destination.** The fault protocol's named repo set is
   replaced by the current set in the standing rules (kg-automation, spec-kitty,
   spec-kitty-analyzer, spec-kitty-saas, spec-kitty-telescope, vikunja-harness); spec-kitty-qa
   leaves it. The registry's "no edits from personal repositories" rule is replaced: the
   kg-automation registry is canonical and agents add and retire rows there (R6). QA staging-issue
   instructions are removed.
4. **Registry check compares rows, not counts.** Quickstart step 4 is replaced: parse every data
   row of every table in the source registry (`0edd8a27`) and the copy; assert the copy contains
   each source row (cell text compared after applying only the link rewrites recorded in the
   copy's provenance note) plus exactly the #7993 row from `68bad769`, and nothing else. The check
   exits non-zero on any difference. Workaround and retirement-condition text is part of the row.
5. **FR-005 separates measurement, capability and posture.** Measured: Kent's account has
   maintain+triage (an outside contributor would not). Capability: GitHub drops label and type
   arguments from users without triage, and upstream's template sets type Bug only when filed
   through the web form. Posture: the runbook files with the template's title prefix and section
   shape and **sets no type, labels, priority, milestone or status** by CLI/API; classification is
   left to upstream (the web form may apply Bug itself). Research R2 is amended accordingly.
6. **Two more live surfaces.** `docs/DEVELOPER_PORTAL.md` (lists the stubs as SUPERSEDED/DEPRECATED)
   and `docs/runbooks/spec-kitty-coord-flatten-workaround.md:134` ("dual-track bug filing") are
   live and join IC-04 and the occurrence map. The portal's runbook filter is regenerated with
   `python3 tooling/scripts/build_runbook_filter.py --write`, per `docs/runbooks/doc-maintenance.md`.
   `docs/INDEX.md` lists all seven canonical documents.
7. **Anchor integrity is checked separately.** The link gate strips fragments and skips unstaged
   files. Add a fragment audit (quickstart step 6b): for every `](…#frag)` and `](#frag)` link in
   the copies and in files linking to them, confirm the fragment matches a GitHub-style slug of a
   heading in the target. Stage new files before running the link gate.
