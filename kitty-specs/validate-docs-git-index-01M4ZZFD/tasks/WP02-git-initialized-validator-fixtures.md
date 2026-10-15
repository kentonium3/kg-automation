---
work_package_id: WP02
title: Git-initialized validator fixtures
dependencies:
- WP01
requirement_refs:
- NFR-001
- FR-006
planning_base_branch: fix/validate-docs-git-index
merge_target_branch: fix/validate-docs-git-index
branch_strategy: Planning artifacts for this mission were generated on fix/validate-docs-git-index. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into fix/validate-docs-git-index unless the human explicitly redirects the landing branch.
base_branch: kitty/mission-validate-docs-git-index-01M4ZZFD
base_commit: f8dc01904e683e2163b2942ba6c3470e506a0a6a
created_at: '2026-10-15T16:33:13.206384+00:00'
subtasks:
- T005
- T006
- T007
- T008
phase: Phase 1 - Foundation
agent: claude
history:
- at: '2026-10-15T15:26:34Z'
  actor: tasks
  action: Prompt generated via /spec-kitty.tasks (plan IC-03 part 1; research R-5, R-9; post-plan review F1)
agent_profile: python-pedro
authoritative_surface: tests/tooling/validator_repo.py
create_intent:
- tests/tooling/validator_repo.py
execution_mode: code_change
model: claude-opus-5-5
owned_files:
- tests/tooling/validator_repo.py
- tests/tooling/test_validate_docs_portal_drift.py
- tests/docs_standards/test_validator_scoping.py
- tests/docs_standards/test_adr_template.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP02 – Git-initialized validator fixtures

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter (`python-pedro`), and behave according to its guidance before parsing the rest of this prompt.

## ⚠️ IMPORTANT: Review Feedback

If this WP was returned from review, the reviewer's feedback is the first thing to read. Address every point before anything else.

## Objectives & Success Criteria

WP03 makes `validate_docs.py` enumerate from the git index and **fail closed (exit 2) outside a git work tree**. Three existing test fixture families copy the validator into a plain `tmp_path` and run it by subprocess, so they would all start failing. This WP moves them onto **one** shared helper that makes `tmp_path` a git repo and stages its contents immediately before each validator run. The validator is still **unchanged** during this WP: every migrated test must pass against today's tree-walking validator, with the same count.

Done when:
- `tests/tooling/validator_repo.py` exists and is the only place that builds a validator fixture repo and runs the validator in it.
- `test_validate_docs_portal_drift.py`, `test_validator_scoping.py` and `test_adr_template.py` use it, and **no test assertion changed**. Only setup and invocation changed.
- The same tests pass, with the same count, before and after, on office3 (Windows) and in Linux CI.

## Context & Constraints

- Plan: IC-03 (fixture migration), post-plan review **F1** (`plan.md`). Research **R-5** (no walk mode; fixtures `git init`) and **R-9** (the inventory of the three families).
- The three families (verify the line numbers; they are from `fix/validate-docs-git-index` at plan time):

  | Family | Location | Copies | Runs the validator via |
  |---|---|---|---|
  | `_seed_repo` | `tests/tooling/test_validate_docs_portal_drift.py:40-56` | `validate_docs.py`, `doc_taxonomy.py`, `build_runbook_filter.py`, `allowed-values.json` | `_run_validate(cwd)` (`:116`); the fixture also runs `build_runbook_filter.py --write` (`:102`) |
  | `repo` | `tests/docs_standards/test_validator_scoping.py:28-37` | `validate_docs.py`, `doc_taxonomy.py`, `allowed-values.json`, `validator-policy.json` | `run(repo)` (`:40`) |
  | `repo` | `tests/docs_standards/test_adr_template.py:62-71` | `validate_docs.py`, `doc_taxonomy.py`, `allowed-values.json`, a strict policy | inline `subprocess.run` (`:86`) |

- Tests write their documents **after** the fixture runs, so the helper must stage at **run** time, not at fixture time.
- `test_validator_scoping.py::test_secret_scanning_still_covers_kitty_specs` (`:129`) is FR-006's positive control. It must keep passing unchanged here and in WP03.
- House style for shared test helpers: `from tests.<pkg>.<module> import …` (for example `tests/canary/ledger_reconcile.py`, imported by `tests/canary/test_ledger_reuse.py:27`). `tests/`, `tests/tooling/` and `tests/docs_standards/` are packages.
- Do not modify `tooling/scripts/` (WP01 and WP03 own them) or `tests/tooling/test_doc_links.py`.

## Branch Strategy

- **Planning base branch**: `fix/validate-docs-git-index`
- **Final merge target**: `fix/validate-docs-git-index` (landing on `main` is a separate merge after `spec-kitty consolidate`)
- Execution worktrees are allocated per computed lane from `lanes.json`. This WP depends on WP01, so its lane includes WP01's lister; work only in the worktree that `implement` gives you.

Implementation command:

```bash
spec-kitty agent action implement WP02 --agent claude --mission validate-docs-git-index-01M4ZZFD
```

## Subtasks & Detailed Guidance

### Subtask T005 – `tests/tooling/validator_repo.py`

**Purpose**: one implementation of "a fixture repo the validator accepts, staged as it would be at commit time".

**Steps**:
1. Create `tests/tooling/validator_repo.py`, a plain module (not a `test_` file) with a docstring explaining why fixtures must be git repos: from WP03 onwards the validator judges the git index and refuses to run outside a work tree (spec US3, contract §1).
2. Provide:
   ```python
   REPO_ROOT = Path(__file__).resolve().parents[2]
   SCRIPTS = REPO_ROOT / "tooling" / "scripts"
   STANDARDS = REPO_ROOT / "docs" / "design" / "standards"

   def git(repo: Path, *args: str) -> subprocess.CompletedProcess: ...
       # subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
       #                 "-c", "core.autocrlf=false", *args], cwd=repo, check=True, capture_output=True)

   def make_validator_repo(tmp_path: Path, *, scripts=("validate_docs.py", "doc_taxonomy.py", "repo_files.py"),
                           standards=("allowed-values.json", "validator-policy.json"),
                           policy_text: str | None = None) -> Path:
       # mkdir tooling/scripts and docs/design/standards; copy each named file that exists in the
       # real repo; write policy_text to validator-policy.json when given; `git init -q`; return tmp_path

   def run_validator(repo: Path, *args: str, stage: bool = True) -> subprocess.CompletedProcess:
       # if stage: git(repo, "add", "-A")  -- stage everything not ignored, at RUN time
       # stage=False exists for WP03's untracked-file tests; the migrated fixtures always use the default
       # return subprocess.run([sys.executable, "tooling/scripts/validate_docs.py", *args],
       #                       cwd=repo, capture_output=True, text=True)
   ```
   - **Always copy `repo_files.py`**, even though today's validator doesn't import it. After WP03 it does, and copying it now means WP03 needs no fixture change.
   - Pin identity and `core.autocrlf=false` with `-c` on **every** git call. CI runners have no global identity, and pinning `autocrlf` keeps fixture bytes the same on Windows and Linux. Tests that *want* CRLF write CRLF bytes explicitly.
   - Do **not** commit inside `run_validator`; the index (`git add -A`) is what the validator will judge. A helper `commit(repo, msg)` is fine for tests that need history.
   - `capture_output=True` on git calls keeps Windows' "LF will be replaced by CRLF" warnings out of test output.
3. Copy with `shutil.copy2` to match the existing fixtures.

**Files**: `tests/tooling/validator_repo.py` (new, about 70–100 lines).

### Subtask T006 – Migrate `test_validate_docs_portal_drift.py` [P]

**Purpose**: the portal-drift fixture runs in a git repo.

**Steps**:
1. Count first: `pytest -q tests/tooling/test_validate_docs_portal_drift.py --collect-only -q | tail -1` and record N.
2. In `_seed_repo` (`:40-56`), build the base with `make_validator_repo(tmp_path, scripts=("validate_docs.py", "doc_taxonomy.py", "repo_files.py", "build_runbook_filter.py"), standards=("allowed-values.json",))`. Keep its runbook and portal seeding exactly as is.
3. `build_runbook_filter.py --write` (`:102`) runs during seeding; leave it as it is, since it reads the working tree.
4. Make `_run_validate(cwd)` (`:116`) delegate to `run_validator(cwd)`, keeping its signature so no test body changes.
5. Remove the now-unused module constants (`VALIDATE_DOCS_SRC`, `DOC_TAXONOMY_SRC`, and so on) only if nothing else uses them.

### Subtask T007 – Migrate `test_validator_scoping.py` and `test_adr_template.py` [P]

**Steps**:
1. Count both modules first (`--collect-only`), recording M and K.
2. `test_validator_scoping.py`: the `repo` fixture becomes `return make_validator_repo(tmp_path)` (both standards files copied, as today), and `run(repo)` (`:40`) becomes `return run_validator(repo)`. `doc()` and `write()` are unchanged.
3. `test_adr_template.py`: the `repo` fixture becomes `make_validator_repo(tmp_path, standards=("allowed-values.json",), policy_text=STRICT_POLICY)`, and the inline `subprocess.run` at `:86` becomes `run_validator(repo)`. Keep the `rendered` fixture and every assertion.
4. Watch for any test that **expects a file to be invisible because it is untracked**. Today the walk sees untracked files; after `git add -A` they are staged and visible, so behaviour is identical. Flag anything that differs instead of adjusting an assertion.

### Subtask T008 – Prove green against the unchanged validator

**Steps**:
1. Run `.venv/Scripts/python.exe -m pytest -q tests/tooling/test_validate_docs_portal_drift.py tests/docs_standards/` on office3. All pass, and the counts are N, M and K, the same as before.
2. Run the secret-scan control by name: `pytest -q "tests/docs_standards/test_validator_scoping.py::test_secret_scanning_still_covers_kitty_specs"`. It passes.
3. Confirm `git diff --stat` touches only this WP's `owned_files`.
4. `grep -n "shutil.copy" tests/tooling/test_validate_docs_portal_drift.py tests/docs_standards/test_validator_scoping.py tests/docs_standards/test_adr_template.py` shows the script copying now lives only in `validator_repo.py`, not in the three test modules.
5. Report N, M and K, before and after, in the implement output.

## Test Strategy

This WP changes test infrastructure only. The proof is identical pass counts against the **unchanged** validator. Linux coverage comes from CI on the pushed branch; Windows coverage comes from office3.

## Risks & Mitigations

- **A test depended on an untracked file being seen**: `git add -A` at run time stages it, which preserves today's semantics. Anything that still differs is reported, not adjusted.
- **CI has no git identity**: `-c user.name/user.email` on every call.
- **Windows CRLF conversion in fixtures**: `-c core.autocrlf=false` on fixture git calls.
- **Assertion drift**: the reviewer checks that the diff touches setup and invocation only.

## Review Guidance

- The diff in the three test modules is limited to fixture setup and the run call; no `assert` line changed.
- Test counts are identical before and after.
- `repo_files.py` is copied by default (needed in WP03).
- No git call lacks the `-c` identity pins.

## Progress & Status

Subtask completion is event-sourced: `spec-kitty agent tasks mark-status T005 T006 T007 T008 --status done --mission validate-docs-git-index-01M4ZZFD`.
