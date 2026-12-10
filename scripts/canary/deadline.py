"""Wall-clock deadline rule for a state-file component (#1205).

Contract: ``kitty-specs/office4-backup-backoff-alert-01M9EJ9K/contracts/deadline-rule.md``
§1. An inventory ``health_check.deadline`` block says "by ``local_time`` each
day, a record must have arrived since ``window_start_local`` that day". This
module judges one record against that rule. It is pure: no I/O, and no clock
read beyond the injected ``now``. The runner (:mod:`scripts.canary.run`) reads
the state file and routes the verdict under the block's own ``component_id``.

The rule reads exactly one record field, ``deadline["arrival_key"]``, as an
arrival witness. It never judges whether the backup succeeded: a record that
reports failure still proves the producer reached office2, and the component's
own ``failed`` alert owns it (FR-009). Evidence text carries no other record
field (NFR-004).

Times are converted with an explicit zone; never a bare ``astimezone()``
(``tests/common/test_no_bare_astimezone.py``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

__all__ = [
    "UNREADABLE",
    "DeadlineVerdict",
    "evaluate_deadline",
    "judged_night",
]

#: Sentinel the caller passes when the state file exists but cannot be read or
#: parsed. It yields ``skip``: nothing is routed or stored (plan ruling 7).
UNREADABLE: Final = object()


@dataclass(frozen=True)
class DeadlineVerdict:
    """One deadline judgement (data-model.md "Deadline verdict")."""

    outcome: str  # "healthy" | "missed" | "skip"
    night: date  # the judged night (calendar date in the deadline's zone)
    signal: str  # "missed:<night>" | "ok:<night>" | "skip:<night>"
    evidence: str


def _hhmm(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def judged_night(
    deadline: Mapping[str, Any], now: datetime
) -> tuple[date, datetime, datetime]:
    """Return ``(night, window_start, deadline_at)`` for the instant *now*.

    The judged night is the local date whose ``local_time`` has most recently
    passed (plan ruling 4). From 09:00 on day D until 08:59 on D+1 the rule
    judges night D, so the outcome cannot flip at local midnight (I3).
    Both returned datetimes are aware, in the deadline's zone.
    """
    zone = ZoneInfo(deadline["timezone"])
    local_now = now.astimezone(zone)
    deadline_time = _hhmm(deadline["local_time"])
    night = local_now.date()
    if local_now < datetime.combine(night, deadline_time, tzinfo=zone):
        night -= timedelta(days=1)
    window_start = datetime.combine(
        night, _hhmm(deadline["window_start_local"]), tzinfo=zone
    )
    deadline_at = datetime.combine(night, deadline_time, tzinfo=zone)
    return night, window_start, deadline_at


def _parse_aware(value: Any) -> datetime | None:
    """Parse an aware ISO-8601 instant; anything else (incl. naive) is ``None``."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def evaluate_deadline(
    deadline: Mapping[str, Any],
    record: Mapping[str, Any] | None | object,
    now: datetime,
    *,
    skew_tolerance: timedelta,
) -> DeadlineVerdict:
    """Judge *record* against the *deadline* block at instant *now*.

    - ``record is UNREADABLE`` (or not a mapping) → ``skip``.
    - ``record is None`` (no file) → ``missed``.
    - Otherwise ``healthy`` iff ``record[arrival_key]`` is an aware ISO instant
      with ``window_start <= ts <= now + skew_tolerance``; any other value
      (absent, null, unparseable, too early, too far ahead) → ``missed``.

    Never raises on bad record content.
    """
    night, window_start, _ = judged_night(deadline, now)
    zone = window_start.tzinfo
    night_iso = night.isoformat()

    if record is UNREADABLE or (
        record is not None and not isinstance(record, Mapping)
    ):
        return DeadlineVerdict(
            outcome="skip",
            night=night,
            signal=f"skip:{night_iso}",
            evidence="record unreadable; nightly check skipped this pass",
        )

    raw = record.get(deadline["arrival_key"]) if record is not None else None
    ts = _parse_aware(raw)
    if ts is not None and window_start <= ts <= now + skew_tolerance:
        return DeadlineVerdict(
            outcome="healthy",
            night=night,
            signal=f"ok:{night_iso}",
            evidence=(
                f"record received from office4 for night {night_iso} at "
                f"{ts.astimezone(zone).isoformat()}; "
                "the backup result is judged separately"
            ),
        )

    if ts is not None:
        last = ts.astimezone(zone).isoformat()
    elif raw is None:
        last = "none"
    else:
        last = "unparseable"
    message = deadline["message"].format(window_start=window_start.isoformat())
    return DeadlineVerdict(
        outcome="missed",
        night=night,
        signal=f"missed:{night_iso}",
        evidence=f"{message}; last record: {last}",
    )
