"""Per-rule observer tests for ``office4-restic-backup`` (WP02 T009).

Every verdict here goes through office2's real felix-canary path, unchanged
(C-004): ``registry.load_targets`` over the real inventory entry (flipped to
``active`` in a copy, as activation will), then ``health.evaluate`` ->
``probes.run_probe`` -> ``_probe_freshness_with_ledger`` -> ``ledger.evaluate``,
reading the record from a ``tmp_path`` file through the canary's own default
reader. Nothing touches ``/mnt`` or ``/data``.

Each unhealthy (or unknown) case is paired with a healthy control built from
the SAME base fixture, so a rule that fires for the wrong reason, or a fixture
that is unhealthy on its own, fails the control rather than passing silently.

Outcome vocabulary (contract rev 2 §3): ``ok`` = canary ``healthy``;
``unhealthy`` = canary ``failed`` or ``stale`` (both ERROR on the next tick);
``unknown`` = canary ``unknown`` (WARN after the persistence window).
"""

from __future__ import annotations

import copy
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from scripts.canary.health import evaluate as health_evaluate
from scripts.canary.ledger import cause_text
from scripts.canary.registry import load_targets
from scripts.canary.run import _default_read_state

REPO_ROOT = Path(__file__).resolve().parents[3]
INVENTORY_PATH = REPO_ROOT / "docs" / "design" / "architecture" / "data" / "service-inventory.json"
COMPONENT = "office4-restic-backup"

NOW = datetime(2026, 12, 3, 12, 0, 0, tzinfo=UTC)
ANCHOR = datetime(2026, 12, 3, 8, 31, 7, tzinfo=UTC)
GIB = 1024**3
HOUR = timedelta(hours=1)


def _iso(ts: datetime) -> str:
    return ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


#: A healthy observed record, shaped like WP01's happy-path emission.
HEALTHY: dict[str, Any] = {
    "producer": "office4-restic-backup",
    "schema_version": 1,
    "restic_exit_code": 0,
    "prune_exit_code": 0,
    "integrity_check_passed": True,
    "last_integrity_check_utc": _iso(ANCHOR - timedelta(days=4)),
    "snapshot_timestamp_utc": _iso(ANCHOR),
    "snapshot_count": 2,
    "files_processed": 1015,
    "source_roots_present": True,
    "repo_fs_free_bytes": 400 * GIB,
    "snapshot_id": "a1b2c3d4" * 8,
    "repo_size_bytes": 123456789,
    "script_finished_at_utc": _iso(ANCHOR + timedelta(minutes=14)),
    "integrity_check_run": False,
    "failure_reason": None,
    "upload_ok": True,
    "unreadable_count": 0,
}


def _real_entry() -> dict[str, Any]:
    inventory = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
    for entry in inventory["services"]:
        if entry.get("name") == COMPONENT:
            return entry
    raise AssertionError(f"{COMPONENT} is not in the service inventory")


def _ledger() -> dict[str, Any]:
    return _real_entry()["health_check"]["key_ledger"]


def _target(state_path: Path) -> Any:
    """The canary target as it will exist once activated, pointed at tmp."""
    entry = copy.deepcopy(_real_entry())
    entry["status"] = "active"
    entry["health_check"]["state_path"] = str(state_path)
    targets, _gaps = load_targets({"services": [entry]})
    assert len(targets) == 1 and targets[0].alert_eligible
    return targets[0]


def _unexpected_effect(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("a state-file probe must not use http or subprocess")


def _observe(state_path: Path, now: datetime = NOW) -> tuple[str, str]:
    result = health_evaluate(
        _target(state_path), now,
        http_get=_unexpected_effect, run_cmd=_unexpected_effect,
        read_state=_default_read_state,
    )
    mapping = {"healthy": "ok", "failed": "unhealthy", "stale": "unhealthy", "unknown": "unknown"}
    assert result.outcome in mapping, result
    return mapping[result.outcome], result.evidence


def verdict(tmp_path: Path, record: dict[str, Any], now: datetime = NOW) -> tuple[str, str]:
    path = tmp_path / "last-backup.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return _observe(path, now)


def with_(**changes: Any) -> dict[str, Any]:
    record = dict(HEALTHY)
    record.update(changes)
    return record


def test_base_fixture_is_healthy(tmp_path: Path) -> None:
    """The control every pair below leans on."""
    assert verdict(tmp_path, HEALTHY)[0] == "ok"


# Each row: (rule, unhealthy changes, same-fixture healthy changes).
PAIRED_UNHEALTHY = [
    ("restic_rc_1", {"restic_exit_code": 1}, {"restic_exit_code": 0}),
    # F1 (post-merge): office4's good-set is {0}; rc 3 is an incomplete snapshot.
    ("restic_rc_3_incomplete", {"restic_exit_code": 3}, {"restic_exit_code": 0}),
    ("restic_rc_127_never_reached", {"restic_exit_code": 127}, {"restic_exit_code": 0}),
    # #902: prune's good-set is {0}; 3 is NOT merged in from restic's set.
    ("prune_rc_3", {"prune_exit_code": 3}, {"prune_exit_code": 0}),
    ("prune_rc_127", {"prune_exit_code": 127}, {"prune_exit_code": 0}),
    ("files_processed_0", {"files_processed": 0}, {"files_processed": 1}),
    ("source_roots_absent", {"source_roots_present": False}, {"source_roots_present": True}),
    ("free_below_50gib", {"repo_fs_free_bytes": 50 * GIB - 1}, {"repo_fs_free_bytes": 50 * GIB}),
    # P10: an unmeasurable drive is unhealthy, never unknown.
    ("free_unmeasured", {"repo_fs_free_bytes": None}, {"repo_fs_free_bytes": 51 * GIB}),
    ("integrity_failed", {"integrity_check_passed": False}, {"integrity_check_passed": True}),
    ("integrity_never_recorded_ok", {"integrity_check_passed": False}, {"integrity_check_passed": None}),
    (
        "integrity_check_stopped",
        {"last_integrity_check_utc": _iso(NOW - timedelta(days=9, seconds=1))},
        {"last_integrity_check_utc": _iso(NOW - timedelta(days=9) + timedelta(minutes=1))},
    ),
    ("snapshot_count_1_wiped", {"snapshot_count": 1}, {"snapshot_count": 2}),
    ("wrong_producer", {"producer": "restic-backup"}, {"producer": "office4-restic-backup"}),
    ("wrong_schema", {"schema_version": 2}, {"schema_version": 1}),
    (
        "anchor_stale_28h_plus_1s",
        {"snapshot_timestamp_utc": _iso(NOW - timedelta(hours=28, seconds=1))},
        {"snapshot_timestamp_utc": _iso(NOW - timedelta(hours=27, minutes=59))},
    ),
    (
        "anchor_future_dated",
        {"snapshot_timestamp_utc": _iso(NOW + timedelta(minutes=5, seconds=1))},
        {"snapshot_timestamp_utc": _iso(NOW + timedelta(minutes=4))},
    ),
]


@pytest.mark.parametrize(
    ("bad", "good"), [pytest.param(b, g, id=rule) for rule, b, g in PAIRED_UNHEALTHY]
)
def test_rule_fires_with_healthy_control(tmp_path: Path, bad: dict, good: dict) -> None:
    outcome, evidence = verdict(tmp_path, with_(**bad))
    assert outcome == "unhealthy", evidence
    control, control_evidence = verdict(tmp_path, with_(**good))
    assert control == "ok", control_evidence


def test_failing_key_is_named_in_evidence(tmp_path: Path) -> None:
    outcome, evidence = verdict(tmp_path, with_(prune_exit_code=3))
    assert outcome == "unhealthy"
    assert "prune_exit_code" in evidence
    assert verdict(tmp_path, HEALTHY)[0] == "ok"


def test_snapshot_count_unmeasured_is_unknown(tmp_path: Path) -> None:
    """Rule 8: ``null`` is unmeasured -> unknown (contract §3), not unhealthy."""
    outcome, evidence = verdict(tmp_path, with_(snapshot_count=None))
    assert outcome == "unknown", evidence
    assert verdict(tmp_path, with_(snapshot_count=2))[0] == "ok"


def test_no_suppress_window_declared() -> None:
    """P10: a blind first-run window would only hide a real wipe."""
    predicate = _ledger()["adjudicated"]["snapshot_count"]
    assert "suppress_until_utc" not in predicate
    assert predicate == {"minimum": 2, "unmeasured_is_unknown": True}


@pytest.mark.parametrize("anchor_offset", [timedelta(0), timedelta(minutes=-10)])
def test_frozen_upload_ages_out_at_28h(tmp_path: Path, anchor_offset: timedelta) -> None:
    """C7, bounded failed-upload delay: the office2 copy is frozen (every later
    upload failed), so the same healthy record ages until the anchor bound."""
    anchor = ANCHOR + anchor_offset
    frozen = with_(snapshot_timestamp_utc=_iso(anchor),
                   last_integrity_check_utc=_iso(anchor - timedelta(days=1)))
    bound = timedelta(seconds=100800)
    before, ev_before = verdict(tmp_path, frozen, now=anchor + bound - timedelta(seconds=1))
    after, ev_after = verdict(tmp_path, frozen, now=anchor + bound + timedelta(seconds=1))
    assert before == "ok", ev_before
    assert after == "unhealthy", ev_after


# --- Rule 11: missing, unreadable, malformed -> unknown, through the probe --- #


def _healthy_control_at(path: Path) -> None:
    path.write_text(json.dumps(HEALTHY), encoding="utf-8")
    path.chmod(0o640)
    assert _observe(path)[0] == "ok"


def test_missing_record_is_unknown(tmp_path: Path) -> None:
    path = tmp_path / "last-backup.json"
    outcome, evidence = _observe(path)
    assert outcome == "unknown", evidence
    _healthy_control_at(path)


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-000 file")
def test_unreadable_record_is_unknown(tmp_path: Path) -> None:
    path = tmp_path / "last-backup.json"
    path.write_text(json.dumps(HEALTHY), encoding="utf-8")
    path.chmod(0o000)
    try:
        outcome, evidence = _observe(path)
    finally:
        path.chmod(0o640)
    assert outcome == "unknown", evidence
    _healthy_control_at(path)


@pytest.mark.parametrize("text", ['{"producer": "office4-restic-backup", ', "", "[1, 2]"])
def test_malformed_record_is_unknown(tmp_path: Path, text: str) -> None:
    path = tmp_path / "last-backup.json"
    path.write_text(text, encoding="utf-8")
    outcome, evidence = _observe(path)
    assert outcome == "unknown", evidence
    _healthy_control_at(path)


# --- Rule 12: cause codes render the plain words ----------------------------- #

CAUSE_TEXT = {
    "password_unreadable": "restic password file could not be read",
    "repo_unreachable": "office2 backup account or repository could not be reached",
    "repo_inaccessible": "restic repository could not be opened",
    "backup_failed": "restic backup command failed",
    "backup_incomplete": "some files could not be read; the snapshot is incomplete",
    "unclassified": "backup script exited early for an unclassified reason",
}


def test_ledger_declares_exactly_the_six_cause_codes() -> None:
    cause = _ledger()["cause"]
    assert cause["key"] == "failure_reason"
    assert cause["codes"] == CAUSE_TEXT


@pytest.mark.parametrize("code", sorted(CAUSE_TEXT))
def test_cause_text_renders_plain_words(tmp_path: Path, code: str) -> None:
    assert cause_text({"failure_reason": code}, _ledger()) == CAUSE_TEXT[code]
    # Through the probe: a failed run's verdict carries the cause; the healthy
    # control (failure_reason null) carries none.
    outcome, evidence = verdict(tmp_path, with_(restic_exit_code=127, failure_reason=code))
    assert outcome == "unhealthy"
    assert evidence.endswith(f"; cause: {CAUSE_TEXT[code]}")
    control, control_evidence = verdict(tmp_path, HEALTHY)
    assert control == "ok" and "cause:" not in control_evidence


def test_rc3_incomplete_record_pages_with_its_cause(tmp_path: Path) -> None:
    """F1: the record the producer writes for rc 3 is unhealthy and says why."""
    outcome, evidence = verdict(tmp_path, with_(restic_exit_code=3,
                                                failure_reason="backup_incomplete",
                                                unreadable_count=2))
    assert outcome == "unhealthy", evidence
    assert "restic_exit_code" in evidence
    assert evidence.endswith("; cause: some files could not be read; the snapshot is incomplete")
    assert verdict(tmp_path, HEALTHY)[0] == "ok"
