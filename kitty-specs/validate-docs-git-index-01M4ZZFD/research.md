# Research: Validate docs from the git index

All findings measured on office3 (Windows 11, Git for Windows 2.55.0, `core.autocrlf=true`) at `fix/validate-docs-git-index`, 2026-10-15.

## R-1 — Reuse the link checker's listing, or share it?

- **Decision**: extract the bare listing into a shared module (`tooling/scripts/repo_files.py`). `check_doc_links.repo_markdown_files()` keeps its name and signature and delegates the listing to it.
- **Rationale**: `repo_markdown_files()` (`check_doc_links.py:104`) does two things: it lists the index (`git ls-files --cached -z -- '*.md'`, failing closed on git error or empty output, and skipping index entries missing from the working tree), and it applies the link checker's own `is_excluded_content` filter. `validate_docs` has a different scope policy, so it cannot reuse the function as is. A shared bare lister gives one copy of the listing (C-004) with each tool keeping its own scope.
- **Alternatives considered**: (a) import `check_doc_links` and add a "no filter" parameter, rejected because it couples the docs validator to the link checker's policy and makes a third behaviour hidden behind a flag; (b) copy the listing into `validate_docs`, rejected by C-004.

## R-2 — What `SKIP_DIRS` actually does

`SKIP_DIRS` (`validate_docs.py:129`) has 24 names doing two jobs:

| Job | Names | Fate |
|---|---|---|
| Deliberate scope (tracked content intentionally not frontmatter-validated) | `.agents .claude .codex .gemini .github .kittify .obsidian .obsidian-shared _templater-scripts _templates archive diagnostics kitty-specs research scripts tests` (16) | Kept, renamed to a scope-exclusion set with a comment saying it is policy |
| Untracked artifacts (exist only on some machines) | `.codex-tmp-home .git .pytest_cache .venv .worktrees dist node_modules temp` (8) | Dropped; the index makes them unreachable |

- **Decision**: drop the 8; keep the 16 verbatim (C-001).
- **Note**: `_is_decision_doc_in_skipped_category` (`:510`) re-admits `doc_type: decision` files under `docs/` in a skipped category (for example `docs/design/research/`). It is unchanged; it keys on `md.relative_to(ROOT)`, which stays valid when `md = ROOT / <index path>`.

## R-3 — Baseline file set (FR-004 / SC-002)

- **Method**: `research/fileset_compare.py` parses `SKIP_DIRS` and `DECISION_SCAN_EXCLUDE` from `validate_docs.py` with `ast` (the module runs on import). It applies the **full admission predicate**: a path is judged if it has no skip segment, **or** it is a `doc_type: decision` file under `docs/` outside `archive`/`_templates`. It computes (a) the current set over `Path('.').rglob('*.md')` with `SKIP_DIRS`, and (b) the planned set over `git ls-files --cached -z -- '*.md'` (existing files only) with the 16 scope exclusions.
- **Result**: both sets have **137** files, 137 in common, 0 differences in either direction. One of them is a decision re-admission: `docs/design/research/felix-workspace-api-vs-gog-681.md`.
- **Correction (post-plan review F3)**: the first measurement (136) left out the decision re-admission. The frozen pre-change reference is `research/baseline-judged-files.txt`; the after-change check compares against that file, not a recomputation.
- **Implication**: on a clean checkout the switch is set-preserving, so FR-004 is a ratchet, as the spec labels it. The positive control (an in-scope bad file reported, the same file under an excluded directory not) is what keeps it non-vacuous.

## R-4 — Fail-closed exit code

- **Decision**: exit **2** when the listing fails (git missing, git error, empty listing, not a work tree), before any "OK" output.
- **Rationale**: `check_doc_links.main()` already uses 2 for "cannot enumerate", so that a caller reading only the exit code cannot mistake it for "found broken links" (1). `validate_docs.py` already uses 2 for its other fatal configuration errors (`:53-98`, `:200-203`). Exit 1 stays "findings".
- **Alternatives considered**: exit 1, rejected because it is indistinguishable from findings.

## R-5 — Fixtures outside git (no walk mode)

- **Decision**: subprocess fixtures run `git init`, then `git -c user.name=t -c user.email=t@t add/commit` in `tmp_path`. No production flag skips git.
- **Rationale**: once enumeration comes from git, a fixture that is not a repo correctly hits the fail-closed path (spec US3-3). `check_doc_links` keeps `walk_markdown_files()` only as a library function for fixtures; `validate_docs` is a script driven by subprocess, so a walk mode would have to be a CLI flag, which is exactly the switchable mode rejected for the link checker (see #959).
- **Consequence**: `tests/tooling/test_validate_docs_portal_drift.py::_seed_repo` must initialize git and add its seeded files, or its existing tests start failing with exit 2.

## R-6 — Windows specifics (NFR-001)

- `git ls-files` prints `/`-separated paths on Windows too. `Path(ROOT) / name` and `Path(name).parts` treat `/` as a separator on Windows, so the segment checks work unchanged.
- `core.autocrlf=true` checks Markdown out as CRLF. The frontmatter reader (`front_matter`) already passes on CRLF files (the current validator runs clean on this checkout), and enumeration does not read content, so line endings do not affect it.
- Fixture repos created under `tmp_path` inherit the system `core.autocrlf=true`. The tests must assert on findings, not on byte content, so they do not depend on the line-ending mode.
- Paths with spaces or non-ASCII: the `-z` output avoids git's quoting (`core.quotePath`) of non-ASCII names, but the current code decodes with `errors='replace'` (`check_doc_links.py:145`). A replaced character makes the path nonexistent, and the existence filter then drops it silently (post-plan review F8). **Decision**: decode strictly as UTF-8 (the encoding git uses for paths on all three platforms) and raise `RuntimeError` on failure. Tests assert exact returned paths and an actual finding on a space-and-non-ASCII name.

## R-7 — Out of scope, recorded

- **Secret scan** (`validate_docs.py:598-604`) and **`--staged` mode** (`secret_scan_staged`, `:200-248`) are untouched (C-002).
- **`tooling/hooks/pre-commit`** is a second, older hook that runs `validate_docs.py --staged` with a hard-coded `python3`. It has the same Windows interpreter-resolution defect fixed in `.githooks/pre-commit` (see #1075). It is not the active hook (`core.hooksPath=.githooks`) and is out of this mission's scope; recorded here so it isn't lost.

## R-8 — Dependencies / supply chain

No dependency is added, upgraded or removed. The listing uses the standard library and the `git` CLI, which the repository already depends on. DIRECTIVE_051 controls therefore have nothing to evaluate, and no adversarial-squad pass is required.

## R-9 — Every validator fixture family (post-plan review F1)

Three test fixtures copy `validate_docs.py` into a non-git `tmp_path` and run it by subprocess, so all three hit the new fail-closed path unless they initialize git:

| Fixture | Location | Copies |
|---|---|---|
| `_seed_repo` | `tests/tooling/test_validate_docs_portal_drift.py:40-56` | `validate_docs.py`, `doc_taxonomy.py`, `build_runbook_filter.py`, standards |
| `repo` | `tests/docs_standards/test_validator_scoping.py:28-37` | `validate_docs.py`, `doc_taxonomy.py`, standards |
| `repo` | `tests/docs_standards/test_adr_template.py:62-71` | `validate_docs.py`, `doc_taxonomy.py`, standards, strict policy |

**Decision**: each also copies `repo_files.py`, runs `git init`, and stages the documents a test creates before running the validator. A small shared helper does this so the stage-after-create step is one implementation. `test_validator_scoping.py::test_secret_scanning_still_covers_kitty_specs` (`:129`) is FR-006's existing positive control.

## R-10 — Completeness limits of index enumeration (post-plan review F7)

- **Sparse checkout**: tracked files absent from the working tree cannot be read, so they are not judged. If nothing remains to judge, the validator exits 2. The repository does not use sparse checkout (`core.sparseCheckout` unset).
- **Submodules**: the parent index lists a submodule as one gitlink, not its files, so submodule contents are not judged. A tree walk would have visited them. The repository has no `.gitmodules`.
- **Linked worktrees** (spec-kitty lanes): `git ls-files` with `cwd` at the worktree root lists that worktree's own index.
- **Shallow clones** (CI): the index is complete in a shallow clone; a smoke run covers it.
- **Root**: keep `ROOT = Path('.')` cwd semantics (`validate_docs.py:27`); the checker's script-derived root (`check_doc_links.py:216`) is not adopted.
