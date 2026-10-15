# Implementation Plan: Validate docs from the git index

**Branch**: `fix/validate-docs-git-index` | **Date**: 2026-10-15 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/validate-docs-git-index-01M4ZZFD/spec.md`

## Summary

`tooling/scripts/validate_docs.py` decides which Markdown files to frontmatter-check by walking the working tree and skipping `SKIP_DIRS`. That set mixes a deliberate scope policy with a drifting list of untracked-artifact names. This mission enumerates the frontmatter scan from the git index instead (the treatment `check_doc_links.py` received; see #959). It splits the two jobs, keeps the scope policy exactly, and fails closed when the index cannot be read. The git-index listing becomes one shared helper in `tooling/scripts/`, used by both validators, so it is not copied a third time (C-004).

## Engineering Alignment (confirmed 2026-10-15, decision `01M4ZZWT0TNPGS06HSM8P7KFRK`)

1. **Shared lister.** Extract the bare "Markdown files git tracks" listing from `check_doc_links.repo_markdown_files()` into a small shared module in `tooling/scripts/`. Each validator applies its own scope on top: `check_doc_links` keeps `is_excluded_content`; `validate_docs` applies its named scope-exclusion set and its unchanged decision-document special case.
2. **Fail closed; no walk mode.** If the listing fails (git missing or erroring, an empty result, or not inside a work tree), `validate_docs.py` exits **2**, distinct from 1 ("findings"), matching `check_doc_links`. Subprocess fixture tests `git init` and `git add` their temp repos. No production flag that skips git is added; inferred or switchable modes were rejected for the link checker (see #959).

## Technical Context

**Language/Version**: Python 3 (3.8+ floor, as the pre-commit hook's interpreter probe enforces). CI runs Ubuntu `python3`; office3 runs 3.13 (repo `.venv`) and 3.12 (system).
**Primary Dependencies**: Python standard library (`subprocess`, `pathlib`) plus the `git` CLI, already required by `check_doc_links.py`. PyYAML stays the validator's only third-party dependency. No new dependencies.
**Storage**: N/A. Read-only over the repository's tracked files.
**Testing**: pytest under `tests/tooling/`, mainly subprocess tests that seed a `git init`-ed `tmp_path` (the existing `test_validate_docs_portal_drift.py` pattern, updated to init git), plus a live run against the real repository. Red-then-green for FR-002, after `test_gitignored_scratch_is_not_scanned`.
**Target Platform**: The pre-commit hook (`.githooks/pre-commit`) on Linux, macOS and Windows (Git for Windows bash), and Docs CI (`.github/workflows/docs-ci.yml`, Ubuntu).
**Project Type**: single (repository tooling scripts).
**Performance Goals**: the whole pre-commit doc gate stays under 5 s on office3 (NFR-002; 2.3 s measured on 2026-10-14). One `git ls-files` call replaces an `rglob` over the tree, so no slowdown is expected.
**Constraints**: scope policy unchanged (C-001); secret scan untouched (C-002), including `--staged`; tooling only, no deploy and no audited surface (C-003); no third copy of the listing (C-004).
**Scale/Scope**: about 136 Markdown files judged today (baseline below); 3 source files and 2–3 test files touched.

## Charter Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Charter rule | Status | How the plan meets it |
|---|---|---|
| Doc validation mandatory in CI | ✅ | The same command (`python tooling/scripts/validate_docs.py`) and the same exit-0 contract are kept; only enumeration changes. Docs CI needs no change. |
| pytest coverage for non-trivial scripts | ✅ | New tests for FR-001…FR-006; the existing portal-drift tests are kept and updated. |
| Fixtures mirror real inputs | ✅ | Fixture docs copy real frontmatter shapes from tracked `docs/` files, not invented ones. |
| No dead code | ✅ | The shared lister has two live callers (both validators), verified by grep before `for_review`. |
| Integration verification (feasibility-scaled) | ✅ | Form (a), pre-merge live exercise: run the changed validator against the real repository and the full pre-commit hook. The hook also runs it on every commit, including spec-kitty's own commits. Not a deployed service; no post-merge canary needed. |
| Change-risk tier | ✅ | Tier 3 (Python script). No pre-flight checklist. |
| Rebaseline obligation (see #557) | ✅ | Not an audited surface → `Rebaseline: not required — tooling/scripts/ and tests/ are not audited surfaces`. |
| Branch strategy (spec-kitty merges to `main`) | ⚠ noted | specify requires a non-protected topic branch, so this mission's planning and merge target is `fix/validate-docs-git-index`. Landing on `main` is a separate merge after `spec-kitty consolidate`. Recorded, not a violation. |
| Sparse-checkout staleness recovery after merge | ✅ | `git status` and recovery after consolidate (see quickstart). |

Post-design re-check (after Phase 1): no new gaps. The design adds one module with two callers and no new dependency.

## Baseline (measured 2026-10-15, before any change)

Walk-based set (current `SKIP_DIRS`) and index-based set (planned: tracked files minus the 16 scope exclusions) on this checkout: **136 files each, 136 in common, 0 differences**. `SKIP_DIRS`' 24 names split into **16 scope exclusions** (`.agents .claude .codex .gemini .github .kittify .obsidian .obsidian-shared _templater-scripts _templates archive diagnostics kitty-specs research scripts tests`) and **8 untracked-artifact names** (`.codex-tmp-home .git .pytest_cache .venv .worktrees dist node_modules temp`). Method: `research.md` §R-3.

## Project Structure

### Documentation (this mission)

```
kitty-specs/validate-docs-git-index-01M4ZZFD/
├── spec.md
├── plan.md            # this file
├── research.md        # Phase 0
├── data-model.md      # Phase 1
├── quickstart.md      # Phase 1
├── contracts/
│   └── validate-docs-enumeration.md   # Phase 1: CLI exit codes + shared lister contract
├── checklists/requirements.md
└── tasks.md           # /spec-kitty.tasks (not created here)
```

### Source Code (repository root)

```
tooling/scripts/
├── repo_files.py          # NEW: shared git-index lister (name settled in contracts/)
├── check_doc_links.py     # repo_markdown_files() delegates listing to repo_files; keeps its own exclusion filter
└── validate_docs.py       # frontmatter loop enumerates via repo_files; SKIP_DIRS → OUT_OF_SCOPE_DIRS; exit 2 on listing failure
tests/tooling/
├── test_doc_links.py                    # unchanged behaviour; still passes
├── test_validate_docs_portal_drift.py   # fixture gains git init/add
└── test_validate_docs_enumeration.py    # NEW: FR-001..FR-006 + edge cases
```

**Structure Decision**: single project; repository tooling under `tooling/scripts/` with tests under `tests/tooling/`, matching the existing layout. The new module sits beside its two callers, not in `scripts/lib/`, per the helper-script conventions: both consumers are in `tooling/`.

## Complexity Tracking

No charter violations to justify.

## Implementation Concern Map

> Concerns are not work packages. `/spec-kitty.tasks` decides the WP split.

### IC-01 — Shared git-index lister

- **Purpose**: one place that answers "which Markdown files does git track here?", failing closed, so both validators share it (C-004).
- **Relevant requirements**: FR-001, FR-003, C-004
- **Affected surfaces**: `tooling/scripts/repo_files.py` (new), `tooling/scripts/check_doc_links.py` (`repo_markdown_files` delegates; its docstring rationale moves with the logic)
- **Sequencing/depends-on**: none
- **Risks**: `check_doc_links` behaviour must not change. Its own tests (`test_doc_links.py`, including `test_gitignored_scratch_is_not_scanned` and the empty/failed-listing cases at `:220`/`:243`) are the guard and must stay green unmodified.

### IC-02 — validate_docs enumerates from the index

- **Purpose**: switch the frontmatter loop (`validate_docs.py:546`) from `ROOT.rglob('*.md')` to the shared lister, and split `SKIP_DIRS` into the named scope set plus nothing else.
- **Relevant requirements**: FR-001, FR-002, FR-004, FR-005, C-001, C-002
- **Affected surfaces**: `tooling/scripts/validate_docs.py` (`SKIP_DIRS` at `:129`, the loop at `:546`, `_is_decision_doc_in_skipped_category` unchanged, the secret scan at `:601` untouched)
- **Sequencing/depends-on**: IC-01
- **Risks**: the decision-document special case reads `md.relative_to(ROOT)`; index paths are root-relative, so the join must keep that working. Exit-code semantics: a listing failure must be exit 2 and must be reached before any "OK" output.

### IC-03 — Tests and evidence

- **Purpose**: prove FR-001…FR-006 non-vacuously and keep the existing suite green on Windows and Linux.
- **Relevant requirements**: FR-001…FR-006, NFR-001, NFR-002, SC-001…SC-004
- **Affected surfaces**: `tests/tooling/test_validate_docs_enumeration.py` (new), `tests/tooling/test_validate_docs_portal_drift.py` (fixture gains `git init`/`git add`)
- **Sequencing/depends-on**: IC-01, IC-02. The red-first tests can be written before IC-02 lands.
- **Risks**: Windows: `git` on `PATH` inside pytest subprocesses, CRLF working copies, and `/` paths from git versus `Path.parts`. Committer identity in temp repos needs `-c user.name/-c user.email` (no global identity on CI runners). Half-by-half proof for the compound change: revert the enumeration switch and the `SKIP_DIRS` split in turn; each must turn a test red.
