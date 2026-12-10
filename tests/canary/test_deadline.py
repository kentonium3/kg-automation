"""Unit tests for scripts.canary.deadline (#1205, contract deadline-rule.md §1).

The evaluator is pure, so every case injects ``now`` and a record dict built on
the real 18-key office4 backup record shape (``RECORD_KEYS``).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import pytest

from scripts.canary.deadline import UNREADABLE, evaluate_deadline, judged_night
from scripts.common.et_datetime import ET_ZONE
from tests.office4.backup.conftest import RECORD_KEYS

SKEW = timedelta(minutes=5)

DEADLINE: dict[str, Any] = {
    "component_id": "office4-restic-backup-nightly",
    "local_time": "09:00",
    "window_start_local": "03:20",
    "timezone": "America/New_York",
    "arrival_key": "script_finished_at_utc",
    "message": (
        "office4 backup missed: no record from office4 since {window_start}. "
        "office4 may not be able to reach office2 over the LAN backup path, "
        "or office4 was off."
    ),
}


def _et(y: int, mo: int, d: int, h: int, mi: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=ET_ZONE)


def _record(finished: datetime | None, **overrides: Any) -> dict[str, Any]:
    """A record with every real key; ``finished`` is the arrival witness."""
    rec: dict[str, Any] = {key: f"SENTINEL-{key}" for key in RECORD_KEYS}
    rec.update(restic_exit_code=0, snapshot_timestamp_utc="2026-12-07T08:40:00+00:00")
    rec["script_finished_at_utc"] = None if finished is None else finished.isoformat()
    rec.update(overrides)
    return rec


def _eval(record: Any, now: datetime):
    return evaluate_deadline(DEADLINE, record, now, skew_tolerance=SKEW)


def test_before_deadline_judges_previous_night() -> None:
    """Risk: judging tonight before 09:00 would page every morning at 03:20-09:00."""
    night, window_start, deadline_at = judged_night(DEADLINE, _et(2026, 12, 7, 8, 59))
    assert night == date(2026, 12, 6)
    assert window_start == _et(2026, 12, 6, 3, 20)
    assert deadline_at == _et(2026, 12, 6, 9, 0)


def test_no_record_tonight_after_deadline_is_missed_with_wording() -> None:
    """Risk: a night with no arrival goes unpaged, or pages with the wrong text."""
    verdict = _eval(_record(None), _et(2026, 12, 7, 9, 1))
    assert verdict.outcome == "missed"
    assert verdict.night == date(2026, 12, 7)
    assert verdict.signal == "missed:2026-12-07"
    assert verdict.evidence == (
        "office4 backup missed: no record from office4 since 2026-12-07T03:20:00-05:00. "
        "office4 may not be able to reach office2 over the LAN backup path, "
        "or office4 was off.; last record: none"
    )


def test_missing_file_is_missed() -> None:
    """Risk: a never-uploaded record (no file) reads as anything but missed."""
    assert _eval(None, _et(2026, 12, 7, 9, 5)).outcome == "missed"


def test_record_tonight_is_healthy() -> None:
    """Risk: a normal 03:45 arrival pages as missed (false page)."""
    verdict = _eval(_record(_et(2026, 12, 7, 3, 45)), _et(2026, 12, 7, 9, 5))
    assert verdict.outcome == "healthy"
    assert verdict.signal == "ok:2026-12-07"
    assert verdict.evidence == (
        "record received from office4 for night 2026-12-07 at "
        "2026-12-07T03:45:00-05:00; the backup result is judged separately"
    )


def test_failed_record_tonight_is_healthy_for_the_deadline() -> None:
    """Risk: a failed run double-pages (missed + failed); the failed alert owns it (FR-009)."""
    rec = _record(
        _et(2026, 12, 7, 3, 45), restic_exit_code=1, snapshot_timestamp_utc=None
    )
    assert _eval(rec, _et(2026, 12, 7, 9, 5)).outcome == "healthy"


def test_record_from_previous_night_is_missed() -> None:
    """Risk: yesterday's record satisfies today's deadline, hiding a missed night."""
    verdict = _eval(_record(_et(2026, 12, 6, 3, 45)), _et(2026, 12, 7, 9, 5))
    assert verdict.outcome == "missed"
    assert verdict.evidence.endswith("; last record: 2026-12-06T03:45:00-05:00")


def test_future_dated_record_beyond_skew_is_missed() -> None:
    """Risk: a skewed producer clock pins the rule healthy forever."""
    now = _et(2026, 12, 7, 9, 5)
    verdict = _eval(_record(now + SKEW + timedelta(seconds=1)), now)
    assert verdict.outcome == "missed"


def test_unreadable_record_is_skip() -> None:
    """Risk: a transient read fault pages, or clears, a nightly episode (I5)."""
    verdict = _eval(UNREADABLE, _et(2026, 12, 7, 9, 5))
    assert verdict.outcome == "skip"
    assert verdict.evidence == "record unreadable; nightly check skipped this pass"


@pytest.mark.parametrize(
    ("now", "expected_night"),
    [
        (_et(2026, 3, 7, 8, 59), date(2026, 3, 6)),  # EST side, before 09:00
        (_et(2026, 3, 9, 9, 0), date(2026, 3, 9)),  # EDT side, at 09:00
        (_et(2026, 10, 31, 9, 0), date(2026, 10, 31)),  # EDT side, at 09:00
        (_et(2026, 11, 2, 8, 59), date(2026, 11, 1)),  # EST side, before 09:00
    ],
)
def test_dst_boundary_is_local_nine(now: datetime, expected_night: date) -> None:
    """Risk: UTC arithmetic shifts the deadline by an hour across a DST change."""
    night, window_start, deadline_at = judged_night(DEADLINE, now)
    assert night == expected_night
    assert (deadline_at.hour, deadline_at.minute) == (9, 0)
    assert (window_start.hour, window_start.minute) == (3, 20)


def test_evidence_carries_only_the_arrival_timestamp() -> None:
    """Risk: record contents (paths, ids, sizes) leak into alert text (NFR-004)."""
    sentinel_rec = {key: f"LEAK-{key}" for key in RECORD_KEYS}
    sentinel_rec["script_finished_at_utc"] = _et(2026, 12, 7, 3, 45).isoformat()
    healthy = _eval(sentinel_rec, _et(2026, 12, 7, 9, 5))
    sentinel_rec["script_finished_at_utc"] = _et(2026, 12, 6, 3, 45).isoformat()
    missed = _eval(sentinel_rec, _et(2026, 12, 7, 9, 5))
    assert (healthy.outcome, missed.outcome) == ("healthy", "missed")
    for verdict in (healthy, missed):
        assert "LEAK-" not in verdict.evidence


def test_thirty_successful_nights_never_read_missed() -> None:
    """Risk: false pages after a successful run (NFR-002), at any time of day.

    Thirty consecutive nights straddling the 2026-11-01 fall DST change, each
    with a record arriving at 03:45 ET; checked at 09:05, 09:20, 23:50 and at
    02:00 the next morning (before that night's run).
    """
    first = date(2026, 10, 20)
    for offset in range(30):
        day = first + timedelta(days=offset)
        record = _record(_et(day.year, day.month, day.day, 3, 45))
        nxt = day + timedelta(days=1)
        checks = [
            _et(day.year, day.month, day.day, 9, 5),
            _et(day.year, day.month, day.day, 9, 20),
            _et(day.year, day.month, day.day, 23, 50),
            _et(nxt.year, nxt.month, nxt.day, 2, 0),
        ]
        for now in checks:
            assert _eval(record, now).outcome != "missed", now
