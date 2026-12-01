"""Tests for the verification-only deploy entrypoint of #1164.

``scripts/deploy/verify-felix-deployer-confirmation-window.py`` confirms the
confirmation-window engine exports landed on office2.  It must pass against the
current engine, fail clearly when a required export is missing or wrong, and
mutate nothing.
"""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import types

import pytest

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
_PATH = _REPO_ROOT / "scripts" / "deploy" / "verify-felix-deployer-confirmation-window.py"

_spec = importlib.util.spec_from_file_location("verify_felix_deployer_confirmation_window", _PATH)
assert _spec is not None and _spec.loader is not None
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)

import rebaseline


def _snapshot(root: pathlib.Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_file_is_executable_with_env_shebang() -> None:
    assert os.access(_PATH, os.X_OK), "entrypoint must be mode 755 (deployer invokes it by path)"
    assert _PATH.read_text(encoding="utf-8").splitlines()[0] == "#!/usr/bin/env python3"


def test_apply_passes_against_current_engine(capsys: pytest.CaptureFixture[str]) -> None:
    assert verify.main(["--apply"]) == 0
    out = capsys.readouterr().out
    assert "ALL OK" in out
    assert "stamp-pending records: 0" in out


def test_dry_run_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert verify.main(["--dry-run"]) == 0
    assert "DRY-RUN" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [[], ["--bogus"], ["--apply", "--dry-run"]])
def test_usage_error(argv: list[str]) -> None:
    assert verify.main(argv) == 2


@pytest.mark.parametrize(
    "name", ["CONFIRM_WINDOW_SECONDS", "OUTCOME_UNEXPECTED_HELD", "pending_stamp", "ack_stamp"]
)
def test_apply_fails_when_required_name_missing(
    name: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delattr(rebaseline, name)
    assert verify.main(["--apply"]) == 1
    out = capsys.readouterr().out
    assert "FAILED" in out
    assert name in out


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CONFIRM_WINDOW_SECONDS", 600),
        # The pre-F8 value: a window of 900 s at a 5-min timer can slip the
        # alert to ~20 min, so the live engine must carry 840 (#1164 F8).
        ("CONFIRM_WINDOW_SECONDS", 900),
        ("OUTCOME_UNEXPECTED_HELD", "held"),
        ("pending_stamp", "not-callable"),
        ("ack_stamp", None),
    ],
)
def test_apply_fails_when_value_wrong(
    name: str, value: object, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(rebaseline, name, value)
    assert verify.main(["--apply"]) == 1
    assert name in capsys.readouterr().out


def test_expected_window_is_14_minutes() -> None:
    """#1164 F8: 840 s, so the third 5-6-min tick alerts at 15-18 min (NFR-001 <= 20)."""
    assert verify.EXPECTED_WINDOW_SECONDS == 840
    assert rebaseline.CONFIRM_WINDOW_SECONDS == verify.EXPECTED_WINDOW_SECONDS


def test_apply_fails_when_engine_not_importable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def _boom(name: str) -> types.ModuleType:
        raise ImportError(f"no module named {name}")

    monkeypatch.setattr(verify.importlib, "import_module", _boom)
    assert verify.main(["--apply"]) == 1
    assert "IMPORT-FAILED" in capsys.readouterr().out


def test_apply_reports_pending_records_and_mutates_nothing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = rebaseline.default_stamp_pending_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "outcome": "completed",
        "targets": ["deploys/applied/0001-a.yaml", "deploys/applied/0002-b.yaml"],
        "records": {
            "deploys/applied/0001-a.yaml": {"outcome": "completed"},
            "deploys/applied/0002-b.yaml": {"outcome": "completed"},
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    before = _snapshot(path.parent)

    assert verify.main(["--apply"]) == 0
    assert "stamp-pending records: 2" in capsys.readouterr().out
    assert _snapshot(path.parent) == before


def test_runs_by_file_path_from_any_cwd(tmp_path: pathlib.Path) -> None:
    """felix-deployer invokes the entrypoint by path, not ``python3 -m``."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    proc = subprocess.run(
        [sys.executable, str(_PATH), "--dry-run"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "DRY-RUN" in proc.stdout


_APPLY_BY_PATH_DRIVER = """
import importlib.util, pathlib, runpy, sys
script, state_dir = sys.argv[1], pathlib.Path(sys.argv[2])
# Neutral start: the engine must NOT be importable before the script's bootstrap.
assert importlib.util.find_spec("rebaseline") is None, "rebaseline importable before bootstrap"
ns = runpy.run_path(script, run_name="verify_by_path")  # module-level sys.path bootstrap only
import rebaseline  # resolvable only through the script's own bootstrap
rebaseline.DEFAULT_STATE_DIR = state_dir  # never read /data from a test
sys.exit(ns["main"](["--apply"]))
"""


def test_apply_runs_by_file_path_from_any_cwd(tmp_path: pathlib.Path) -> None:
    """``--apply`` imports the engine; prove the by-path ``sys.path`` bootstrap resolves it.

    Neutral cwd, no ``PYTHONPATH``, and the engine's state dir redirected to an
    absent temp directory so the stamp-pending read never touches ``/data``.
    """
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    state_dir = tmp_path / "state-absent"
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    proc = subprocess.run(
        [sys.executable, "-c", _APPLY_BY_PATH_DRIVER, str(_PATH), str(state_dir)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK import: rebaseline" in proc.stdout
    assert "stamp-pending records: 0" in proc.stdout
    assert "ALL OK" in proc.stdout
    assert not state_dir.exists()
