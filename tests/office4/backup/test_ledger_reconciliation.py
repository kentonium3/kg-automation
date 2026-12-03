"""The pinned reconciliation harness for ``office4-restic-backup``'s
``key_ledger`` (WP02 T008; contract
``kitty-specs/pointer-key-ledger-01M189P6/contracts/key-ledger.md``
Obligation 2).

This exact path is what ``service-inventory.json`` names in
``office4-restic-backup``'s ``health_check.key_ledger.reconciliation_harness``;
``test_harness_is_this_file`` checks the declaration points back here.

The **real** ``scripts/office4/backup/office4-backup.sh`` runs under WP01's
fake-command harness (the ``producer`` fixture from ``conftest.py``); nothing
touches a real host. The emitted record is reconciled against the real ledger
on the happy, preflight-failure and backup-failure paths, both for the local
record and for the observed copy uploaded to the jail (what office2 reads).
The producer writes one static ``jq -n`` with every key, so the key set is
path-invariant by construction; the failure paths are reconciled anyway because
the observed copy only exists if the upload ran, and they then drive the
evaluator, where the values (not the key set) decide health.
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from scripts.canary.health import evaluate as health_evaluate
from scripts.canary.ledger import evaluate
from scripts.canary.registry import load_targets
from scripts.canary.run import _default_read_state
from tests.canary.ledger_reconcile import (
    EmissionResult,
    assert_harness_paths_exist,
    assert_reconciles,
    assert_selection_matches,
    declared_keys,
    load_ledgers,
)
from tests.office4.backup.conftest import RECORD_KEYS, ProducerHarness

REPO_ROOT = Path(__file__).resolve().parents[3]
INVENTORY_PATH = REPO_ROOT / "docs" / "design" / "architecture" / "data" / "service-inventory.json"
COMPONENT = "office4-restic-backup"

REAL_INVENTORY = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
REAL_LEDGERS = load_ledgers(REAL_INVENTORY)


def _ledger() -> dict[str, Any]:
    assert COMPONENT in REAL_LEDGERS, f"{COMPONENT} declares no key_ledger"
    return REAL_LEDGERS[COMPONENT]


def _emission(text: str | None, *, process_ok: bool, detail: str) -> EmissionResult:
    document = None
    if text is not None:
        try:
            document = json.loads(text)
        except json.JSONDecodeError:
            document = None
    return EmissionResult(process_ok=process_ok, process_detail=detail,
                          document_text=text, document=document)


def _read(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.exists() else None


# --- Selection and structural floors -----------------------------------------


def test_component_declares_a_ledger() -> None:
    assert COMPONENT in REAL_LEDGERS


def test_selection_matches_with_two_ledgered_components() -> None:
    assert {"restic-backup", COMPONENT} <= set(REAL_LEDGERS)
    assert_selection_matches(set(REAL_LEDGERS), REAL_INVENTORY)


def test_selection_missing_this_component_fails() -> None:
    with pytest.raises(AssertionError, match=COMPONENT):
        assert_selection_matches(set(REAL_LEDGERS) - {COMPONENT}, REAL_INVENTORY)


def test_declared_harness_paths_exist() -> None:
    assert_harness_paths_exist(REAL_LEDGERS, REPO_ROOT)


def test_harness_is_this_file() -> None:
    this_file = Path(__file__).resolve().relative_to(REPO_ROOT).as_posix()
    assert _ledger()["reconciliation_harness"] == this_file


def test_ledger_key_set_is_wp01_record_keys() -> None:
    """Belt and braces against WP01's own canonical list (not a copy of it)."""
    assert declared_keys(_ledger()) == set(RECORD_KEYS)


# --- Real reconciliation ------------------------------------------------------

#: (id, env overrides, expected exit-code predicate, expected failure_reason)
PATHS = [
    pytest.param({}, lambda rc: rc == 0, None, id="happy"),
    pytest.param({"FAKE_RESTIC_BACKUP_RC": 1}, lambda rc: rc != 0, "backup_failed",
                 id="backup_failure"),
    pytest.param({"FAKE_RESTIC_BACKUP_RC": 3, "FAKE_RESTIC_ERRORS": 1}, lambda rc: rc != 0,
                 "backup_incomplete", id="backup_incomplete"),
    pytest.param({"FAKE_RESTIC_CAT_RC": 1}, lambda rc: rc != 0, "repo_inaccessible",
                 id="preflight_repo_inaccessible"),
    pytest.param({"FAKE_SFTP_UNREACHABLE": 1}, lambda rc: rc != 0, "repo_unreachable",
                 id="preflight_repo_unreachable"),
]


@pytest.mark.parametrize(("overrides", "rc_ok", "reason"), PATHS)
def test_local_record_reconciles(producer: ProducerHarness, overrides: dict,
                                 rc_ok: Any, reason: str | None) -> None:
    run = producer.run(**overrides)
    emitted = _emission(_read(producer.record_path), process_ok=rc_ok(run.returncode),
                        detail=f"exit {run.returncode}")
    assert_reconciles(emitted, _ledger(), COMPONENT)
    assert emitted.document["failure_reason"] == reason


@pytest.mark.parametrize(("overrides", "rc_ok", "reason"),
                         [p for p in PATHS if p.id != "preflight_repo_unreachable"])
def test_observed_copy_reconciles(producer: ProducerHarness, overrides: dict,
                                  rc_ok: Any, reason: str | None) -> None:
    """The copy office2's canary actually reads (the jail state file)."""
    run = producer.run(**overrides)
    emitted = _emission(_read(producer.remote_record_path),
                        process_ok=rc_ok(run.returncode), detail=f"exit {run.returncode}")
    assert_reconciles(emitted, _ledger(), COMPONENT)
    assert emitted.document["failure_reason"] == reason


def test_unreachable_run_leaves_no_observed_copy(producer: ProducerHarness) -> None:
    """Control for the exclusion above: unreachable means nothing was uploaded."""
    run = producer.run(FAKE_SFTP_UNREACHABLE=1)
    assert run.returncode != 0
    assert run.remote_record is None


def _restic_local(ts: datetime) -> str:
    return ts.astimezone(timezone(timedelta(hours=-5))).isoformat(timespec="milliseconds")


def test_happy_observed_copy_evaluates_ok(producer: ProducerHarness) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    run = producer.run(FAKE_SNAPSHOT_TIME=_restic_local(now - timedelta(hours=1)))
    assert run.returncode == 0
    result = evaluate(run.remote_record, _ledger(), now=now + timedelta(minutes=1))
    assert result.outcome == "ok", result.evidence


@pytest.mark.parametrize("overrides", [{"FAKE_RESTIC_BACKUP_RC": 1}, {"FAKE_RESTIC_CAT_RC": 1},
                                       {"FAKE_RESTIC_BACKUP_RC": 3, "FAKE_RESTIC_ERRORS": 1}])
def test_failed_observed_copy_evaluates_unhealthy(producer: ProducerHarness,
                                                  overrides: dict) -> None:
    now = datetime.now(UTC)
    run = producer.run(**overrides)
    result = evaluate(run.remote_record, _ledger(), now=now)
    assert result.outcome == "unhealthy", result.evidence
    assert "restic_exit_code" in result.evidence


# --- The producer's record through the canary's full path (F4, WP02 nit) ----


def _no_effect(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("a state-file probe must not use http or subprocess")


def _health_outcome(state_path: Path, now: datetime) -> Any:
    """``health.evaluate`` on an active copy of the real entry, pointed at the
    jail copy the producer uploaded; nothing reads ``/mnt``."""
    entry = copy.deepcopy(next(e for e in REAL_INVENTORY["services"]
                               if e.get("name") == COMPONENT))
    entry["status"] = "active"
    entry["health_check"]["state_path"] = str(state_path)
    targets, _gaps = load_targets({"services": [entry]})
    (target,) = targets
    return health_evaluate(target, now, http_get=_no_effect, run_cmd=_no_effect,
                           read_state=_default_read_state)


def test_producer_record_judged_through_health_evaluate(producer: ProducerHarness) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    snap_time = _restic_local(now - timedelta(hours=1))
    # A second snapshot already exists, as it will at activation (count >= 2).
    happy = producer.run(FAKE_SNAPSHOT_TIME=snap_time)
    assert happy.returncode == 0
    ok = _health_outcome(producer.remote_record_path, now + timedelta(minutes=1))
    assert ok.outcome == "healthy", ok.evidence

    incomplete = producer.run(FAKE_SNAPSHOT_TIME=snap_time, FAKE_RESTIC_BACKUP_RC=3,
                              FAKE_RESTIC_ERRORS=1)
    assert incomplete.returncode == 1
    bad = _health_outcome(producer.remote_record_path, now + timedelta(minutes=1))
    assert bad.outcome == "failed", bad.evidence
    assert "restic_exit_code" in bad.evidence
    assert "the snapshot is incomplete" in bad.evidence
