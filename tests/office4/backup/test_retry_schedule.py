"""Retry schedule of office4's nightly backup unit (#1205, plan.md rulings 5 and 6).

The committed unit file is parsed directly, and systemd 255's documented
behaviour is modelled in plain minutes, relative to the night's first start:

* restart waits interpolate exponentially from ``RestartSec`` to
  ``RestartMaxDelaySec`` over ``RestartSteps`` steps (``systemd.service(5)``);
* the start limit is a fixed interval that begins at the first start and resets
  once a start falls more than ``StartLimitIntervalSec`` after it
  (``ratelimit_below``), not a sliding window. It counts monotonic time, so the
  gap between nightly starts is measured in real America/New_York wall-clock
  times converted to UTC (the spring DST night is only 22 h 50 min long).

systemd itself is not tested and nothing here runs ``systemctl``.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

UNIT = Path(__file__).resolve().parents[3] / "scripts" / "office4" / "backup" / "office4-backup.service"

TIMER_START = 3 * 60 + 30  # OnCalendar 03:30, minutes after midnight
TIMER_JITTER = 10  # RandomizedDelaySec=10min
DEADLINE = 9 * 60  # the office2 canary's 09:00 ET check
NEW_YORK = ZoneInfo("America/New_York")


def _parse_unit(path: Path) -> dict[str, dict[str, list[str]]]:
    """Plain line parser: section -> key -> every value (duplicates kept)."""
    sections: dict[str, dict[str, list[str]]] = {}
    current: dict[str, list[str]] | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line[1:-1], {})
            continue
        assert current is not None, f"directive outside a section: {line!r}"
        key, _, value = line.partition("=")
        current.setdefault(key.strip(), []).append(value.strip())
    return sections


def _minutes(span: str) -> float:
    """systemd time span (``15min``, ``2h``, ``22h30min``) in minutes."""
    units = {"h": 60.0, "min": 1.0, "s": 1 / 60}
    parts = re.findall(r"(\d+)(h|min|s)", span)
    assert "".join(n + u for n, u in parts) == span, f"unsupported span {span!r}"
    return sum(int(n) * units[u] for n, u in parts)


SECTIONS = _parse_unit(UNIT)


def _one(section: str, key: str) -> str:
    values = SECTIONS[section][key]
    assert len(values) == 1, (section, key, values)
    return values[0]


RESTART_SEC = _minutes(_one("Service", "RestartSec"))
MAX_DELAY = _minutes(_one("Service", "RestartMaxDelaySec"))
STEPS = int(_one("Service", "RestartSteps"))
BURST = int(_one("Unit", "StartLimitBurst"))
WINDOW = _minutes(_one("Unit", "StartLimitIntervalSec"))


def _delay(n: int) -> float:
    """Wait before automatic restart n (0 = the first retry)."""
    if n >= STEPS:
        return MAX_DELAY
    return RESTART_SEC * (MAX_DELAY / RESTART_SEC) ** (n / STEPS)


class _StartLimit:
    """Fixed-interval start limit (systemd 255 ``ratelimit_below``)."""

    def __init__(self) -> None:
        self.begin: float | None = None
        self.count = 0

    def allow(self, t: float) -> bool:
        if self.begin is None or t - self.begin > WINDOW:
            self.begin, self.count = t, 0
        self.count += 1
        return self.count <= BURST


def _failed_night(duration: float, limit: _StartLimit, first: float = 0.0) -> list[float]:
    """Start times (allowed and the first refused one) when every attempt fails
    after *duration* minutes. The last element is the refused start."""
    starts: list[float] = []
    t = first
    while True:
        starts.append(t)
        if not limit.allow(t):
            return starts
        t += duration + _delay(len(starts) - 1)


def test_unit_declares_exact_directives() -> None:
    """Risk: a misspelt or changed directive is ignored by systemd, silently
    losing the backoff, the cap or the safety window."""
    assert SECTIONS["Unit"]["StartLimitIntervalSec"] == ["22h30min"]
    assert SECTIONS["Unit"]["StartLimitBurst"] == ["6"]
    assert SECTIONS["Service"]["RestartSec"] == ["15min"]
    assert SECTIONS["Service"]["RestartSteps"] == ["4"]
    assert SECTIONS["Service"]["RestartMaxDelaySec"] == ["2h"]
    assert SECTIONS["Service"]["Type"] == ["oneshot"]
    assert SECTIONS["Service"]["Restart"] == ["on-failure"]
    assert SECTIONS["Service"]["TimeoutStartSec"] == ["3h"]


def test_waits_follow_exponential_interpolation() -> None:
    """Risk: the documented schedule (15/25/42/71/120 min) drifts from the unit."""
    waits = [round(_delay(n), 1) for n in range(5)]
    assert waits == [15.0, 25.2, 42.4, 71.4, 120.0]


def test_six_unreachable_attempts_start_before_nine() -> None:
    """Risk: retries outlast the 09:00 check when office2 is unreachable
    (attempts end within ~7 min, plan ruling 6), worst-case timer jitter."""
    first = TIMER_START + TIMER_JITTER
    starts = _failed_night(7, _StartLimit(), first=first)
    assert len(starts) == BURST + 1  # six allowed, then one refused
    assert starts[BURST - 1] < DEADLINE


@pytest.mark.parametrize("duration", [*range(1, 155, 5), 155])
def test_seventh_start_is_refused(duration: int) -> None:
    """Risk: the cap of 6 attempts leaks for attempts that fail in under about
    2.6 h (office2 unreachable is about 7 min). Longer failures are a known
    limitation (plan ruling 5, revised)."""
    limit = _StartLimit()
    starts = _failed_night(duration, limit)
    assert len(starts) == BURST + 1
    assert starts[-1] - starts[0] <= WINDOW  # refused inside the same window


def _start(day: date, jitter: int) -> datetime:
    """The timer's start on *day* at 03:30 + *jitter* min local, as UTC."""
    local = datetime(day.year, day.month, day.day, 3, 30, tzinfo=NEW_YORK)
    return (local + timedelta(minutes=jitter)).astimezone(UTC)


def _min_nightly_gap(year: int) -> float:
    """Shortest monotonic gap, in minutes, between consecutive nightly starts."""
    gaps = []
    day = date(year, 1, 1)
    while day.year == year:
        nxt = day + timedelta(days=1)
        latest = _start(day, TIMER_JITTER)
        earliest_next = _start(nxt, 0)
        gaps.append((earliest_next - latest).total_seconds() / 60)
        day = nxt
    return min(gaps)


def test_failed_night_never_blocks_next_night() -> None:
    """Risk: after a fully failed night, systemd refuses the next night's run
    and a second night's backup is lost (data loss). The most important check:
    the window closes before the next night's first start for every night of
    the year, including the spring DST night (22 h 50 min, 03:40 EST to 03:30
    EDT), under the worst timer jitter pair.
    """
    gap = _min_nightly_gap(2026)
    assert gap == 22 * 60 + 50  # the spring-forward night, 2026-03-07 -> 03-08
    assert WINDOW < gap
    limit = _StartLimit()
    _failed_night(7, limit)  # first start at 0 = the latest 03:40 start
    assert limit.allow(gap)  # the next night's earliest start is allowed
