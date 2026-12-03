"""Tests for the verification-only deploy entrypoint of #913 (WP02 T011).

``scripts/deploy/verify-office4-backup-observed.py`` runs on office2 as
``claude`` when the activation manifest is queued. It must exit 0 only when the
inventory entry is active, the canary would target it, the observed record is
readable, and the canary's own evaluation reads it healthy; otherwise non-zero
with one plain line that names no record value.

Every case uses a ``tmp_path`` inventory copy and record; nothing touches
``/mnt`` or ``/data``.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_PATH = _REPO_ROOT / "scripts" / "deploy" / "verify-office4-backup-observed.py"
_INVENTORY = _REPO_ROOT / "docs" / "design" / "architecture" / "data" / "service-inventory.json"
COMPONENT = "office4-restic-backup"

_spec = importlib.util.spec_from_file_location("verify_office4_backup_observed", _PATH)
assert _spec is not None and _spec.loader is not None
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)

NOW = datetime(2026, 12, 3, 12, 0, 0, tzinfo=UTC)
ANCHOR = NOW - timedelta(hours=3)
SECRETISH = "a1b2c3d4" * 8  # a record value that must never be printed


def _iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


HEALTHY: dict[str, Any] = {
    "producer": "office4-restic-backup", "schema_version": 1,
    "restic_exit_code": 0, "prune_exit_code": 0,
    "integrity_check_passed": True,
    "last_integrity_check_utc": _iso(ANCHOR - timedelta(days=3)),
    "snapshot_timestamp_utc": _iso(ANCHOR), "snapshot_count": 2,
    "files_processed": 1015, "source_roots_present": True,
    "repo_fs_free_bytes": 400 * 1024**3, "snapshot_id": SECRETISH,
    "repo_size_bytes": 123456789, "script_finished_at_utc": _iso(ANCHOR),
    "integrity_check_run": False, "failure_reason": None, "upload_ok": True,
    "unreadable_count": 0,
}


def _setup(tmp_path: Path, *, status: str = "active", record: Any = HEALTHY,
           remove_entry: bool = False) -> Path:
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
        services.append(entry)
    inventory["services"] = services
    path = tmp_path / "service-inventory.json"
    path.write_text(json.dumps(inventory), encoding="utf-8")
    return path


def _apply(tmp_path: Path, capsys: pytest.CaptureFixture[str], **kw: Any) -> tuple[int, str]:
    inv = _setup(tmp_path, **kw)
    rc = verify.main(["--apply", "--inventory", str(inv)], now=NOW)
    out = capsys.readouterr().out
    return rc, out


def _assert_one_plain_line(out: str) -> None:
    lines = out.splitlines()
    assert len(lines) == 1, out
    assert SECRETISH not in out
    assert "a1b2c3d4" not in out


def test_file_is_executable_with_env_shebang() -> None:
    assert os.access(_PATH, os.X_OK), "entrypoint must be mode 755 (deployer invokes it by path)"
    assert _PATH.read_text(encoding="utf-8").splitlines()[0] == "#!/usr/bin/env python3"


def test_executable_bit_is_recorded_in_git() -> None:
    out = subprocess.run(["git", "ls-files", "-s", str(_PATH)], cwd=_REPO_ROOT,
                         capture_output=True, text=True, check=True).stdout
    if not out.strip():
        pytest.skip("entrypoint not yet staged/committed")
    assert out.split()[0] == "100755", out


def test_active_and_healthy_exits_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc, out = _apply(tmp_path, capsys)
    assert rc == 0, out
    assert out.startswith("APPLY: OK")
    _assert_one_plain_line(out)


@pytest.mark.parametrize(
    "kw",
    [
        pytest.param({"status": "planned"}, id="planned"),
        pytest.param({"remove_entry": True}, id="entry_absent"),
        pytest.param({"record": None}, id="record_missing"),
        pytest.param({"record": "{not json"}, id="record_malformed"),
        pytest.param({"record": {**HEALTHY, "prune_exit_code": 3}}, id="unhealthy_prune"),
        pytest.param({"record": {**HEALTHY, "snapshot_count": None}}, id="unknown_count"),
        pytest.param({"record": {**HEALTHY, "snapshot_timestamp_utc":
                                 _iso(NOW - timedelta(hours=28, seconds=1))}}, id="stale_anchor"),
    ],
)
def test_failure_exits_non_zero_with_one_plain_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kw: dict[str, Any]
) -> None:
    rc, out = _apply(tmp_path, capsys, **kw)
    assert rc == 1, out
    assert out.startswith("APPLY: FAILED")
    _assert_one_plain_line(out)
    # Same-fixture healthy control.
    control = tmp_path / "control"
    control.mkdir()
    assert _apply(control, capsys)[0] == 0


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-000 file")
def test_unreadable_record_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    inv = _setup(tmp_path)
    state = tmp_path / "state" / "last-backup.json"
    state.chmod(0o000)
    try:
        rc = verify.main(["--apply", "--inventory", str(inv)], now=NOW)
    finally:
        state.chmod(0o640)
    out = capsys.readouterr().out
    assert rc == 1 and "not readable" in out
    _assert_one_plain_line(out)
    assert verify.main(["--apply", "--inventory", str(inv)], now=NOW) == 0


def test_real_inventory_status_is_a_supported_lifecycle_state() -> None:
    """F4 (post-merge): the documented activation commit flips the real entry to
    active, so the real inventory may be either; behaviour is tested on copies."""
    inventory = json.loads(_INVENTORY.read_text(encoding="utf-8"))
    (entry,) = [e for e in inventory["services"] if e.get("name") == COMPONENT]
    assert entry["status"] in {"planned", "active"}


def test_planned_copy_refuses_and_names_planned(tmp_path: Path,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    """Until activation flips the entry, verification must refuse, even with a
    healthy record; the same fixture at active passes."""
    rc, out = _apply(tmp_path, capsys, status="planned")
    assert rc == 1 and "planned" in out
    _assert_one_plain_line(out)
    control = tmp_path / "control"
    control.mkdir()
    assert _apply(control, capsys, status="active")[0] == 0


def test_dry_run_exits_zero_and_reads_nothing(tmp_path: Path,
                                              capsys: pytest.CaptureFixture[str]) -> None:
    missing = tmp_path / "nope.json"
    assert verify.main(["--dry-run", "--inventory", str(missing)]) == 0
    assert "DRY-RUN" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [[], ["--bogus"], ["--apply", "--dry-run"], ["--inventory"]])
def test_usage_error(argv: list[str]) -> None:
    assert verify.main(argv) == 2


def test_runs_by_path_as_the_deployer_invokes_it(tmp_path: Path) -> None:
    inv = _setup(tmp_path, status="planned")
    proc = subprocess.run([sys.executable, str(_PATH), "--apply", "--inventory", str(inv)],
                          capture_output=True, text=True, check=False, cwd=tmp_path)
    assert proc.returncode == 1, proc.stderr
    assert proc.stdout.startswith("APPLY: FAILED")
