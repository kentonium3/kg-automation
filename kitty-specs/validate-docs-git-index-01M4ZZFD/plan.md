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
**Scale/Scope**: 137 Markdown files judged today (baseline below); 3 source files, 3 existing test fixtures and 1 new test module touched.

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

Walk-based set (current `SKIP_DIRS`) and index-based set (planned: tracked files minus the 16 scope exclusions) on this checkout: **137 files each, 137 in common, 0 differences** (including 1 decision document re-admitted from `docs/design/research/`; first measured as 136 without the re-admission, corrected after the post-plan review). `SKIP_DIRS`' 24 names split into **16 scope exclusions** (`.agents .claude .codex .gemini .github .kittify .obsidian .obsidian-shared _templater-scripts _templates archive diagnostics kitty-specs research scripts tests`) and **8 untracked-artifact names** (`.codex-tmp-home .git .pytest_cache .venv .worktrees dist node_modules temp`). Method and frozen reference: `research.md` §R-3, `research/baseline-judged-files.txt`.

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
tests/docs_standards/
├── test_validator_scoping.py            # fixture gains git init/add (includes the secret-scan control)
└── test_adr_template.py                 # fixture gains git init/add
```

**Structure Decision**: single project; repository tooling under `tooling/scripts/` with tests under `tests/tooling/`, matching the existing layout. The new module sits beside its two callers, not in `scripts/lib/`, per the helper-script conventions: both consumers are in `tooling/`.

## Complexity Tracking

No charter violations to justify.

## Implementation Concern Map

> Concerns are not work packages. `/spec-kitty.tasks` decides the WP split.

### IC-01 — Shared git-index lister

- **Purpose**: one place that answers "which Markdown files does git track here?", failing closed, so both validators share it (C-004).
- **Relevant requirements**: FR-001, FR-003, C-004
- **Affected surfaces**: `tooling/scripts/repo_files.py` (new); `tooling/scripts/check_doc_links.py` (`repo_markdown_files` delegates; its docstring rationale moves with the logic)
- **Sequencing/depends-on**: none
- **Import strategy (review F4)**: `check_doc_links.py` adds its own directory to `sys.path` before `import repo_files`, mirroring `validate_docs.py:81`. That way both direct script execution and the `spec_from_file_location`/`exec_module` loader in `tests/tooling/test_doc_links.py:26-30` resolve the sibling. Verify both from a fresh process with no incidental path setup.
- **Decoding (review F8)**: decode `git ls-files -z` output as **strict** UTF-8; an undecodable name raises `RuntimeError` instead of being silently replaced and then dropped. This is the one deliberate behaviour change to `check_doc_links`: an edge it currently mishandles silently.
- **Preserved checker behaviour (review F6)**: output ordering, root-relative `Path`s, `is_excluded_content`, the deleted-from-worktree filter, `RuntimeError` text, and CLI exit/output (`check_doc_links.py:133-159,211-239`). Add separate checker tests for missing git, non-zero git, an initialized empty index, and a deleted working file. Today one test (`test_doc_links.py:229-243`) covers whichever of these its environment hits.
- **Risks**: `check_doc_links`' existing tests must stay green unmodified.

### IC-02 — validate_docs enumerates from the index

- **Purpose**: switch the frontmatter loop (`validate_docs.py:546`) from `ROOT.rglob('*.md')` to the shared lister, and split `SKIP_DIRS` into the named scope set (16 names) with the 8 artifact names dropped.
- **Relevant requirements**: FR-001, FR-002, FR-003, FR-004, FR-005, C-001, C-002
- **Affected surfaces**: `tooling/scripts/validate_docs.py` (`SKIP_DIRS` at `:129`, the loop at `:546`, `_is_decision_doc_in_skipped_category` unchanged, the secret scan at `:601` and `--staged` dispatch at `:251` untouched)
- **Sequencing/depends-on**: IC-01
- **Placement (review F9)**: enumeration happens at the frontmatter loop, **after** the `--staged` dispatch (`:251-253`), so the secret-scan-only mode never depends on enumeration.
- **Zero-judged guard (review F2)**: the validator distinguishes three sets: *raw* (index), *existing* (present in the working tree) and *judged* (after scope and the decision re-admission). An empty raw list, or an empty judged set, exits **2** before any OK output (US3). This guard lives in `validate_docs`; the checker keeps its current semantics.
- **Root semantics (review F7)**: keep `ROOT = Path('.')` (cwd) semantics. Do not switch to the checker's script-derived root (`check_doc_links.py:216`): the validator's subprocess fixtures depend on cwd.
- **Completeness limits (review F7)**: sparse checkouts (absent files are unreadable, so not judged; nothing left means exit 2), submodules (not judged; none exist today), linked worktrees (each judges its own index). Documented in the contract and covered by tests.
- **Risks**: the decision special case keys on `md.relative_to(ROOT)`; with `md = ROOT / <index path>` that still holds.

### IC-03 — Tests and evidence

- **Purpose**: prove FR-001…FR-006 non-vacuously and keep every existing validator test green on Windows and Linux.
- **Relevant requirements**: FR-001…FR-006, NFR-001, NFR-002, SC-001…SC-004
- **Affected surfaces**: `tests/tooling/test_validate_docs_enumeration.py` (new); the **three** existing validator fixture families (review F1): `tests/tooling/test_validate_docs_portal_drift.py::_seed_repo` (`:40-56`), `tests/docs_standards/test_validator_scoping.py::repo` (`:28-37`) and `tests/docs_standards/test_adr_template.py::repo` (`:62-71`). Each must copy `repo_files.py`, `git init` its `tmp_path`, and stage documents **after** the test creates them (a shared fixture helper keeps this to one copy).
- **Sequencing/depends-on**: IC-01, IC-02. The red-first tests can be written before IC-02 lands.
- **Non-vacuous outage probe (review F5)**: use a gitignored directory that is in **neither** skip set (a fixture-local `.gitignore` entry such as `ignored-probe/`), not `dist`, which is already skipped. Pair it with an untracked non-ignored file and a staged bad document as the positive control.
- **Half-by-half proof (review F5)**: (a) revert only the enumeration switch → the ignored-probe test turns red; (b) revert only the artifact-name drop → a structural test (the skip set contains no artifact names) **and** a force-added bad file under `dist/` (tracked despite `.gitignore`) turn red.
- **Secret-scan evidence (review F9)**: run `tests/docs_standards/test_validator_scoping.py::test_secret_scanning_still_covers_kitty_specs` as FR-006's positive control, and add a `--staged` test in a repo with no tracked Markdown, proving it is independent of enumeration.
- **Portability (review F8)**: exact returned paths for a name with a space and a non-ASCII character, plus an actual finding on such a file; explicit LF and CRLF fixtures; missing-git simulated by running `sys.executable` with an isolated `PATH`, not shell-specific stubs; temp-repo commits with `-c user.name/-c user.email`.
- **Baseline**: the frozen pre-change reference is `research/baseline-judged-files.txt` (137 paths), measured with `research/fileset_compare.py` using the full admission predicate.
- **Risks**: `git` on `PATH` inside pytest subprocesses on Windows; CRLF working copies; `/` paths from git versus `Path.parts`.

## Post-plan review dispositions (Codex, read-only, 2026-10-15)

`codex exec -s read-only` (codex-cli 0.162.0-alpha.17.2) on `529e4a47`, verdict "revise plan first". All 9 findings were verified against the cited code and **accepted**:

| # | Severity | Finding | Disposition |
|---|---|---|---|
| F1 | blocker | Two more validator fixture families copy the script without git | Accepted: IC-03 covers all three |
| F2 | blocker | All-missing or all-excluded listings can still end in OK | Accepted: zero-judged guard (IC-02), spec FR-003 and US3-2 amended |
| F3 | should-fix | Baseline omitted the decision re-admission | Accepted: recomputed with the full predicate → 137, frozen reference saved |
| F4 | should-fix | Sibling import breaks the test loader | Accepted: IC-01 import strategy |
| F5 | should-fix | `dist` probe is vacuous; half-by-half needs an independent artifact-split test | Accepted: IC-03 probe and proof |
| F6 | should-fix | Checker failure modes not independently tested | Accepted: IC-01 adds four tests |
| F7 | should-fix | Sparse, submodule and worktree limits; keep cwd root | Accepted: IC-02 and spec edge cases |
| F8 | should-fix | Lossy decode can silently drop non-ASCII names | Accepted: strict decode, portability tests |
| F9 | should-fix | Secret-scan control and `--staged` independence missing | Accepted: IC-02 placement, IC-03 tests |
