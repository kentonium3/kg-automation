"""What the office4 producer backs up, and the units that run it (WP01 T001, T005).

Contract rev 2 §1 P2: back up ``/home/kgale`` minus ``excludes.txt``; never back
up the repository or the password file. FR-004: the exclude list must not
drop the things the backup exists for (repos, agent state, keys, secrets).
"""

from __future__ import annotations

import configparser
import fnmatch
import re
from pathlib import Path

import pytest

from tests.office4.backup.conftest import EXCLUDES, REPO_ROOT, SCRIPT, ProducerHarness

SOURCE_ROOT = "/home/kgale"
UNIT_DIR = REPO_ROOT / "scripts" / "office4" / "backup"

#: FR-004: paths the exclude list must never cover (nor anything beneath them).
MUST_BE_BACKED_UP = (
    "/home/kgale/.claude",
    "/home/kgale/.claude/settings.json",
    "/home/kgale/.codex",
    "/home/kgale/.codex/config.toml",
    "/home/kgale/repos",
    "/home/kgale/repos/kg-automation/scripts/office4/backup/office4-backup.sh",
    "/home/kgale/.ssh",
    "/home/kgale/.ssh/office4_backup_ed25519",
    "/home/kgale/.config/secrets",
    "/home/kgale/.config/secrets/anthropic.env",
    "/home/kgale/agent-notes",
)

#: Paths the list is meant to drop: proves the matcher is not a do-nothing one.
MUST_BE_EXCLUDED = (
    "/home/kgale/.cache/pip/wheel",
    "/home/kgale/models/qwen.gguf",
    "/home/kgale/.local/state/vikunja-harness/db",
    "/home/kgale/repos/kg-automation/.venv/bin/python",
    "/home/kgale/repos/site/node_modules/x/index.js",
    "/home/kgale/repos/kg-automation/scripts/__pycache__/a.pyc",
    "/home/kgale/.codex/visualizations/a.html",
    "/home/kgale/Downloads/big.iso",
    "/home/kgale/scratch/out.tmp",
)


def _patterns(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def _excluded(path: str, patterns: list[str]) -> bool:
    """restic exclude semantics, as far as this list uses them.

    An absolute pattern is anchored: it matches when its components glob-match
    the leading components of the path (a matched directory drops everything
    beneath it). A relative pattern matches any run of path components.
    """
    parts = [p for p in path.split("/") if p]
    for pat in patterns:
        pp = [p for p in pat.split("/") if p]
        starts = [0] if pat.startswith("/") else range(len(parts) - len(pp) + 1)
        for s in starts:
            window = parts[s:s + len(pp)]
            if len(window) == len(pp) and all(fnmatch.fnmatchcase(a, b) for a, b in zip(window, pp)):
                return True
    return False


def _script_default(var: str) -> str:
    m = re.search(r"\$\{" + var + r":-([^}]*)\}", SCRIPT.read_text())
    assert m, f"{var} has no default in the script"
    return m.group(1)


def _unit(name: str) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(strict=False, interpolation=None, delimiters=("=",))
    cp.optionxform = str  # type: ignore[assignment,method-assign]
    cp.read_string((UNIT_DIR / name).read_text())
    return cp


def _unit_env(name: str) -> dict[str, str]:
    raw = (UNIT_DIR / name).read_text()
    env: dict[str, str] = {}
    for line in raw.splitlines():
        if line.startswith("Environment="):
            k, _, v = line[len("Environment="):].strip().strip('"').partition("=")
            env[k] = v
    return env


# --- T001: exclude list ---------------------------------------------------


@pytest.mark.parametrize("path", MUST_BE_BACKED_UP)
def test_exclude_list_keeps_what_the_backup_exists_for(path: str) -> None:
    assert not _excluded(path, _patterns(EXCLUDES.read_text())), path


@pytest.mark.parametrize("path", MUST_BE_EXCLUDED)
def test_exclude_list_drops_the_intended_bulk(path: str) -> None:
    """Positive control on the same list and matcher."""
    assert _excluded(path, _patterns(EXCLUDES.read_text())), path


@pytest.mark.parametrize("bad", [".claude", "/home/kgale/.codex", "/home/kgale/repos", ".ssh",
                                 "/home/kgale/.config", "agent-*"])
def test_an_over_broad_exclude_would_be_caught(bad: str) -> None:
    """The guard fails a list that over-excludes, so a pass above means something."""
    patterns = _patterns(EXCLUDES.read_text()) + [bad]
    assert any(_excluded(p, patterns) for p in MUST_BE_BACKED_UP)


# --- T001: source root, password, repository ------------------------------


def test_script_default_source_root_is_home_kgale() -> None:
    assert _script_default("OFFICE4_BACKUP_SOURCE") == SOURCE_ROOT


def test_backup_is_invoked_on_exactly_the_source_root(producer: ProducerHarness) -> None:
    """Run the real script with the source variable unset: restic sees /home/kgale."""
    result = producer.run(OFFICE4_BACKUP_SOURCE=None)
    (backup,) = result.restic("backup")
    assert backup[1] == SOURCE_ROOT
    positional = [a for a in backup[1:] if not a.startswith("-")]
    # The only other positionals are flag values (host, exclude file).
    assert positional == [SOURCE_ROOT, "Office4", str(EXCLUDES)]
    for flag in ("--host", "--exclude-file", "--one-file-system", "--exclude-caches", "--json"):
        assert flag in backup
    assert backup[backup.index("--host") + 1] == "Office4"


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("/") + "/")


def test_password_file_and_repository_are_outside_the_source_root() -> None:
    password = _script_default("RESTIC_PASSWORD_FILE")
    repository = _script_default("RESTIC_REPOSITORY")
    assert password == "/etc/restic/office4-password"
    assert repository == "sftp:office2-backup:/repo"
    assert not _under(password, SOURCE_ROOT)
    # The repository is remote: an sftp: URL is never a local path under the root.
    assert repository.startswith("sftp:") and not _under(repository, SOURCE_ROOT)
    # Positive control: the same predicate flags a path that IS under the root.
    assert _under("/home/kgale/.config/restic/password", SOURCE_ROOT)


def test_unit_environment_matches_the_script_defaults() -> None:
    """The unit and the script name the same password file and repository."""
    env = _unit_env("office4-backup.service")
    assert env["RESTIC_PASSWORD_FILE"] == _script_default("RESTIC_PASSWORD_FILE")
    assert env["RESTIC_REPOSITORY"] == _script_default("RESTIC_REPOSITORY")
    assert not _under(env["RESTIC_PASSWORD_FILE"], SOURCE_ROOT)


# --- T005: units ------------------------------------------------------------


def test_service_unit_matches_the_contract() -> None:
    unit = _unit("office4-backup.service")
    u, s = unit["Unit"], unit["Service"]
    # network-online.target does not exist in the user manager (review cycle 1);
    # the repo_unreachable exit plus Restart=on-failure covers an early start.
    assert "Wants" not in u and "After" not in u
    assert u["StartLimitIntervalSec"] == "6h"
    assert u["StartLimitBurst"] == "3"
    assert s["Type"] == "oneshot"
    assert s["ExecStart"] == "/home/kgale/.local/lib/office4-backup/office4-backup.sh"
    assert s["TimeoutStartSec"] == "3h"
    assert s["Restart"] == "on-failure"
    assert s["RestartSec"] == "15min"
    assert s["Nice"] == "10"
    assert s["IOSchedulingClass"] == "idle"
    assert _unit_env("office4-backup.service") == {
        "HOME": "/home/kgale",
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "RESTIC_REPOSITORY": "sftp:office2-backup:/repo",
        "RESTIC_PASSWORD_FILE": "/etc/restic/office4-password",
        "OFFICE4_BACKUP_STATE_DIR": "%h/.local/state/office4-backup",
    }


def test_service_env_names_are_the_ones_the_script_reads() -> None:
    script = SCRIPT.read_text()
    for name in _unit_env("office4-backup.service"):
        if name not in ("HOME", "PATH"):
            assert "${" + name + ":-" in script, name


def test_timer_unit_matches_the_contract() -> None:
    unit = _unit("office4-backup.timer")
    t = unit["Timer"]
    assert t["OnCalendar"] == "*-*-* 03:30:00"
    assert t["Persistent"] == "true"
    assert t["RandomizedDelaySec"] == "10min"
    assert unit["Install"]["WantedBy"] == "timers.target"


def test_units_never_run_as_root_or_enable_sudo() -> None:
    for name in ("office4-backup.service", "office4-backup.timer"):
        text = (UNIT_DIR / name).read_text()
        assert "User=" not in text and "sudo" not in text, name
    code = [ln for ln in Path(SCRIPT).read_text().splitlines() if not ln.lstrip().startswith("#")]
    assert not any("sudo" in ln for ln in code)
