"""Tests for the /data start guard ``scripts/office2/require-data-mount`` (#1196, WP02).

Contract: kitty-specs/data-mount-guard-01M99713/contracts/unit-policy.md.
The guard is the first ``ExecStartPre=`` of every held unit: it exits 0 when the
mount point is mounted and 1 (naming the mount point) when it is not, so the unit
enters ``failed`` and ``systemctl --user --failed`` points at one cause.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GUARD_REL = "scripts/office2/require-data-mount"
GUARD = REPO_ROOT / GUARD_REL


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(GUARD), *args], capture_output=True, text=True, check=False, timeout=30
    )


def test_mount_point_passes_silently() -> None:
    result = _run("/")
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout == ""


def test_plain_directory_is_held_with_a_message_naming_it(tmp_path: Path) -> None:
    result = _run(str(tmp_path))
    assert result.returncode == 1
    assert f"held: {tmp_path} is not mounted" in result.stderr
    assert "#1196" in result.stderr
    assert result.stdout == ""


def test_missing_path_is_held(tmp_path: Path) -> None:
    missing = tmp_path / "absent"
    result = _run(str(missing))
    assert result.returncode == 1
    assert f"held: {missing} is not mounted" in result.stderr


def test_guard_writes_nothing(tmp_path: Path) -> None:
    _run(str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_default_mount_point_is_data() -> None:
    """With no argument the guard checks /data (the message names /data either way)."""
    text = GUARD.read_text()
    assert "mp=${1:-/data}" in text
    result = _run()
    if result.returncode == 1:
        assert "held: /data is not mounted" in result.stderr
    else:
        assert result.returncode == 0


def test_posix_sh_shebang() -> None:
    assert GUARD.read_text().splitlines()[0] == "#!/bin/sh"


def test_guard_is_executable_in_git_index() -> None:
    out = subprocess.run(
        ["git", "ls-files", "-s", "--", GUARD_REL],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    if not out.strip():
        pytest.skip("require-data-mount not yet in the git index")
    assert out.split()[0] == "100755"


# Local fast feedback only; the CI `shellcheck` job (test-ci.yml, #1198) is the authoritative gate.
@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck not on PATH")
def test_shellcheck_clean() -> None:
    result = subprocess.run(
        ["shellcheck", str(GUARD)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
