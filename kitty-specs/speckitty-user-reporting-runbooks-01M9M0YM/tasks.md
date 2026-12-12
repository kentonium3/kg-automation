# Tasks: Spec-kitty bug reporting as a user — copy runbooks into kg-automation

**Mission**: `speckitty-user-reporting-runbooks-01M9M0YM` (kentonium3/kg-automation#1216)
**Planning base / merge target**: `feat/speckitty-user-reporting-runbooks`
**Inputs**: [spec.md](spec.md), [plan.md](plan.md) (including the 2026-12-11 addendum, rulings 1–7), [research.md](research.md), [data-model.md](data-model.md), [quickstart.md](quickstart.md), [occurrence_map.yaml](occurrence_map.yaml)

## Why two WPs (lead ruling, 2026-12-11)

The work has four concerns (plan IC-01 to IC-04). Missions with more than two WPs and more than
one code lane settle to `lanes_with_coord`, which carries open defects on the installed build;
two WPs settle to `single_branch` (as in #1201's mission). IC-01 to IC-03 are one WP (the seven
copies, all under `docs/` plus mission check scripts); IC-04 is the second WP and depends on the
first, because the link gate needs the copies to exist before references point at them.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | Freeze sources and the provenance-note convention | WP01 | |
| T002 | Bug-reporting runbook: copy and rewrite for a user | WP01 | [P] |
| T003 | Workflow-fault protocol: copy and rewrite | WP01 | [P] |
| T004 | Two templates into `docs/diagnostics/`; remove the combined template | WP01 | [P] |
| T005 | Upgrade runbook: copy and rewrite | WP01 | [P] |
| T006 | Implementations companion: copy and rewrite | WP01 | [P] |
| T007 | Registry copy (+#7993 row) and `checks/registry_rows.py` | WP01 | [P] |
| T008 | `checks/fragments.py`; validate the seven copies | WP01 | |
| T009 | Standing rules: repoint issue reporting, detour protocol, registry, build ID | WP02 | |
| T010 | `.github/ISSUE_TEMPLATE/config.yml` contact link | WP02 | [P] |
| T011 | Docs navigation: INDEX, portal regeneration, per-repo upgrade, journal, coord-flatten line | WP02 | [P] |
| T012 | FR-009 handoff for the global CLAUDE.md | WP02 | [P] |
| T013 | Full quickstart sweep and gates | WP02 | |

## WP01 — Copy and rewrite the seven documents

**Prompt**: [tasks/WP01-copy-and-rewrite.md](tasks/WP01-copy-and-rewrite.md)
**Goal**: the bug-reporting runbook, fault protocol, upgrade runbook, implementations companion,
two templates and registry exist in kg-automation as canonical, user-voice documents with
provenance, and the registry and fragment checkers prove completeness. Priority P1.
**Independent test**: quickstart steps 1–4 and 6b pass on the WP branch; `validate_docs.py` passes.

T001 Freeze sources and the provenance-note convention (WP01)
T002 Bug-reporting runbook: copy and rewrite for a user (WP01)
T003 Workflow-fault protocol: copy and rewrite (WP01)
T004 Two templates into `docs/diagnostics/`; remove the combined template (WP01)
T005 Upgrade runbook: copy and rewrite (WP01)
T006 Implementations companion: copy and rewrite (WP01)
T007 Registry copy (+#7993 row) and `checks/registry_rows.py` (WP01)
T008 `checks/fragments.py`; validate the seven copies (WP01)

**Implementation sketch**: T001 first; T002–T007 touch disjoint files and can run in parallel;
T008 last. **Dependencies**: none. **Risks**: over-deleting user rules (FR-004); breaking anchors;
losing registry rows.

## WP02 — Repoint live references, hand off, verify

**Prompt**: [tasks/WP02-repoint-and-verify.md](tasks/WP02-repoint-and-verify.md)
**Goal**: every live rule and doc points at the kg-automation copies; the global CLAUDE.md change
is handed off; every quickstart check and repo gate passes. Priority P1.
**Independent test**: quickstart steps 1–7 all pass; `python3 -m pytest -q` green.

T009 Standing rules: repoint issue reporting, detour protocol, registry, build ID (WP02)
T010 `.github/ISSUE_TEMPLATE/config.yml` contact link (WP02)
T011 Docs navigation: INDEX, portal regeneration, per-repo upgrade, journal, coord-flatten line (WP02)
T012 FR-009 handoff for the global CLAUDE.md (WP02)
T013 Full quickstart sweep and gates (WP02)

**Implementation sketch**: T009–T012 in any order; T013 last. **Dependencies**: WP01.
**Risks**: the standing rules load into every session; keep wording short and imperative.
