"""Tests for tooling/scripts/repo_files.py — the one git-index Markdown lister.

Each failure mode has its own test (#963 post-plan review F6). The single
pre-existing test in test_doc_links.py exercised whichever mode its $TMPDIR
happened to produce, so it could not show which guard held.

Real git repositories are used wherever they can produce the condition. The
two exceptions are injected: "git is not installed" (no portable way to hide
git from a subprocess) and "git printed a non-UTF-8 name" (NTFS cannot store
one, so it cannot be produced on Windows at all).
"""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_MODULE_PATH = REPO_ROOT / "tooling" / "scripts" / "repo_files.py"


def _load():
    spec = importlib.util.spec_from_file_location("repo_files", _MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


repo_files = _load()


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    # Identity and autocrlf pinned per call: CI runners have no global identity,
    # and a fixed autocrlf keeps fixture bytes identical on Windows and Linux.
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
         "-c", "core.autocrlf=false", *args],
        cwd=root, check=True, capture_output=True,
    )


def _git_repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-q")
    return root


def _write(root: Path, rel: str, text: str = "# doc\n") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_lists_exactly_the_tracked_markdown_in_git_order(tmp_path):
    """FR-001: tracked files only — not untracked, not ignored — as root-relative
    paths in git's order, including a name with a space and non-ASCII characters."""
    repo = _git_repo(tmp_path / "repo")
    _write(repo, ".gitignore", "ignored/\n")
    _write(repo, "docs/a.md")
    _write(repo, "docs/naïve résumé.md")
    _write(repo, "ignored/x.md")
    _git(repo, "add", "-A")
    _write(repo, "docs/untracked.md")  # written after staging: present but not in the index

    assert repo_files.tracked_markdown(repo) == [Path("docs/a.md"), Path("docs/naïve résumé.md")]


def test_missing_git_raises(monkeypatch, tmp_path):
    """FR-003: git absent is a failed enumeration, never an empty result."""
    def raiser(*_args, **_kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(repo_files.subprocess, "run", raiser)
    with pytest.raises(RuntimeError, match=r"^cannot enumerate repo markdown in"):
        repo_files.tracked_markdown(tmp_path)


def test_non_zero_git_raises(monkeypatch, tmp_path):
    """FR-003: outside any work tree git exits non-zero. GIT_CEILING_DIRECTORIES
    stops git walking up into an enclosing repository, so this holds wherever
    $TMPDIR lives."""
    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    with pytest.raises(RuntimeError, match=r"^git ls-files failed in"):
        repo_files.tracked_markdown(plain)


def test_empty_index_raises(tmp_path):
    """FR-003: a work tree whose index holds no Markdown is refused, so a caller
    cannot mistake "could not enumerate" for "nothing wrong"."""
    repo = _git_repo(tmp_path / "repo")
    with pytest.raises(RuntimeError, match=r"returned no markdown"):
        repo_files.tracked_markdown(repo)


def test_index_entry_deleted_from_disk_is_dropped(tmp_path):
    """An index entry with no working file has nothing to read and is dropped.

    Positive control on the same fixture: git itself still lists b.md, so the
    lister's existence filter, not git, is what removed it."""
    repo = _git_repo(tmp_path / "repo")
    _write(repo, "a.md")
    _write(repo, "b.md")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "seed")
    (repo / "b.md").unlink()

    assert repo_files.tracked_markdown(repo) == [Path("a.md")]
    listed = _git(repo, "ls-files", "--cached", "-z", "--", "*.md").stdout.decode("utf-8")
    assert "b.md" in listed.split("\0")


def test_undecodable_name_raises_instead_of_being_dropped(monkeypatch, tmp_path):
    """F8: a name that is not valid UTF-8 must fail loudly. The previous lossy
    decode turned it into a nonexistent path that the existence filter then
    dropped without a word."""
    _write(tmp_path, "ok.md")

    def fake_run(*_args, **_kwargs):
        return SimpleNamespace(returncode=0, stdout=b"ok.md\0\xff\xfe.md\0", stderr=b"")

    monkeypatch.setattr(repo_files.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match=r"not valid UTF-8"):
        repo_files.tracked_markdown(tmp_path)
