"""Tests for ``check_deadline`` in ``tooling/scripts/validate_architecture_data.py``
(#1205, mission office4-backup-backoff-alert-01M9EJ9K, data-model "Validation").

Risk guarded: a typo in an inventory ``health_check.deadline`` block silently
disables the office4 nightly missed-backup page. The script is not a package,
so it is loaded from its file path, as the sibling validator tests do.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO_ROOT / "tooling" / "scripts" / "validate_architecture_data.py"
_INVENTORY = _REPO_ROOT / "docs" / "design" / "architecture" / "data" / "service-inventory.json"

_spec = importlib.util.spec_from_file_location("validate_architecture_data", _SCRIPT)
vad = importlib.util.module_from_spec(_spec)
sys.modules["validate_architecture_data"] = vad
assert _spec.loader is not None
_spec.loader.exec_module(vad)


def _entry() -> dict[str, Any]:
    """The real office4-restic-backup entry shape, trimmed to what the rule reads."""
    return {
        "name": "office4-restic-backup",
        "type": "systemd_user_timer",
        "status": "active",
        "health_check": {
            "method": "state-file",
            "state_path": "/mnt/backups/office4/state/last-backup.json",
            "deadline": {
                "component_id": "office4-restic-backup-nightly",
                "local_time": "09:00",
                "window_start_local": "03:20",
                "timezone": "America/New_York",
                "arrival_key": "script_finished_at_utc",
                "message": "no record from office4 since {window_start}.",
            },
            "key_ledger": {
                "adjudicated": {"restic_exit_code": {"good_values": [0]}},
                "diagnostic_only": {"script_finished_at_utc": {"reason": "witness"}},
            },
        },
    }


def _set(path: str, value: Any) -> dict[str, Any]:
    entry = _entry()
    node = entry
    *parents, leaf = path.split(".")
    for key in parents:
        node = node[key]
    node[leaf] = value
    return entry


@pytest.mark.parametrize(
    ("entry", "extra_names"),
    [
        (_set("health_check.method", "http"), []),
        (_set("health_check.deadline.local_time", "9am"), []),
        (_set("health_check.deadline.window_start_local", "09:30"), []),
        (_set("health_check.deadline.timezone", "America/Nowhere"), []),
        (_entry(), ["office4-restic-backup-nightly"]),  # collides with another entry
        (_set("health_check.deadline.component_id", "office4-restic-backup"), []),
        (_set("health_check.deadline.arrival_key", "finished_at"), []),
        (_set("health_check.deadline.message", "missed since {start}"), []),
        (_set("health_check.deadline.message", "missed {window_start} {other}"), []),
        (_set("health_check.deadline.message", "missed, no placeholder"), []),
        (_set("health_check.deadline.message", "missed {window_start} {"), []),
        (_set("health_check.deadline.message", "missed {night}"), []),
        (_set("health_check.deadline.message", "missed {window_start!r}"), []),
        (_set("health_check.deadline.message", "missed {window_start:>30}"), []),
        (_set("health_check.deadline.arrival_key", ["script_finished_at_utc"]), []),
        # A non-string service name elsewhere must not crash the id count.
        (_set("health_check.deadline.component_id", ["nightly"]), [{"bad": "name"}]),
    ],
    ids=[
        "method-not-state-file", "bad-hhmm", "window-after-deadline", "bad-zone",
        "duplicate-id", "id-equals-entry-name", "arrival-key-undeclared",
        "wrong-placeholder", "extra-placeholder", "no-placeholder",
        "malformed-brace", "unknown-field", "conversion", "format-spec",
        "arrival-key-not-string", "non-string-ids",
    ],
)
def test_malformed_deadline_block_is_rejected(entry: dict, extra_names: list[Any]) -> None:
    """Risk: each malformed block would merge and silently disable the page."""
    others = [{"name": name, "type": "systemd_user_timer"} for name in extra_names]
    doc = {"services": [entry, *others]}
    findings = list(vad.check_deadline(entry, "t.json", vad._deadline_id_counts(doc)))
    assert [f.rule for f in findings] == ["deadline"], findings


def test_real_inventory_deadline_block_passes() -> None:
    """Risk: the shipped inventory block itself fails its own rule."""
    doc = json.loads(_INVENTORY.read_text(encoding="utf-8"))
    counts = vad._deadline_id_counts(doc)
    declared = [
        e for e in doc["services"]
        if isinstance(e.get("health_check"), dict) and "deadline" in e["health_check"]
    ]
    assert [e["name"] for e in declared] == ["office4-restic-backup"]
    assert list(vad.check_deadline(declared[0], "service-inventory.json", counts)) == []
