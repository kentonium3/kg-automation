"""Tests for the verification-only deploy entrypoint of #1205 (WP02 T007).

``scripts/deploy/verify-office4-backup-deadline.py`` runs on office2 as
``claude``. It must pass on a healthy night, pass with a warning on a truly
missed night, fail only on wiring faults, and never page or write state.
Every case uses a ``tmp_path`` inventory copy and record.
"""

from __future__ import annotations

import ast
import copy
import importlib.util
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_PATH = _REPO_ROOT / "scripts" / "deploy" / "verify-office4-backup-deadline.py"
_INVENTORY = _REPO_ROOT / "docs" / "design" / "architecture" / "data" / "service-inventory.json"
COMPONENT = "office4-restic-backup"

_spec = importlib.util.spec_from_file_location("verify_office4_backup_deadline", _PATH)
assert _spec is not None and _spec.loader is not None
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)

NOW = datetime(2026, 12, 7, 14, 5, tzinfo=UTC)  # 09:05 ET
SECRETISH = "a1b2c3d4" * 8  # a record value that must never be printed
TONIGHT = {"script_finished_at_utc": "2026-12-07T08:45:00Z", "snapshot_id": SECRETISH}
LAST_NIGHT = {"script_finished_at_utc": "2026-12-06T08:45:00Z", "snapshot_id": SECRETISH}


def _setup(tmp_path: Path, *, record: Any = TONIGHT, status: str = "active",
           remove_entry: bool = False, mutate: Any = None) -> Path:
    inventory = json.loads(_INVENTORY.read_text(encoding="utf-8"))
    state = tmp_path / "state" / "last-backup.json"
    state.parent.mkdir(parents=True)
    if record is not None:
        state.write_text(record if isinstance(record, str) else json.dumps(record),
                         encoding="utf-8")
    services = []
    for entry in inventory["services"]:
        if entry.get("name") == COMPONENT:
            if remove_entry:
                continue
            entry = copy.deepcopy(entry)
            entry["status"] = status
            entry["health_check"]["state_path"] = str(state)
            if mutate:
                mutate(entry["health_check"])
        services.append(entry)
    inventory["services"] = services
    path = tmp_path / "service-inventory.json"
    path.write_text(json.dumps(inventory), encoding="utf-8")
    return path


def _apply(tmp_path: Path, capsys: pytest.CaptureFixture[str], **kw: Any) -> tuple[int, str]:
    inv = _setup(tmp_path, **kw)
    rc = verify.main(["--apply", "--inventory", str(inv)], now=NOW)
    return rc, capsys.readouterr().out


def test_executable_bit_and_shebang() -> None:
    """Risk: the deployer invokes it by path and gets permission denied."""
    assert os.access(_PATH, os.X_OK)
    assert _PATH.read_text(encoding="utf-8").splitlines()[0] == "#!/usr/bin/env python3"
    out = subprocess.run(["git", "ls-files", "-s", str(_PATH)], cwd=_REPO_ROOT,
                         capture_output=True, text=True, check=True).stdout
    if out.strip():
        assert out.split()[0] == "100755", out


def test_healthy_night_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Risk: a correctly wired rule fails the deploy."""
    rc, out = _apply(tmp_path, capsys)
    assert rc == 0, out
    assert out.startswith("APPLY: OK office4-restic-backup-nightly: night 2026-12-07 outcome 'healthy'")
    assert SECRETISH not in out


@pytest.mark.parametrize("record", [LAST_NIGHT, None], ids=["stale_record", "no_file"])
def test_missed_night_warns_but_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                       record: Any) -> None:
    """Risk: a really missed backup fails the deploy instead of being paged."""
    rc, out = _apply(tmp_path, capsys, record=record)
    assert rc == 0, out
    lines = out.splitlines()
    assert lines[0].startswith("APPLY: WARNING night 2026-12-07 is missed")
    assert lines[1].startswith("APPLY: OK") and "'missed'" in lines[1]
    assert SECRETISH not in out


def _drop_deadline(hc: dict) -> None:
    del hc["deadline"]


def _no_pointer(hc: dict) -> None:
    hc["method"] = "http"


def _bad_zone(hc: dict) -> None:
    hc["deadline"]["timezone"] = "Nowhere/Zone"


@pytest.mark.parametrize(
    "kw",
    [
        pytest.param({"remove_entry": True}, id="entry_absent"),
        pytest.param({"status": "planned"}, id="inactive"),
        pytest.param({"mutate": _drop_deadline}, id="no_deadline_block"),
        pytest.param({"mutate": _no_pointer}, id="no_target_pointer"),
        pytest.param({"record": "{not json"}, id="record_unreadable"),
        pytest.param({"mutate": _bad_zone}, id="evaluator_raises"),
    ],
)
def test_wiring_fault_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                            kw: dict[str, Any]) -> None:
    """Risk: a broken wiring deploys silently and the nightly page never fires."""
    rc, out = _apply(tmp_path, capsys, **kw)
    assert rc == 1, out
    assert out.startswith("APPLY: FAILED") and len(out.splitlines()) == 1


def test_never_emits_or_writes_state(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                     monkeypatch: pytest.MonkeyPatch) -> None:
    """Risk: verifying the deploy pages Kent or perturbs the canary's dedup state."""
    tree = ast.parse(_PATH.read_text(encoding="utf-8"))
    imported = {
        node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
    } | {a.name for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names}
    assert imported.isdisjoint(
        {"scripts.common.alert_bus", "scripts.canary.run", "scripts.canary.dedup"}
    ), imported
    from scripts.common import alert_bus

    def _boom(*_a: Any, **_k: Any) -> None:
        raise AssertionError("verifier emitted an alert")

    monkeypatch.setattr(alert_bus, "emit", _boom)
    before = sorted(p.name for p in tmp_path.rglob("*"))
    rc, _out = _apply(tmp_path, capsys, record=LAST_NIGHT)
    assert rc == 0
    after = sorted(p.name for p in tmp_path.rglob("*"))
    assert after == sorted({*before, "state", "last-backup.json", "service-inventory.json"})


def test_dry_run_runs_the_same_read_only_checks(tmp_path: Path,
                                                capsys: pytest.CaptureFixture[str]) -> None:
    """Risk: the pre-deploy check reports OK without checking anything."""
    inv = _setup(tmp_path)
    assert verify.main(["--dry-run", "--inventory", str(inv)], now=NOW) == 0
    out = capsys.readouterr().out
    assert out.startswith("DRY-RUN: read-only") and "DRY-RUN: OK" in out


@pytest.mark.parametrize("argv", [[], ["--bogus"], ["--apply", "--dry-run"], ["--inventory"]])
def test_usage_error(argv: list[str]) -> None:
    """Risk: a malformed manifest command passes as a successful check."""
    assert verify.main(argv) == 2


def test_runs_by_path_as_the_deployer_invokes_it(tmp_path: Path) -> None:
    """Risk: the sys.path bootstrap breaks when invoked outside the repo cwd."""
    inv = _setup(tmp_path, status="planned")
    proc = subprocess.run([sys.executable, str(_PATH), "--apply", "--inventory", str(inv)],
                          capture_output=True, text=True, check=False, cwd=tmp_path)
    assert proc.returncode == 1, proc.stderr
    assert proc.stdout.startswith("APPLY: FAILED")
