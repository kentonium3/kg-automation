"""Finite, private rejection checkpoints; never completed-review authority.

Runtime identity is scoped by the hosted cache key. This module performs no I/O.
Invalid cache is ignored: it may optimize eligibility, never authorize mutations.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from typing import Any

from .policy import valid_repository
from .proposals import REJECTION_CODES
from .snapshot import canonical_hash

COOLDOWN = timedelta(hours=72)
MAX_RECORDS = 500
_HASH = re.compile(r"[a-f0-9]{64}")
_FIELDS = {"issue", "policy_hash", "fingerprint", "checked_at", "error_code", "stage", "context_hash"}


def _time(value: Any) -> datetime | None:
    try:
        if isinstance(value, str) and len(value) <= 64:
            value = datetime.fromisoformat(value)
        if isinstance(value, datetime) and value.tzinfo is not None:
            return value.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def _hash(value: Any) -> bool:
    return type(value) is str and _HASH.fullmatch(value) is not None


def _number(value: Any) -> bool:
    return type(value) is int and 0 < value < 2**63


def _rejection(value: Any) -> bool:
    return (
        type(value) is dict
        and set(value) == {"issue", "error_code", "stage"}
        and _number(value["issue"])
        and type(value["error_code"]) is str
        and value["error_code"] in REJECTION_CODES
        and type(value["stage"]) is str
        and value["stage"] in {"classify", "organize"}
    )


def empty_state(repository: str) -> dict[str, Any]:
    """Return a new checkpoint without any suppression or completion claims."""
    return {"version": 1, "repository": repository, "records": []}


def _context_hash(snapshot: dict[str, Any]) -> str:
    return canonical_hash({"candidates": snapshot.get("candidates", []), "completeness": snapshot.get("completeness", {})})


def sanitize_state(value: Any, repository: str, now: Any) -> dict[str, Any]:
    """Keep only bounded, unambiguous, unexpired records for this repository.

    Valid fields constrain a serialized checkpoint to well below one MiB. There
    is no stored expiry to forge: the 72-hour bound is always derived locally.
    """
    out = empty_state(repository)
    instant = _time(now)
    if (
        instant is None
        or not valid_repository(repository)
        or type(value) is not dict
        or set(value) != {"version", "repository", "records"}
        or type(value["version"]) is not int
        or value["version"] != 1
        or value["repository"] != repository
        or type(value["records"]) is not list
        or len(value["records"]) > MAX_RECORDS
    ):
        return out
    records: dict[int, dict[str, Any]] = {}
    duplicates: set[int] = set()
    for row in value["records"]:
        if type(row) is not dict or set(row) != _FIELDS:
            continue
        checked = _time(row["checked_at"])
        rejection = {key: row[key] for key in ("issue", "error_code", "stage")}
        if (
            not _rejection(rejection)
            or not _hash(row["policy_hash"])
            or not _hash(row["fingerprint"])
            or (row["stage"] == "classify" and row["context_hash"] is not None)
            or (row["stage"] == "organize" and not _hash(row["context_hash"]))
            or type(row["checked_at"]) is not str
            or checked is None
            or not checked <= instant < checked + COOLDOWN
        ):
            continue
        number = row["issue"]
        if number in records:
            duplicates.add(number)
        records[number] = dict(row)
    out["records"] = [records[number] for number in sorted(records) if number not in duplicates]
    return out


def suppressed_targets(state: Any, snapshot: dict[str, Any]) -> set[int]:
    """Match only unchanged source evidence and policy at frozen snapshot time."""
    if snapshot.get("mode") == "group":
        return set()
    clean = sanitize_state(state, snapshot["repository"], snapshot["generated_at"])
    records = {row["issue"]: row for row in clean["records"]}
    return {
        issue["number"]
        for issue in snapshot["targets"]
        if issue["number"] in records
        and records[issue["number"]]["policy_hash"] == snapshot["policy_hash"]
        and records[issue["number"]]["fingerprint"] == issue["fingerprint"]
        and (
            records[issue["number"]]["stage"] == "classify"
            or records[issue["number"]]["context_hash"] == _context_hash(snapshot)
        )
    }


def update_state(
    state: Any,
    snapshot: dict[str, Any],
    rejections: list[dict[str, Any]],
    successful_issues: list[int],
) -> dict[str, Any]:
    """Record exhausted rejections for later runs; successes clear old failures."""
    out = sanitize_state(state, snapshot["repository"], snapshot["generated_at"])
    instant = _time(snapshot["generated_at"])
    if instant is None or snapshot.get("mode") == "group":
        return out
    records = {row["issue"]: row for row in out["records"]}
    successful = {number for number in successful_issues if _number(number)}
    targets = {issue["number"]: issue for issue in snapshot["targets"]}
    for number in successful:
        records.pop(number, None)
    for rejected in rejections[:MAX_RECORDS]:
        if not _rejection(rejected):
            continue
        number = rejected["issue"]
        if number not in targets or number in successful:
            continue
        issue = targets[number]
        if not _hash(snapshot["policy_hash"]) or not _hash(issue["fingerprint"]):
            continue
        records[number] = {
            **rejected,
            "policy_hash": snapshot["policy_hash"],
            "fingerprint": issue["fingerprint"],
            "checked_at": instant.isoformat(),
            "context_hash": _context_hash(snapshot) if rejected["stage"] == "organize" else None,
        }
    # Evict oldest entries first; a cap can only shorten, not extend, cooldown.
    out["records"] = sorted(records.values(), key=lambda row: (row["checked_at"], row["issue"]))[-MAX_RECORDS:]
    return out
