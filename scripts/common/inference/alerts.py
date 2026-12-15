"""Alert markers: once-per-day budget and failure alerts (R12 #18, #19).

Alert text carries identifiers and numbers only: no content, no subject refs.
Alerting is best effort and never raises into the caller.
"""

from __future__ import annotations

import fcntl
import json
import math
import os
import re
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.common.alert_bus.model import Alert, Severity
from scripts.common.inference.journal import (
    FAILED_CAUSES,
    LOCK_TIMEOUT_SECONDS,
    accounting_day_for,
    default_state_dir,
    format_ts,
    utc_now,
)

MAX_ATTEMPTS = 3
_GROUP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_FN_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+\Z")


def budget_key(group: str) -> str:
    if not _GROUP_RE.match(group):
        raise ValueError("invalid group")
    return f"budget:{group}"


def failure_key(function: str) -> str:
    if not _FN_RE.match(function):
        raise ValueError("invalid function")
    return f"failure:{function}"


def budget_alert(group: str, spent_usd: float, cap_usd: float) -> Alert:
    budget_key(group)
    if not (math.isfinite(spent_usd) and math.isfinite(cap_usd)):
        raise ValueError("non-finite amount")
    return Alert(
        source="inference-budget",
        severity=Severity.WARN,
        title="Inference budget reached",
        description=f"Budget group {group}: spent ${spent_usd:.2f} of ${cap_usd:.2f} daily cap.",
    )


def failure_alert(function: str, cause: str) -> Alert:
    failure_key(function)
    if cause not in FAILED_CAUSES:
        raise ValueError("invalid cause")
    return Alert(
        source="inference-failure",
        severity=Severity.WARN,
        title="Inference failures",
        description=f"Function {function} failed: {cause}.",
    )


_KEY_RE = re.compile(
    r"^(budget:[A-Za-z0-9][A-Za-z0-9._-]{0,63}|failure:[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+)\Z"
)


_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z\Z")
_ENTRY_FIELDS = {"attempts", "delivered", "last_attempt_at"}


def _entry_ok(entry: Any, day: str) -> bool:
    """Closed schema: exact keys, attempts int 0..MAX (no bool), delivered bool, UTC ts on `day`."""
    if not isinstance(entry, dict) or set(entry) != _ENTRY_FIELDS:
        return False
    attempts, delivered, ts = entry["attempts"], entry["delivered"], entry["last_attempt_at"]
    if isinstance(attempts, bool) or not isinstance(attempts, int) or not 0 <= attempts <= MAX_ATTEMPTS:
        return False
    if not isinstance(delivered, bool) or not isinstance(ts, str):
        return False
    match = _TS_RE.match(ts)
    if match is None or match.group(1) != day:
        return False
    try:
        datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return False
    return True


class _MarkerStateUnknown(Exception):
    """The marker file exists but cannot be trusted (internal; never escapes)."""


def _default_emit(alert: Alert) -> Any:
    from scripts.common.alert_bus import emit

    return emit(alert)


class AlertMarkers:
    def __init__(self, state_dir: str | Path | None = None) -> None:
        self.dir = (Path(state_dir) if state_dir is not None else default_state_dir()) / "alerts"

    def _read(self, path: Path) -> dict[str, Any]:
        """Missing file -> {}. Damaged or unreadable file -> _MarkerStateUnknown."""
        unknown = False
        data: Any = None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            unknown = True
        if not unknown:
            unknown = not isinstance(data, dict) or not all(
                isinstance(k, str) and _KEY_RE.match(k) and _entry_ok(v, path.stem)
                for k, v in data.items()
            )
        if unknown:
            raise _MarkerStateUnknown
        return data  # type: ignore[no-any-return]

    def _write(self, path: Path, data: dict[str, Any]) -> None:
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)

    def marker(self, key: str, now: datetime | None = None) -> dict[str, Any]:
        day = accounting_day_for(now or utc_now())
        try:
            entry = self._read(self.dir / f"{day}.json").get(key)
        except _MarkerStateUnknown:
            return {}
        return entry if isinstance(entry, dict) else {}

    def maybe_alert(
        self,
        key: str,
        build_alert: Callable[[], Alert],
        emit: Callable[[Alert], Any] | None = None,
        now: datetime | None = None,
        lock_timeout: float = LOCK_TIMEOUT_SECONDS,
    ) -> str:
        """Return one of: delivered, skipped, failed, error. Never raises."""
        if not isinstance(key, str) or not _KEY_RE.match(key):
            return "error"  # nothing is written for an unrecognised key
        now = now or utc_now()
        emit = emit or _default_emit
        path = self.dir / f"{accounting_day_for(now)}.json"
        fd = -1
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.dir / ".lock", os.O_RDWR | os.O_CREAT, 0o640)
            deadline = time.monotonic() + lock_timeout
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        return "error"
                    time.sleep(0.01)
            try:
                data = self._read(path)
            except _MarkerStateUnknown:
                return "error"  # prior state unknown: fail closed, leave file as is
            cur = data.get(key) if isinstance(data.get(key), dict) else {}
            attempts = cur.get("attempts", 0)
            if not isinstance(attempts, int) or isinstance(attempts, bool):
                attempts = MAX_ATTEMPTS
            if cur.get("delivered") is True or attempts >= MAX_ATTEMPTS:
                return "skipped"
            data[key] = {"attempts": attempts + 1, "delivered": False, "last_attempt_at": format_ts(now)}
            self._write(path, data)
            delivered = False
            try:
                delivered = getattr(emit(build_alert()), "ok", False) is True
            except Exception:  # noqa: BLE001 - an alert failure is one failed attempt
                delivered = False
            if delivered:
                data[key]["delivered"] = True
                self._write(path, data)
            return "delivered" if delivered else "failed"
        except OSError:
            return "error"
        finally:
            if fd >= 0:
                os.close(fd)
