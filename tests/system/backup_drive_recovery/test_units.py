"""#1181: the system units, their audited-surface classification, and shellcheck."""

from __future__ import annotations

import configparser
import re
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from .conftest import (
    BDR_DIR,
    RECOVER_SCRIPT,
    REPO_ROOT,
    SERVICE_UNIT,
    SETUP_SCRIPT,
    TIMER_UNIT,
)

REGISTRY = REPO_ROOT / "docs/design/architecture/data/audited-surfaces.json"
UNIT_PATHS = (
    "scripts/system/backup-drive-recovery/backup-drive-recover.service",
    "scripts/system/backup-drive-recovery/backup-drive-recover.timer",
)

_spec = importlib.util.spec_from_file_location(
    "audited_surfaces_bdr", REPO_ROOT / "tooling/scripts/audited_surfaces.py")
_matcher = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _matcher
_spec.loader.exec_module(_matcher)


def _unit(path: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.optionxform = str  # keep systemd's key case
    cp.read(path)
    return cp


def test_service_shape() -> None:
    svc = _unit(SERVICE_UNIT)
    assert svc["Service"]["Type"] == "oneshot"
    assert svc["Service"]["ExecStart"] == "/usr/local/sbin/backup-drive-recover"
    assert svc["Service"]["TimeoutStartSec"] == "55min"
    # Rung 0's gate and writes, the script's own budget and one command that
    # overruns it all fit below the hard stop, with time left for cleanup.
    src = RECOVER_SCRIPT.read_text()
    budget = int(re.search(r"^BUDGET=(\d+)", src, re.M).group(1))
    gate = int(re.search(r"^GATE_SECS=(\d+)", src, re.M).group(1))
    overrun = 120  # smartctl's timeout; the longest single bounded command
    assert gate + 120 + budget + overrun <= 55 * 60 - 300
    text = SERVICE_UNIT.read_text()
    assert "OnFailure" not in text
    assert "/home/" not in text and "/data/" not in text


def test_timer_shape() -> None:
    tmr = _unit(TIMER_UNIT)
    assert tmr["Timer"]["OnStartupSec"] == "5min"
    assert tmr["Timer"]["OnCalendar"] == "*-*-* 03:45:00"
    assert "OnBootSec" not in tmr["Timer"]
    assert tmr["Install"]["WantedBy"] == "timers.target"


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="no systemd-analyze")
def test_systemd_analyze_verify(tmp_path: Path) -> None:
    exe = tmp_path / "backup-drive-recover"
    exe.write_text("#!/bin/sh\nexit 0\n")
    exe.chmod(0o755)
    for unit in (SERVICE_UNIT, TIMER_UNIT):
        text = unit.read_text().replace("/usr/local/sbin/backup-drive-recover", str(exe))
        (tmp_path / unit.name).write_text(text)
    res = subprocess.run(
        ["systemd-analyze", "verify", "--man=no",
         str(tmp_path / SERVICE_UNIT.name), str(tmp_path / TIMER_UNIT.name)],
        capture_output=True, text=True, check=False, timeout=60,
    )
    environmental = ("System has not been booted with systemd", "Failed to connect to bus",
                     "Failed to initialize manager")
    if res.returncode != 0 and any(m in res.stderr for m in environmental):
        pytest.skip(f"systemd-analyze unusable here: {res.stderr.strip()[:200]}")
    assert res.returncode == 0, res.stderr


def test_units_are_system_scope_exempt_not_user_surface() -> None:
    reg = json.loads(REGISTRY.read_text())
    user_patterns = [p for s in reg["audited_surfaces"] if s["id"] == "systemd-user-units"
                     for p in s["patterns"]]
    all_patterns = [p for s in reg["audited_surfaces"] for p in s["patterns"]]
    exempt = {e["path"]: e["reason"] for e in reg["system_scope_units"]}
    for path in UNIT_PATHS:
        assert (REPO_ROOT / path).exists(), path
        assert not any(_matcher.file_matches_pattern(path, p) for p in user_patterns), path
        assert not any(_matcher.file_matches_pattern(path, p) for p in all_patterns), path
        assert path in exempt and "System-scope" in exempt[path]


def test_under_scripts_office2_they_would_match_the_user_surface() -> None:
    """Control: the reason they live in scripts/system/ is real."""
    reg = json.loads(REGISTRY.read_text())
    user_patterns = [p for s in reg["audited_surfaces"] if s["id"] == "systemd-user-units"
                     for p in s["patterns"]]
    assert any(_matcher.file_matches_pattern("scripts/office2/backup-drive-recover.service", p)
               for p in user_patterns)


SCRIPTS = (RECOVER_SCRIPT, SETUP_SCRIPT, REPO_ROOT / "scripts/office2/restic-backup.sh",
           REPO_ROOT / "scripts/office2/office4-backup-access/setup-office4-backup-account.sh")


# Local fast feedback only; the CI `shellcheck` job (test-ci.yml, #1198) is the authoritative gate.
@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck not installed")
@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_shellcheck(script: Path) -> None:
    res = subprocess.run(["shellcheck", "-S", "warning", str(script)],
                         capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stdout


def test_bash_syntax() -> None:
    for script in (RECOVER_SCRIPT, SETUP_SCRIPT):
        res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True,
                             check=False)
        assert res.returncode == 0, res.stderr
    assert BDR_DIR.is_dir()
