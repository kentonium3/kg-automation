# Tasks: Validate docs from the git index

**Mission**: `validate-docs-git-index-01M4ZZFD` · **Issue**: kentonium3/kg-automation#963
**Branch**: `fix/validate-docs-git-index` (planning base = merge target; landing on `main` is a separate merge after consolidate)
**Inputs**: [spec.md](spec.md) · [plan.md](plan.md) (IC-01…IC-03 + post-plan review dispositions F1–F9) · [research.md](research.md) (R-1…R-10) · [data-model.md](data-model.md) · [contracts/validate-docs-enumeration.md](contracts/validate-docs-enumeration.md) · [quickstart.md](quickstart.md)

The WPs are a strict chain (WP01 → WP02 → WP03). WP01 creates the shared lister that both later WPs need: WP02's fixtures copy it and WP03's validator imports it. WP02 migrates every existing validator fixture to a git-initialized repo while the validator still walks the tree. That is safe before the switch, and it means WP03's switch lands with the existing suite already compatible.

## Subtask Index

| ID | Description | WP | Parallel |
|----|-------------|----|----------|
| T001 | `tooling/scripts/repo_files.py`: `tracked_markdown(root)` with strict decode and fail-closed listing | WP01 | |
| T002 | `check_doc_links.repo_markdown_files()` delegates to `repo_files`; sibling import via `sys.path` | WP01 | |
| T003 | Lister tests: missing git, non-zero git, empty index, deleted working file, undecodable name, exact non-ASCII paths | WP01 | [P] |
| T004 | Checker non-regression: `test_doc_links.py` unmodified and green; fresh-process import from script and from loader | WP01 | |
| T005 | `tests/tooling/validator_repo.py`: shared helper (copy scripts, `git init`, stage-then-run) | WP02 | |
| T006 | Migrate `test_validate_docs_portal_drift.py::_seed_repo` to the helper | WP02 | [P] |
| T007 | Migrate `test_validator_scoping.py::repo` and `test_adr_template.py::repo` to the helper | WP02 | [P] |
| T008 | Prove the migrated suites green against the **unchanged** validator (Windows + Linux) | WP02 | |
| T009 | Red-first enumeration tests in `tests/tooling/test_validate_docs_enumeration.py` | WP03 | |
| T010 | `validate_docs.py`: frontmatter scan via `repo_files`; `SKIP_DIRS` → `OUT_OF_SCOPE_DIRS` (16), artifact names dropped | WP03 | |
| T011 | Fail closed: exit 2 on listing failure or an empty judged set, before any OK; placement after `--staged` | WP03 | |
| T012 | Half-by-half proof, structural skip-set test, force-added `dist/` file | WP03 | |
| T013 | Evidence: 137-file baseline comparison, `.tmp-home` probe, secret-scan control, hook timing | WP03 | |

---

## WP01 — Shared git-index lister (IC-01)

- **Goal**: one implementation of "the Markdown files git tracks here", failing closed, used by `check_doc_links` with no change in its behaviour (C-004).
- **Priority**: P1 (foundation for WP02 and WP03).
- **Independent test**: `pytest tests/tooling/test_repo_files.py tests/tooling/test_doc_links.py` is green, and `test_doc_links.py` has no diff.
- **Prompt**: [tasks/WP01-shared-git-index-lister.md](tasks/WP01-shared-git-index-lister.md)
- **Dependencies**: none.

Included subtasks:

T001 `tooling/scripts/repo_files.py`: `tracked_markdown(root)` with strict decode and fail-closed listing (WP01)
T002 `check_doc_links.repo_markdown_files()` delegates to `repo_files`; sibling import via `sys.path` (WP01)
T003 Lister tests: missing git, non-zero git, empty index, deleted working file, undecodable name, exact non-ASCII paths (WP01)
T004 Checker non-regression: `test_doc_links.py` unmodified and green; fresh-process import from script and from loader (WP01)

**Implementation sketch**: move the listing body of `repo_markdown_files()` (`check_doc_links.py:104-159`) into `repo_files.tracked_markdown()` minus `is_excluded_content`, switch to strict UTF-8 decoding, and have `repo_markdown_files()` call it and apply its own filter. Then add the tests.
**Risks**: changing `check_doc_links`' observable behaviour (ordering, `RuntimeError` text, exit codes); a sibling import that works only from one entry point.

---

## WP02 — Existing validator fixtures become git repos (IC-03, part 1)

- **Goal**: every test that runs `validate_docs.py` in a `tmp_path` does so in a git-initialized repo whose files are staged at run time, while the validator is still unchanged.
- **Priority**: P1 (without it WP03 breaks three test modules).
- **Independent test**: `pytest tests/tooling/test_validate_docs_portal_drift.py tests/docs_standards/` is green against the unchanged validator, with the same test count as before.
- **Prompt**: [tasks/WP02-git-initialized-validator-fixtures.md](tasks/WP02-git-initialized-validator-fixtures.md)
- **Dependencies**: WP01 (the helper copies `repo_files.py`).

Included subtasks:

T005 `tests/tooling/validator_repo.py`: shared helper (copy scripts, `git init`, stage-then-run) (WP02)
T006 Migrate `test_validate_docs_portal_drift.py::_seed_repo` to the helper (WP02)
T007 Migrate `test_validator_scoping.py::repo` and `test_adr_template.py::repo` to the helper (WP02)
T008 Prove the migrated suites green against the **unchanged** validator (Windows + Linux) (WP02)

**Implementation sketch**: one helper module provides `make_validator_repo(tmp_path, *, scripts, standards, policy_text=None)`, `git(repo, *args)` and `run_validator(repo, *args)`. `run_validator` runs `git add -A` and then the validator. Each fixture family is rewritten to use it, without changing what any test asserts.
**Risks**: a test that relies on an *unstaged* file; committer identity on CI; Windows `git` warnings on stderr polluting assertions that read stderr.

---

## WP03 — validate_docs enumerates from the index (IC-02 + IC-03, part 2)

- **Goal**: the frontmatter scan judges exactly the tracked, in-scope Markdown; the 8 artifact names are gone; listing failures and empty judged sets exit 2; the secret scan and `--staged` are unchanged.
- **Priority**: P1 (the mission's outcome).
- **Independent test**: `pytest tests/tooling/ tests/docs_standards/` is green; the quickstart's live checks pass; the judged set equals `research/baseline-judged-files.txt`.
- **Prompt**: [tasks/WP03-validate-docs-index-enumeration.md](tasks/WP03-validate-docs-index-enumeration.md)
- **Dependencies**: WP01, WP02.

Included subtasks:

T009 Red-first enumeration tests in `tests/tooling/test_validate_docs_enumeration.py` (WP03)
T010 `validate_docs.py`: frontmatter scan via `repo_files`; `SKIP_DIRS` → `OUT_OF_SCOPE_DIRS` (16), artifact names dropped (WP03)
T011 Fail closed: exit 2 on listing failure or an empty judged set, before any OK; placement after `--staged` (WP03)
T012 Half-by-half proof, structural skip-set test, force-added `dist/` file (WP03)
T013 Evidence: 137-file baseline comparison, `.tmp-home` probe, secret-scan control, hook timing (WP03)

**Implementation sketch**: write the tests first and watch the new-behaviour ones fail, then change the loop at `validate_docs.py:546`. Prove each half of the compound change independently, and record the live evidence.
**Risks**: losing the decision-document re-admission; reporting OK on an empty scan; touching the secret scan by accident.

## Parallelization

None across WPs: it is a strict chain. Within WP01, T003 can proceed alongside T002 once T001 exists; within WP02, T006 and T007 are independent file migrations.

## MVP

All three WPs are needed for the outcome. WP01 alone is a safe, behaviour-preserving refactor that can land on its own.
