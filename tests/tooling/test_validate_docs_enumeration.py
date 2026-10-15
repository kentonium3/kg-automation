"""`validate_docs.py` judges the tracked Markdown in the git index (#963).

The frontmatter scan used to walk the working tree and skip a hand-kept list of
directory names. Untracked artifacts (a scratch `$HOME`, a tool cache) blocked
commits until someone added their name, and a tracked file under one of those
names was never judged. The scan now reads the git index and keeps the list for
policy only.

Contract: `kitty-specs/validate-docs-git-index-01M4ZZFD/contracts/validate-docs-enumeration.md`.
Every fixture is a real git repository (`tests/tooling/validator_repo.py`) and the
real validator runs as a subprocess against it.
"""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

from tests.tooling.validator_repo import (
    DEFAULT_SCRIPTS,
    DEFAULT_STANDARDS,
    SCRIPTS,
    STANDARDS,
    commit,
    git,
    make_validator_repo,
    run_validator,
)

VALIDATOR = SCRIPTS / "validate_docs.py"
CANNOT_ENUMERATE = "validate_docs: cannot enumerate --"

GOOD = "---\ntitle: Alpha Runbook\ndoc_type: runbook\nstatus: draft\naudience: agents\n---\n\n# Alpha Runbook\n"
NO_FRONTMATTER = "# no frontmatter\n"

#: research R-2: tracked content deliberately not frontmatter-validated.
POLICY_NAMES = {
    ".agents", ".claude", ".codex", ".gemini", ".github", ".kittify", ".obsidian",
    ".obsidian-shared", "_templater-scripts", "_templates", "archive", "diagnostics",
    "kitty-specs", "research", "scripts", "tests",
}
#: research R-2: untracked artifacts the old walk had to be told about.
ARTIFACT_NAMES = {
    ".codex-tmp-home", ".git", ".pytest_cache", ".venv", ".worktrees", "dist",
    "node_modules", "temp",
}


def write(repo: Path, rel: str, text: str, *, newline: str = "\n") -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", newline).encode("utf-8"))
    return path


def assert_fails_closed(r: subprocess.CompletedProcess) -> None:
    assert r.returncode == 2, f"rc={r.returncode}\nstdout={r.stdout}\nstderr={r.stderr}"
    assert r.stderr.startswith(CANNOT_ENUMERATE), r.stderr
    assert "validate_docs: OK" not in r.stdout, r.stdout


def run_plain(cwd: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "tooling/scripts/validate_docs.py", *args],
        cwd=cwd, capture_output=True, text=True, check=False, env=env,
    )


# ---------- FR-001 / FR-002: only tracked files are judged ----------


def test_ignored_directory_is_invisible(tmp_path):
    """FR-002, SC-001: an ignored directory's Markdown is never judged."""
    repo = make_validator_repo(tmp_path)
    write(repo, ".gitignore", "ignored-probe/\n")
    write(repo, "docs/good.md", GOOD)
    write(repo, "ignored-probe/x.md", NO_FRONTMATTER)
    r = run_validator(repo)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "ignored-probe" not in r.stdout + r.stderr


def test_untracked_file_is_not_judged(tmp_path):
    """FR-001: a file that is not in the index is not judged."""
    repo = make_validator_repo(tmp_path)
    write(repo, "docs/good.md", GOOD)
    git(repo, "add", "-A")
    write(repo, "docs/new.md", NO_FRONTMATTER)
    r = run_validator(repo, stage=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "new.md" not in r.stdout


def test_staged_bad_doc_is_reported(tmp_path):
    """Positive control for the two tests above: the same file, staged, is judged."""
    repo = make_validator_repo(tmp_path)
    write(repo, "docs/good.md", GOOD)
    write(repo, "docs/new.md", NO_FRONTMATTER)
    r = run_validator(repo)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "new.md" in r.stdout


# ---------- FR-004: scope is unchanged for tracked files ----------


def test_scope_exclusion_is_preserved(tmp_path):
    """FR-004: a tracked file under a policy name stays unjudged; the same file elsewhere is judged."""
    repo = make_validator_repo(tmp_path)
    write(repo, "kitty-specs/m/bad.md", NO_FRONTMATTER)
    write(repo, "docs/bad.md", NO_FRONTMATTER)
    r = run_validator(repo)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "bad.md" in r.stdout
    assert "kitty-specs" not in r.stdout


def test_decision_readmission_is_preserved(tmp_path):
    """FR-004: a decision document under docs/design/research/ is still judged (#987 F1)."""
    repo = make_validator_repo(tmp_path)
    write(repo, "docs/good.md", GOOD)
    write(
        repo, "docs/design/research/rfc.md",
        "---\ntitle: An RFC\ndoc_type: decision\nstatus: active\n---\n\n# An RFC\n",
    )
    r = run_validator(repo)
    assert "rfc.md" in r.stdout, r.stdout + r.stderr


# ---------- FR-003: fail closed ----------


def test_empty_judged_set_fails_closed(tmp_path):
    """FR-003: Markdown is tracked but none of it is in scope, so a clean result would be vacuous."""
    repo = make_validator_repo(tmp_path)
    write(repo, "kitty-specs/m/a.md", GOOD)
    assert_fails_closed(run_validator(repo))


def test_empty_index_fails_closed(tmp_path):
    """FR-003: no Markdown in the index at all."""
    repo = make_validator_repo(tmp_path)
    assert_fails_closed(run_validator(repo))


def test_not_a_work_tree_fails_closed(tmp_path):
    """FR-003, US3-3: outside a git work tree there is no index to judge."""
    plain = tmp_path / "plain"
    (plain / "tooling" / "scripts").mkdir(parents=True)
    for name in DEFAULT_SCRIPTS:
        shutil.copy2(SCRIPTS / name, plain / "tooling" / "scripts" / name)
    (plain / "docs" / "design" / "standards").mkdir(parents=True)
    for name in DEFAULT_STANDARDS:
        shutil.copy2(STANDARDS / name, plain / "docs" / "design" / "standards" / name)
    write(plain, "docs/good.md", GOOD)
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(tmp_path)}
    assert_fails_closed(run_plain(plain, env=env))


def test_missing_git_fails_closed(tmp_path):
    """FR-003: git cannot be run, so the index cannot be read."""
    repo = make_validator_repo(tmp_path / "repo")
    write(repo, "docs/good.md", GOOD)
    git(repo, "add", "-A")
    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    # Keep everything else (SYSTEMROOT on Windows) so the interpreter itself starts.
    env = {k: v for k, v in os.environ.items() if k.upper() != "PATH"}
    env["PATH"] = str(empty_bin)
    assert_fails_closed(run_plain(repo, env=env))


def test_all_tracked_files_missing_from_disk_fails_closed(tmp_path):
    """FR-003: the index names Markdown, but none of it is on disk (a sparse-like checkout)."""
    repo = make_validator_repo(tmp_path)
    write(repo, "docs/a.md", GOOD)
    commit(repo)
    (repo / "docs" / "a.md").unlink()
    # stage=False: `git add -A` would stage the deletion and empty the index instead.
    assert_fails_closed(run_validator(repo, stage=False))


# ---------- FR-006: --staged is independent ----------


def test_staged_mode_does_not_enumerate(tmp_path):
    """FR-006: `--staged` scans the staged diff for secrets and never lists the index."""
    repo = make_validator_repo(tmp_path)
    write(repo, "notes.txt", "nothing secret here\n")
    r = run_validator(repo, "--staged")
    assert r.returncode == 0, r.stdout + r.stderr


# ---------- Edge cases ----------


def test_non_ascii_and_space_names_are_judged(tmp_path):
    """Edge case (R-6): git's names round-trip through `-z` without quoting."""
    repo = make_validator_repo(tmp_path)
    write(repo, "docs/naïve résumé.md", NO_FRONTMATTER)
    r = run_validator(repo)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "naïve résumé.md" in r.stdout


def test_crlf_and_lf_documents_are_judged_alike(tmp_path):
    """NFR-001: line endings do not change the result."""
    repo = make_validator_repo(tmp_path)
    write(repo, "docs/lf.md", GOOD)
    write(repo, "docs/crlf.md", GOOD, newline="\r\n")
    assert (repo / "docs" / "crlf.md").read_bytes().count(b"\r\n") > 0
    r = run_validator(repo)
    assert r.returncode == 0, r.stdout + r.stderr


def test_linked_worktree_judges_its_own_index(tmp_path):
    """A linked worktree is judged by its own index, not the main checkout's."""
    repo = make_validator_repo(tmp_path / "repo")
    write(repo, "docs/good.md", GOOD)
    commit(repo)
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", str(wt))
    write(wt, "docs/bad.md", NO_FRONTMATTER)
    r_wt = run_validator(wt)
    assert r_wt.returncode == 1, r_wt.stdout + r_wt.stderr
    assert "bad.md" in r_wt.stdout
    r_main = run_validator(repo)
    assert r_main.returncode == 0, r_main.stdout + r_main.stderr


# ---------- FR-005: artifact names are no longer scope ----------


def test_force_added_dist_file_is_judged(tmp_path):
    """FR-005: a tracked file under an old artifact name is judged like any other."""
    repo = make_validator_repo(tmp_path)
    write(repo, ".gitignore", "/dist/\n")
    write(repo, "docs/good.md", GOOD)
    write(repo, "dist/bad.md", NO_FRONTMATTER)
    git(repo, "add", "-f", "dist/bad.md")
    r = run_validator(repo)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "dist" in r.stdout


def _scope_set() -> set[str]:
    tree = ast.parse(VALIDATOR.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "OUT_OF_SCOPE_DIRS" for t in node.targets
        ):
            return set(ast.literal_eval(node.value))
    raise AssertionError("validate_docs.py defines no OUT_OF_SCOPE_DIRS")


def test_scope_set_is_policy_only():
    """FR-005, SC-004: the scope set holds the 16 policy names and no artifact name."""
    names = _scope_set()
    assert not names & ARTIFACT_NAMES, sorted(names & ARTIFACT_NAMES)
    assert names == POLICY_NAMES
