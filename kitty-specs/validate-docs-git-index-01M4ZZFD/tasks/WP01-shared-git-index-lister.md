---
work_package_id: WP01
title: Shared git-index lister
dependencies: []
requirement_refs:
- FR-001
- FR-003
- C-004
- NFR-001
planning_base_branch: fix/validate-docs-git-index
merge_target_branch: fix/validate-docs-git-index
branch_strategy: Planning artifacts for this mission were generated on fix/validate-docs-git-index. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into fix/validate-docs-git-index unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-validate-docs-git-index-01M4ZZFD
base_commit: f8dc01904e683e2163b2942ba6c3470e506a0a6a
created_at: '2026-10-15T15:45:04.596555+00:00'
subtasks:
- T001
- T002
- T003
- T004
phase: Phase 1 - Foundation
agent: claude
history:
- at: '2026-10-15T15:26:34Z'
  actor: tasks
  action: Prompt generated via /spec-kitty.tasks (plan IC-01; research R-1, R-6; post-plan review F4, F6, F8)
agent_profile: python-pedro
authoritative_surface: tooling/scripts/repo_files.py
create_intent:
- tooling/scripts/repo_files.py
- tests/tooling/test_repo_files.py
execution_mode: code_change
model: claude-opus-5-5
owned_files:
- tooling/scripts/repo_files.py
- tooling/scripts/check_doc_links.py
- tests/tooling/test_repo_files.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP01 – Shared git-index lister

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter (`python-pedro`), and behave according to its guidance before parsing the rest of this prompt.

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the reviewer's feedback is the first thing to read. Address every point before anything else.

## Objectives & Success Criteria

Create **one** implementation of "the Markdown files git tracks in this work tree" in a new module, `tooling/scripts/repo_files.py`, and make `check_doc_links.py` use it **without any change to its observable behaviour** except one deliberate edge: strict decoding of names. WP02 and WP03 build on this module; `validate_docs.py` is *not* touched here.

Done when:
- `tooling/scripts/repo_files.py` exports `tracked_markdown(root: Path) -> list[Path]` per `contracts/validate-docs-enumeration.md` §2.
- `check_doc_links.repo_markdown_files(root)` returns exactly what it returned before, for every input it handled before, by calling `tracked_markdown` and applying `is_excluded_content`.
- `tests/tooling/test_doc_links.py` passes **unmodified** (do not edit it; it is not in this WP's `owned_files`).
- New `tests/tooling/test_repo_files.py` covers each failure mode separately (T003).
- Both entry points import the sibling: direct execution (`python tooling/scripts/check_doc_links.py`) and the test loader (`importlib.util.spec_from_file_location`, `tests/tooling/test_doc_links.py:26-30`).

## Context & Constraints

- Spec: FR-001, FR-003, C-004, NFR-001 (`kitty-specs/validate-docs-git-index-01M4ZZFD/spec.md`).
- Plan: IC-01, and post-plan review findings F4, F6 and F8 (`plan.md`, "Post-plan review dispositions").
- Research: R-1 (why share instead of reuse), R-6 (Windows: `/` paths, strict decoding).
- Contract: `contracts/validate-docs-enumeration.md` §2.
- **Current code to move** (`tooling/scripts/check_doc_links.py:104-159`, `repo_markdown_files`): it runs `git ls-files --cached -z -- "*.md"` with `cwd=root`, raises `RuntimeError` on `OSError` (git absent), on a non-zero exit (with git's stderr), and on an empty listing. It decodes with `errors="replace"` and returns `[Path(n) for n in names if (root / n).is_file() and not is_excluded_content(Path(n))]`.
- Charter: pytest coverage for non-trivial scripts; **no dead code** (the new module has a live caller once T002 lands); fixtures mirror real inputs.
- Platform: this mission runs on office3 (Windows 11, Git for Windows, `core.autocrlf=true`) and must also pass Linux CI.
- Do not edit `validate_docs.py`, any `tests/docs_standards/` file, or `tests/tooling/test_doc_links.py`.

## Branch Strategy

- **Planning base branch**: `fix/validate-docs-git-index`
- **Final merge target**: `fix/validate-docs-git-index` (landing on `main` is a separate merge after `spec-kitty consolidate`)
- Execution worktrees are allocated per computed lane from `lanes.json`; work in the worktree `spec-kitty agent action implement` gives you, never in the repository root checkout.

Implementation command:

```bash
spec-kitty agent action implement WP01 --agent claude --mission validate-docs-git-index-01M4ZZFD
```

## Subtasks & Detailed Guidance

### Subtask T001 – `tooling/scripts/repo_files.py`: `tracked_markdown(root)`

**Purpose**: the single listing implementation (C-004), with no scope policy of its own.

**Steps**:
1. Create `tooling/scripts/repo_files.py` with a module docstring that carries the **rationale** now in `repo_markdown_files`' docstring (`check_doc_links.py:105-130`): why the index rather than a walk, why not `--others --exclude-standard`, the trade that unstaged files are not judged, and why it must never fall back or return `[]`. Keep the history (the 52 phantom findings; see #959) as context.
2. Implement:
   ```python
   def tracked_markdown(root: Path) -> list[Path]:
       try:
           proc = subprocess.run(["git", "ls-files", "--cached", "-z", "--", "*.md"],
                                 cwd=root, capture_output=True, check=False)
       except OSError as exc:  # git absent
           raise RuntimeError(f"cannot enumerate repo markdown in {root}: {exc}") from exc
       if proc.returncode != 0:
           raise RuntimeError(f"git ls-files failed in {root}: "
                              f"{proc.stderr.decode('utf-8', 'replace').strip()}")
       try:
           text = proc.stdout.decode("utf-8")          # STRICT: never 'replace'
       except UnicodeDecodeError as exc:
           raise RuntimeError(f"git ls-files printed a name that is not valid UTF-8 in {root}: {exc}") from exc
       names = [n for n in text.split("\0") if n]
       if not names:
           raise RuntimeError(f"git ls-files returned no markdown in {root} -- refusing to report "
                              "a clean scan for a repository that could not be enumerated")
       return [Path(n) for n in names if (root / n).is_file()]
   ```
   - The three existing messages must stay **byte-identical**, because `check_doc_links` callers and tests may match them. Only the decode message is new.
   - Keep git's order (it is sorted by path); do not sort or deduplicate.
   - Paths stay root-relative `Path` objects built from git's `/`-separated names. `Path("a/b.md")` is correct on Windows.
   - Stderr decoding may stay `'replace'`: it only feeds an error message.
3. Keep the module stdlib-only (`subprocess`, `pathlib`), with `from __future__ import annotations` to match the siblings.

**Files**: `tooling/scripts/repo_files.py` (new, about 60–80 lines with docstrings).

**Validation**: `python -c "import sys; sys.path.insert(0,'tooling/scripts'); from repo_files import tracked_markdown; from pathlib import Path; print(len(tracked_markdown(Path('.'))))"` from the repository root prints a count above 0.

### Subtask T002 – `check_doc_links.repo_markdown_files()` delegates

**Purpose**: one listing implementation, with the checker's scope applied on top and nothing else changed.

**Steps**:
1. In `tooling/scripts/check_doc_links.py`, after the existing imports (`:55-62`), add the sibling import exactly as `validate_docs.py:81-82` does for `doc_taxonomy`:
   ```python
   sys.path.insert(0, str(Path(__file__).resolve().parent))
   from repo_files import tracked_markdown  # noqa: E402
   ```
   Insert the directory only if it isn't already present (`if ... not in sys.path`), so repeated loader calls don't grow `sys.path`.
2. Replace the body of `repo_markdown_files(root)` with:
   ```python
   return [p for p in tracked_markdown(root) if not is_excluded_content(p)]
   ```
   Keep its name, signature and return type. Trim its docstring to what it now does (git's listing, plus the checker's exclusions) and point to `repo_files` for the rationale, so the long rationale is not duplicated.
3. Leave `walk_markdown_files`, `is_scratch`, `is_excluded_content`, `broken_links` and `main` untouched. `main` still turns `RuntimeError` into exit 2 (`check_doc_links.py:216-223`).

**Files**: `tooling/scripts/check_doc_links.py` (net reduction of about 40 lines).

**Validation**: `grep -n "ls-files" tooling/scripts/*.py` shows the command only in `repo_files.py` (C-004).

### Subtask T003 – Lister tests (`tests/tooling/test_repo_files.py`) [P]

**Purpose**: each failure mode tested on its own (post-plan review F6). Today `test_enumeration_failure_raises_rather_than_reporting_clean` (`test_doc_links.py:229-243`) covers whichever mode its environment hits.

**Steps**: load the module the way `test_doc_links.py` loads the checker (`spec_from_file_location` on `REPO_ROOT / "tooling" / "scripts" / "repo_files.py"`). Use a local `_git_repo(root)` helper like `test_doc_links.py:181-193` (`git init -q`, `user.email`, `user.name`), and run every git call with `capture_output=True`. Tests:
1. **Happy path, exact paths**: tracked `docs/a.md` and `docs/naïve résumé.md` (a space and non-ASCII) plus an untracked `docs/untracked.md` and an ignored `ignored/x.md` (via `.gitignore`). Assert the result equals `[Path("docs/a.md"), Path("docs/naïve résumé.md")]` exactly: order, and no untracked or ignored files.
2. **Missing git**: `monkeypatch.setattr(module.subprocess, "run", raiser)`, where `raiser` raises `FileNotFoundError("git")`. Expect `RuntimeError` whose message starts with `cannot enumerate repo markdown in`. This is deterministic on every platform and needs no PATH stub.
3. **Non-zero git**: `monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))` and call it on a plain, non-git `tmp_path / "plain"`. Expect `RuntimeError` starting `git ls-files failed in`. The ceiling variable makes this independent of where `$TMPDIR` sits.
4. **Empty index**: `_git_repo(tmp_path)` with no files. Expect `RuntimeError` containing `returned no markdown`.
5. **Deleted working file**: track and commit `a.md` and `b.md`, then delete `b.md` from disk only. Expect `[Path("a.md")]`.
6. **Undecodable name**: monkeypatch `subprocess.run` to return an object with `returncode=0`, `stdout=b"ok.md\0\xff\xfe.md\0"` and `stderr=b""`. Expect `RuntimeError` mentioning `not valid UTF-8`. This is the strict-decode change (F8). Note that the old code returned `[ok.md]` here, silently dropping the second name.
7. **Positive control for the existence filter**: on the same fixture as test 5, assert that `b.md` *is* in `git ls-files` output (so the filter, not git, removed it).

**Files**: `tests/tooling/test_repo_files.py` (new, about 120–160 lines).

**Validation**: `.venv/Scripts/python.exe -m pytest -q tests/tooling/test_repo_files.py` on office3 (`.venv/bin/python` on Linux) is all green.

### Subtask T004 – Checker non-regression and fresh-process import

**Purpose**: prove nothing about `check_doc_links` changed apart from strict decoding, from **both** entry points (F4).

**Steps**:
1. **Before** starting T002, capture a baseline from the worktree root: `python tooling/scripts/check_doc_links.py --json > before.json; echo $?`. Keep it outside the repository (for example under your session's scratch directory), never in `kitty-specs/`.
2. After T002: re-run and `diff` against the baseline. The output and exit code must be identical.
3. `pytest -q tests/tooling/test_doc_links.py`: green, and `git diff --stat -- tests/tooling/test_doc_links.py` is empty.
4. Fresh-process loader check from a **different cwd** (for example the worktree's parent directory), with no `PYTHONPATH`:
   ```bash
   python -c "import importlib.util as u; s=u.spec_from_file_location('cdl', r'<worktree>/tooling/scripts/check_doc_links.py'); m=u.module_from_spec(s); s.loader.exec_module(m); print(m.repo_markdown_files.__module__)"
   ```
   It must import cleanly (`repo_files` resolved through the inserted `sys.path`).
5. Record the before/after equality and the loader check in the implement output for the reviewer.

## Test Strategy

The spec requires tests (FR rows carry testable criteria; the charter requires pytest for non-trivial scripts). T003 tests use real git repos except where determinism needs injection: missing git, and an undecodable name, which NTFS cannot hold. Run the touched suites on office3 (Windows) and rely on CI for Linux.

## Risks & Mitigations

- **Observable checker change**: mitigated by byte-identical messages, git's order kept, and the T004 before/after diff.
- **Sibling import only works from one entry point**: mitigated by the T004 fresh-process loader check.
- **`sys.path` growth from repeated loads**: guard the insert.
- **Windows non-ASCII**: git stores paths as UTF-8 and prints them verbatim under `-z`; test 1 asserts exact equality.

## Review Guidance

- `ls-files` appears in exactly one file (C-004).
- `test_doc_links.py` is unmodified; the before/after `check_doc_links --json` diff is empty.
- Each failure mode has its own test, and each can fail: for example, reverting strict decode (back to `errors="replace"`) makes test 6 **fail**, because the old code returns `[Path("ok.md")]` instead of raising. That is what proves the test is real.
- No dead code: `repo_files.tracked_markdown` has a live caller (`check_doc_links`).

## Progress & Status

Subtask completion is event-sourced: `spec-kitty agent tasks mark-status T001 T002 --status done --mission validate-docs-git-index-01M4ZZFD`.
