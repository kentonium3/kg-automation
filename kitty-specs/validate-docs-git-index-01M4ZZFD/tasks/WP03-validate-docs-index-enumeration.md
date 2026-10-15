---
work_package_id: WP03
title: validate_docs enumerates from the git index
dependencies:
- WP01
- WP02
requirement_refs:
- FR-001
- FR-002
- FR-003
- FR-004
- FR-005
- FR-006
- NFR-001
- NFR-002
- C-001
- C-002
- C-003
- SC-001
- SC-002
- SC-003
- SC-004
planning_base_branch: fix/validate-docs-git-index
merge_target_branch: fix/validate-docs-git-index
branch_strategy: Planning artifacts for this mission were generated on fix/validate-docs-git-index. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into fix/validate-docs-git-index unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-validate-docs-git-index-01M4ZZFD
base_commit: f8dc01904e683e2163b2942ba6c3470e506a0a6a
created_at: '2026-10-15T16:48:08.092268+00:00'
subtasks:
- T009
- T010
- T011
- T012
- T013
phase: Phase 2 - Core behavior
agent: claude
history:
- at: '2026-10-15T15:26:34Z'
  actor: tasks
  action: Prompt generated via /spec-kitty.tasks (plan IC-02 + IC-03 part 2; research R-2…R-4, R-6, R-10; post-plan review F2, F3, F5, F7, F9)
agent_profile: python-pedro
authoritative_surface: tooling/scripts/validate_docs.py
create_intent:
- tests/tooling/test_validate_docs_enumeration.py
execution_mode: code_change
model: claude-opus-5-5
owned_files:
- tooling/scripts/validate_docs.py
- tests/tooling/test_validate_docs_enumeration.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP03 – validate_docs enumerates from the git index

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter (`python-pedro`), and behave according to its guidance before parsing the rest of this prompt.

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the reviewer's feedback is the first thing to read. Address every point before anything else.

## Objectives & Success Criteria

Make the frontmatter scan in `tooling/scripts/validate_docs.py` judge exactly the **tracked, in-scope** Markdown files: the git index via WP01's `repo_files.tracked_markdown`, minus the 16 deliberate scope exclusions, plus the unchanged decision-document re-admission. Drop the 8 untracked-artifact names. Exit **2** on a listing failure or an empty judged set, before any OK. Leave the secret scan and `--staged` mode exactly as they are.

Done when:
- FR-001…FR-006 pass via `tests/tooling/test_validate_docs_enumeration.py`, and every test that asserts new behaviour **was red before the change** (T009 records this).
- The compound change is proved half by half (T012).
- `pytest tests/tooling/ tests/docs_standards/` is green on office3, and green in Linux CI after push.
- The quickstart's live checks pass, and the judged set matches `research/baseline-judged-files.txt` (137 paths) (T013).

## Context & Constraints

- Spec: FR-001…FR-006, NFR-001, NFR-002, C-001…C-004, SC-001…SC-004; US1–US3 and the edge cases (`spec.md`).
- Plan: IC-02, IC-03, and the post-plan review dispositions F2, F3, F5, F7 and F9 (`plan.md`).
- Research: R-2 (the two jobs `SKIP_DIRS` does, with the 16 and 8 name lists), R-3 (137-file baseline), R-4 (exit 2), R-6 (Windows), R-10 (completeness limits).
- Contract: `contracts/validate-docs-enumeration.md` §1 (exit codes, ordering rule, root, limits).
- **Current code** (verify line numbers in your worktree):
  - `SKIP_DIRS` at `validate_docs.py:129-133`; its comment about `dist` at `:134-137`.
  - `SECRET_SCAN_SKIP_DIRS` at `:144-146`, **untouched** (C-002).
  - The sibling import `sys.path.insert(...)` plus `from doc_taxonomy import …` at `:81-82`.
  - `--staged` dispatch at `:251-253` (`secret_scan_staged()` always exits), **untouched**; it runs before the frontmatter scan.
  - `DECISION_SCAN_EXCLUDE` and `_is_decision_doc_in_skipped_category(md)` at `:518-543`, **unchanged**. It keys on `md.relative_to(ROOT)`.
  - The frontmatter loop at `:546` (`for md in ROOT.rglob('*.md'):`) with the skip test at `:547`.
  - The secret scan at `:598-617` (its own `ROOT.rglob('*')`), **untouched**.
  - The report at the end: `ERRORS` → print, then `sys.exit(1)`; otherwise `print('validate_docs: OK')`.
- `ROOT = Path('.')` (`:27`): keep cwd semantics (F7). Do not adopt `check_doc_links`' script-derived root.
- WP02's helper `tests/tooling/validator_repo.py` (`make_validator_repo`, `git`, `run_validator(repo, *args, stage=True)`) already makes every fixture a git repo. Use it; don't modify it (it is WP02's).

## Branch Strategy

- **Planning base branch**: `fix/validate-docs-git-index`
- **Final merge target**: `fix/validate-docs-git-index` (landing on `main` is a separate merge after `spec-kitty consolidate`)
- Execution worktrees are allocated per computed lane from `lanes.json`. This WP depends on WP01 and WP02, so their changes are in your lane; work only in the worktree `implement` gives you.

Implementation command:

```bash
spec-kitty agent action implement WP03 --agent claude --mission validate-docs-git-index-01M4ZZFD
```

## Subtasks & Detailed Guidance

### Subtask T009 – Red-first tests (`tests/tooling/test_validate_docs_enumeration.py`)

**Purpose**: specify the behaviour as tests that fail on today's validator, before touching it (tactic `acceptance-test-first`; non-vacuity per `acceptance-criteria-non-vacuity`).

**Steps**:
1. Import `from tests.tooling.validator_repo import make_validator_repo, git, run_validator`. Build documents with real frontmatter shapes; copy the shape of a tracked runbook, for example `title`, `doc_type: runbook`, `status: draft` (charter: fixtures mirror real inputs).
2. Write these tests. **Run them against the unchanged validator first and record which fail.** The "pre-change" column says what to expect; anything else is a finding to report.

| # | Test | Setup | Expect after | Pre-change |
|---|---|---|---|---|
| 1 | ignored dir is invisible (FR-002, SC-001) | `.gitignore`: `ignored-probe/`; `ignored-probe/x.md` with no frontmatter; one good tracked doc | exit 0, no finding naming `ignored-probe` | **red** (walk sees it) |
| 2 | untracked file is not judged (FR-001) | good tracked doc staged; `docs/new.md` with no frontmatter, **not** staged (`run_validator(..., stage=False)`) | exit 0 | **red** |
| 3 | staged bad doc is reported (positive control for 1–2) | as #2 but staged | exit 1, finding names `new.md` | green |
| 4 | scope exclusion preserved (FR-004 control) | same bad doc tracked at `kitty-specs/m/bad.md` **and** at `docs/bad.md` | exit 1; finding for `docs/bad.md`, none for `kitty-specs` | green |
| 5 | decision re-admission preserved | `docs/design/research/rfc.md` with `doc_type: decision` and an invalid `status: active` | finding names `rfc.md` | green |
| 6 | empty judged set fails closed (FR-003, F2) | only `kitty-specs/m/a.md` tracked (in scope for nothing) | exit 2, stderr starts `validate_docs: cannot enumerate --`, no `validate_docs: OK` on stdout | **red** (exit 0) |
| 7 | empty index fails closed | `git init`, no Markdown tracked | exit 2 | **red** |
| 8 | not a work tree fails closed (US3-3) | plain dir; env `GIT_CEILING_DIRECTORIES` = parent of `tmp_path`; run `sys.executable validate_docs.py` directly | exit 2 | **red** |
| 9 | missing git fails closed | run with env `PATH` set to an empty temp dir; keep `SYSTEMROOT`/`SystemRoot` on Windows so Python starts; use `sys.executable` (absolute) | exit 2 | **red** |
| 10 | all tracked files missing from disk (sparse-like, F7) | track and commit `docs/a.md`, delete it from disk only | exit 2 | **red** |
| 11 | `--staged` is independent of enumeration (F9, FR-006) | repo with no tracked Markdown; stage a file with no secret | `validate_docs.py --staged` exit 0 | green (ratchet) |
| 12 | non-ASCII and space names (edge case, R-6) | `docs/naïve résumé.md` with bad frontmatter, staged | exit 1, finding names it | green |
| 13 | CRLF and LF docs both judged the same (NFR-001) | two good docs, one written with `\r\n` bytes, one with `\n` | exit 0 | green |
| 14 | linked worktree judges its own index (F7) | commit a good doc; `git worktree add`; add a bad doc only in the worktree, staged there | running in the worktree: exit 1; in the main repo: exit 0 | green (ratchet: the walk also judges the worktree's own files) |
| 15 | force-added `dist/` file is judged (FR-005, half (b)) | `.gitignore` `/dist/`; `git add -f dist/bad.md` | exit 1, finding names `dist` | **red** (`dist` skipped) |
| 16 | structural: no artifact names in the scope set (FR-005, SC-004) | `ast`-parse `validate_docs.py`, read the scope-exclusion set | contains none of `.codex-tmp-home .git .pytest_cache .venv .worktrees dist node_modules temp`, and equals the 16 names in research R-2 | **red** |

3. Keep each test's fixture minimal and self-contained, and give each a docstring stating the requirement it pins.
4. Commit nothing yet; T010 makes them green.

**Files**: `tests/tooling/test_validate_docs_enumeration.py` (new, about 250–350 lines).

### Subtask T010 – Enumerate from the index; split `SKIP_DIRS`

**Steps**:
1. Next to the existing sibling import (`:81-82`), add `from repo_files import tracked_markdown  # noqa: E402`.
2. Replace `SKIP_DIRS` (`:129-137`) with `OUT_OF_SCOPE_DIRS`. These are the **16** names from research R-2, verbatim: `.agents .claude .codex .gemini .github .kittify .obsidian .obsidian-shared _templater-scripts _templates archive diagnostics kitty-specs research scripts tests`. Give it a comment saying this is **policy** (tracked content deliberately not frontmatter-validated) and that untracked artifacts never need listing because the scan reads the git index (see #959, #963). Delete the `dist` comment.
3. Update the comments that name `SKIP_DIRS`: `:143` (the secret scanner once reused it) and `:510`, `:598`. Keep the history; just name `OUT_OF_SCOPE_DIRS` where the text describes the current set.
4. Replace the loop header at `:546-547` with an enumeration step **before** the loop:
   ```python
   try:
       _tracked = tracked_markdown(ROOT)
   except RuntimeError as exc:
       print(f"validate_docs: cannot enumerate -- {exc}", file=sys.stderr)
       sys.exit(2)
   _judged = [ROOT / rel for rel in _tracked
              if not any(seg in rel.parts for seg in OUT_OF_SCOPE_DIRS)
              or _is_decision_doc_in_skipped_category(ROOT / rel)]
   if not _judged:
       print("validate_docs: cannot enumerate -- no tracked Markdown left to judge after scope "
             f"({len(_tracked)} tracked)", file=sys.stderr)
       sys.exit(2)
   for md in _judged:
       fm = front_matter(md)
       ...  # body unchanged
   ```
   `ROOT / rel` with `ROOT = Path('.')` gives the same relative path objects `rglob` produced, so finding messages are byte-identical to today's (they print `md`). Verify this in T013.
5. Do **not** touch `SECRET_SCAN_SKIP_DIRS`, the secret-scan loop, or `secret_scan_staged`.

### Subtask T011 – Fail-closed ordering and `--staged` placement

**Steps**:
1. Confirm that nothing prints `validate_docs: OK`, or any finding, before the enumeration step. Earlier sections print only on fatal configuration errors, which already exit 2.
2. Confirm the `--staged` dispatch (`:251-253`) still precedes the enumeration, so `--staged` never lists the index (test 11).
3. Confirm the decision re-admission still sees `docs/design/research/` files (test 5), and that the real decision document `docs/design/research/felix-workspace-api-vs-gog-681.md` is in the judged set on the real repository (T013).

### Subtask T012 – Half-by-half proof

**Purpose**: the change has two independent halves. The enumeration switch makes untracked and ignored files invisible; the artifact-name drop makes tracked files in those names visible. Each must have a test that goes red when only that half is reverted (tactic `acceptance-criteria-non-vacuity`, "prove compound fixes half by half").

**Steps**:
1. **Revert half (a) only**: temporarily restore `ROOT.rglob('*.md')` enumeration while keeping `OUT_OF_SCOPE_DIRS`. Expect tests 1, 2 and 6–10 red. Test 15 stays **green** here, because the restored walk also sees the force-added `dist/` file. That is exactly why half (b) needs its own red tests (15 under the original skip set, and 16). Record the result.
2. **Revert half (b) only**: keep index enumeration but add the 8 artifact names back to the scope set. Expect tests 15 and 16 red, and 1–14 unaffected. Record the result.
3. Restore the full change; everything green. Do this in the working tree only. Don't commit the reverts; record the before/after pass and fail lists in the implement output.

### Subtask T013 – Evidence (quickstart)

**Steps** (run from the worktree root, on office3; record the outputs):
1. `.venv/Scripts/python.exe -m pytest -q tests/tooling/ tests/docs_standards/`: all green. Report counts. (Use the main checkout's `.venv` if the worktree has none.)
2. **FR-006 control**: `pytest -q "tests/docs_standards/test_validator_scoping.py::test_secret_scanning_still_covers_kitty_specs"`: passes.
3. **Live run**: `python tooling/scripts/validate_docs.py; echo $?` gives `validate_docs: OK`, exit 0. Then `time bash .githooks/pre-commit`: passes in under 5 s (NFR-002).
4. **SC-001 outage probe**: `mkdir -p .tmp-home/probe && printf '# no frontmatter\n' > .tmp-home/probe/x.md`. The validator exits 0 with no `.tmp-home` finding. Before the change this exact probe exited 1 with `.tmp-home\probe\x.md: Missing YAML front-matter`, measured on 2026-10-15. Remove the probe afterwards.
5. **FR-004 / SC-002 file set**: compare the judged set with `kitty-specs/validate-docs-git-index-01M4ZZFD/research/baseline-judged-files.txt` (137 paths). Compute the post-change set with the **production predicate**: `tracked_markdown(ROOT)`, then `OUT_OF_SCOPE_DIRS`, then `_is_decision_doc_in_skipped_category`, mirroring T010's comprehension in a small one-off script outside the repository. Report equality, or account for any difference by index changes since 2026-10-15 (`git log --diff-filter=AD --name-only -- '*.md'`).
6. **Message format**: with one deliberately bad doc staged in a scratch copy, the finding line format matches the pre-change format.

## Test Strategy

Tests are required by the spec. T009 is red-first; T012 proves each half independently; T013 is the live, pre-merge integration check (charter form (a)). Windows evidence comes from office3; Linux evidence from CI on the pushed branch.

## Risks & Mitigations

- **OK on an empty scan**: the zero-judged guard plus tests 6–10.
- **Losing the decision re-admission**: test 5 plus T013 step 5 (the real RFC is in the set).
- **Secret scan or `--staged` changed by accident**: test 11, the FR-006 control, and a diff review showing no change in those sections.
- **Windows**: `/` paths from git versus `Path.parts` (tests 12 and 16 on office3); a missing-git test needs `SYSTEMROOT` kept in the environment.
- **Hook or CI behaviour**: the hook and Docs CI invoke the same command; T013 step 3 runs the hook.

## Review Guidance

- The red-first record exists (which tests were red pre-change), and the half-by-half record shows each half has its own red test.
- `OUT_OF_SCOPE_DIRS` equals the 16 names exactly; none of the 8 artifact names appears in it.
- No change in `SECRET_SCAN_SKIP_DIRS`, the secret-scan loop or `secret_scan_staged`.
- Exit 2 paths print one `validate_docs: cannot enumerate --` line on stderr and never print OK.
- The judged set equals the 137-path baseline (or every difference is accounted for).

## Progress & Status

Subtask completion is event-sourced: `spec-kitty agent tasks mark-status T009 T010 T011 T012 T013 --status done --mission validate-docs-git-index-01M4ZZFD`.
