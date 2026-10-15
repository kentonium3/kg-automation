"""Shared fixture helper: a throwaway repo that `validate_docs.py` will accept.

`validate_docs.py` judges the Markdown in the **git index** and refuses to run
outside a git work tree (#963; contract
`kitty-specs/validate-docs-git-index-01M4ZZFD/contracts/validate-docs-enumeration.md`).
So every test that runs it in a `tmp_path` needs that `tmp_path` to be a git
repository whose files are staged when the validator runs, the same state a
pre-commit hook sees. This module is the one place that builds such a repo and
runs the validator in it, so the three fixture families (portal drift,
validator scoping, ADR template) cannot drift apart.

Tests write their documents *after* the fixture runs, so staging happens at
**run** time (`run_validator`), not at fixture time.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "tooling" / "scripts"
STANDARDS = REPO_ROOT / "docs" / "design" / "standards"

#: The validator plus every sibling it imports. `repo_files.py` is copied even
#: while the validator still walks the tree, so the fixtures need no change once
#: it enumerates from the index.
DEFAULT_SCRIPTS = ("validate_docs.py", "doc_taxonomy.py", "repo_files.py")
DEFAULT_STANDARDS = ("allowed-values.json", "validator-policy.json")


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    """Run git in `repo` with a pinned identity and line-ending mode.

    Identity: CI runners have no global `user.name`/`user.email`.
    `core.autocrlf=false`: fixture bytes stay identical on Windows and Linux; a
    test that wants CRLF writes CRLF bytes itself. Output is captured so
    Windows' "LF will be replaced by CRLF" warnings stay out of test logs.
    """
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
         "-c", "core.autocrlf=false", *args],
        cwd=repo, check=True, capture_output=True,
    )


def make_validator_repo(
    tmp_path: Path,
    *,
    scripts: tuple[str, ...] = DEFAULT_SCRIPTS,
    standards: tuple[str, ...] = DEFAULT_STANDARDS,
    policy_text: str | None = None,
) -> Path:
    """Copy the validator (and siblings) and standards into `tmp_path`, then `git init` it.

    `policy_text`, when given, is written as `validator-policy.json` instead of
    copying the real one.
    """
    scripts_dir = tmp_path / "tooling" / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    for name in scripts:
        shutil.copy2(SCRIPTS / name, scripts_dir / name)
    standards_dir = tmp_path / "docs" / "design" / "standards"
    standards_dir.mkdir(parents=True, exist_ok=True)
    for name in standards:
        shutil.copy2(STANDARDS / name, standards_dir / name)
    if policy_text is not None:
        (standards_dir / "validator-policy.json").write_text(policy_text, encoding="utf-8")
    git(tmp_path, "init", "-q")
    return tmp_path


def commit(repo: Path, message: str = "fixture") -> None:
    """Stage everything not ignored and commit it, for tests that need history."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


def run_validator(repo: Path, *args: str, stage: bool = True) -> subprocess.CompletedProcess:
    """Run `tooling/scripts/validate_docs.py` in `repo`, staging its contents first.

    `stage=True` (the default, and what the migrated fixtures use) runs
    `git add -A` so the index holds exactly what the test wrote. `stage=False`
    leaves the index alone, for tests that need an untracked file.
    """
    if stage:
        git(repo, "add", "-A")
    return subprocess.run(
        [sys.executable, "tooling/scripts/validate_docs.py", *args],
        cwd=repo, capture_output=True, text=True, check=False,
    )
