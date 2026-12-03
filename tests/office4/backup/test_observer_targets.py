"""Inventory entry and target gate for ``office4-restic-backup`` (WP02 T007, T010).

Contract rev 2 §3: the entry is merged at ``status: planned`` and flipped to
``active`` only after the first healthy upload. The canary's registry still
lists a planned entry as a target, but marks it not alert-eligible, and
``health.evaluate`` gates it to ``suppressed`` without probing (ADR-0006).
That is what "no target while planned" means without a canary code change
(C-004): nothing is probed and nothing can page.

Every negative case uses a deep copy of the real entry, never an edit of the
real inventory. The real entry's own status is only asserted to be a supported
lifecycle state (``planned`` or ``active``), so the documented activation
commit does not break these tests (post-merge fix F4); planned suppression is
tested on an explicitly planned copy and active behaviour on an active copy.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.canary.health import evaluate as health_evaluate
from scripts.canary.registry import ALERT_ELIGIBLE_STATUSES, load_targets
from tests.office4.backup.conftest import EXCLUDES

REPO_ROOT = Path(__file__).resolve().parents[3]
_VALIDATOR = REPO_ROOT / "tooling" / "scripts" / "validate_architecture_data.py"
_spec = importlib.util.spec_from_file_location("validate_architecture_data", _VALIDATOR)
assert _spec is not None and _spec.loader is not None
_vad = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("validate_architecture_data", _vad)
_spec.loader.exec_module(_vad)
validate_document = _vad.validate_document
INVENTORY_PATH = REPO_ROOT / "docs" / "design" / "architecture" / "data" / "service-inventory.json"
COMPONENT = "office4-restic-backup"
STATE_PATH = "/mnt/backups/office4/state/last-backup.json"
LIFECYCLE_STATES = {"planned", "active"}
NOW = datetime(2026, 12, 3, 12, 0, 0, tzinfo=UTC)

#: data-model.md rev 2, "Entity: backup record", the Ledger column, verbatim.
EXPECTED_ADJUDICATED = {
    "producer": {"good_values": ["office4-restic-backup"]},
    "schema_version": {"good_values": [1]},
    "restic_exit_code": {"good_values": [0]},
    "prune_exit_code": {"good_values": [0]},
    "integrity_check_passed": {"good_values": [True, None]},
    "last_integrity_check_utc": {"freshness": True, "max_age_seconds": 777600},
    "snapshot_timestamp_utc": {"freshness": True, "anchor": True},
    "snapshot_count": {"minimum": 2, "unmeasured_is_unknown": True},
    "files_processed": {"minimum": 1},
    "source_roots_present": {"good_values": [True]},
    "repo_fs_free_bytes": {"minimum": 53687091200},
}
EXPECTED_DIAGNOSTIC_ONLY = {
    "snapshot_id", "repo_size_bytes", "script_finished_at_utc",
    "integrity_check_run", "failure_reason", "upload_ok", "unreadable_count",
}


def _inventory() -> dict[str, Any]:
    return json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))


def _entry(inventory: dict[str, Any]) -> dict[str, Any]:
    matches = [e for e in inventory["services"] if e.get("name") == COMPONENT]
    assert len(matches) == 1, f"expected exactly one {COMPONENT} entry, found {len(matches)}"
    return matches[0]


def _with_entry(change: dict[str, Any]) -> dict[str, Any]:
    inventory = copy.deepcopy(_inventory())
    _entry(inventory).update(change)
    return inventory


def _never(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("a planned component must not be probed")


# --- T007: the entry itself ---------------------------------------------------


def test_entry_identity_fields() -> None:
    entry = _entry(_inventory())
    assert entry["type"] == "systemd_user_timer"
    assert entry["status"] in LIFECYCLE_STATES
    assert entry["host"] == "office4"
    assert entry["observed_on"] == "office2"
    assert entry["deployed_by"] == "manual"
    assert entry["risk_tier"] == 2
    assert entry["repository"] == "sftp:office2-backup:/repo"
    assert entry["password_file"] == "/etc/restic/office4-password"
    assert entry["backup_sources"] == ["/home/kgale"]


def test_health_check_shape() -> None:
    hc = _entry(_inventory())["health_check"]
    assert hc["method"] == "state-file"
    assert hc["state_path"] == STATE_PATH
    assert hc["max_age_seconds"] == 100800
    assert hc["timeout_seconds"] == 5
    assert isinstance(hc.get("expected"), str) and "#902" in hc["expected"]


def test_activation_text_requires_an_observed_count_of_two() -> None:
    """F7 (post-merge): the inventory must match runbook step 6, not promise a
    count the first run may not reach."""
    hc = _entry(_inventory())["health_check"]
    for field in ("expected", "note"):
        assert "snapshot_count of at least 2" in hc[field], field
    assert "already 2" not in hc["expected"]


def test_ledger_equals_data_model() -> None:
    ledger = _entry(_inventory())["health_check"]["key_ledger"]
    assert ledger["reconciliation_harness"] == "tests/office4/backup/test_ledger_reconciliation.py"
    assert ledger["adjudicated"] == EXPECTED_ADJUDICATED
    assert set(ledger["diagnostic_only"]) == EXPECTED_DIAGNOSTIC_ONLY
    for key, decl in ledger["diagnostic_only"].items():
        assert isinstance(decl.get("reason"), str) and decl["reason"].strip(), key


def test_backup_excludes_mirror_excludes_txt() -> None:
    patterns = [
        line.strip() for line in EXCLUDES.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    assert patterns, "excludes.txt parsed to nothing"
    assert _entry(_inventory())["backup_excludes"] == patterns


def test_real_inventory_validates_clean_for_this_entry() -> None:
    findings = validate_document(_inventory(), "service-inventory.json")
    assert [f for f in findings if COMPONENT in f.entity] == []


# --- T010: the planned/active gate --------------------------------------------


def test_planned_entry_is_never_probed_or_alert_eligible() -> None:
    targets, gaps = load_targets(_with_entry({"status": "planned"}))
    mine = [t for t in targets if t.component_id == COMPONENT]
    assert len(mine) == 1, "the loop below must not be vacuous"
    assert "planned" not in ALERT_ELIGIBLE_STATUSES
    assert [t for t in mine if t.alert_eligible] == []
    assert [g for g in gaps if g.component_id == COMPONENT] == []
    for target in mine:
        result = health_evaluate(target, NOW, http_get=_never, run_cmd=_never, read_state=_never)
        assert result.outcome == "suppressed" and result.should_emit is False


def test_active_copy_yields_target_with_pointer_and_ledger() -> None:
    inventory = _with_entry({"status": "active"})
    targets, gaps = load_targets(inventory)
    mine = [t for t in targets if t.component_id == COMPONENT]
    assert len(mine) == 1
    target = mine[0]
    assert target.alert_eligible is True
    assert target.type == "systemd_user_timer"
    assert target.pointer_path == STATE_PATH
    assert target.health_check is not None
    assert target.health_check["key_ledger"] == _entry(inventory)["health_check"]["key_ledger"]
    assert [g for g in gaps if g.component_id == COMPONENT] == []


def test_wrong_type_spelling_is_rejected_by_validator() -> None:
    """The guard the review found: the registry skips an unknown type silently,
    so only the validator stands between a typo and a component never watched."""
    bad = _with_entry({"type": "systemd-user-timer", "status": "active"})
    bad_findings = [f for f in validate_document(bad, "service-inventory.json")
                    if COMPONENT in f.entity]
    assert any(f.rule == "unknown-entity-type" for f in bad_findings), bad_findings
    assert [t for t in load_targets(bad)[0] if t.component_id == COMPONENT] == []

    good = _with_entry({"status": "active"})
    good_findings = [f for f in validate_document(good, "service-inventory.json")
                     if COMPONENT in f.entity]
    assert good_findings == []
