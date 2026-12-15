"""Reservation journal for the inference seam (R12 #2-5, #8, #15).

One append-only JSONL file per UTC accounting day holds `reserve`, `settle`
and refused (`settle`-shaped, attempt 0) entries. Every write and every
admission read happens under one `fcntl` lock on `journal/.lock`.

Security property (NFR-001): every entry is validated against a CLOSED field
allowlist. String fields are identifiers, enum members, timestamps or
pattern-checked references, so no prompt, reply, subject or body text can be
written. Errors carry fixed codes only, never values.
"""

from __future__ import annotations

import fcntl
import json
import math
import os
import re
import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from scripts.common.inference.outcomes import (
    FAILED_CAUSES,
    REFUSED_CAUSES,
    SUBJECT_REF_RE,
    UNDECIDED_REASONS,
    InferenceError,
)

STATE_DIR_ENV = "FELIX_INFERENCE_STATE_DIR"
DEFAULT_STATE_DIR = "/data/services/openclaw/state/inference"
LOCK_TIMEOUT_SECONDS = 10.0
JOURNAL_RETENTION_DAYS = 365
ALERT_RETENTION_DAYS = 30
PRUNE_INTERVAL_SECONDS = 3600.0

ERROR_CODES = ("lock_timeout", "invalid_entry", "write_failed", "journal_corrupt")

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,63}\Z")
_FN_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+\Z")
_ULID_RE = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}\Z")
_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z\Z")
_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\Z")
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

OUTCOMES = ("decided", "undecided", "failed")
_CAUSES = FAILED_CAUSES + REFUSED_CAUSES
_TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")

_last_prune: dict[str, float] = {}


class JournalError(InferenceError):
    """Fixed-code journal failure. `str(error)` is the code and nothing else."""

    def __init__(self, code: str) -> None:
        if code not in ERROR_CODES:
            raise ValueError("unknown journal error code")
        super().__init__(code)
        self.code = code


def default_state_dir() -> Path:
    override = os.environ.get(STATE_DIR_ENV, "").strip()
    return Path(override) if override else Path(DEFAULT_STATE_DIR)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def format_ts(now: datetime) -> str:
    return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def accounting_day_for(now: datetime) -> str:
    return now.astimezone(timezone.utc).date().isoformat()


def new_call_id(now: datetime | None = None) -> str:
    """ULID: 48-bit ms timestamp + 80 random bits, Crockford base32 (26 chars)."""
    ms = int((now or utc_now()).timestamp() * 1000)
    value = (ms << 80) | secrets.randbits(80)
    chars = []
    for _ in range(26):
        chars.append(_CROCKFORD[value & 31])
        value >>= 5
    return "".join(reversed(chars))


# ---------------------------------------------------------------- validation


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_money(v: Any) -> bool:
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v) and v >= 0
    except OverflowError:  # e.g. a 10**400 integer: invalid data, not a crash
        return False


def _str_ok(v: Any, rx: re.Pattern[str]) -> bool:
    return isinstance(v, str) and rx.match(v) is not None


def _day_ok(v: Any) -> bool:
    if not _str_ok(v, _DAY_RE):
        return False
    try:
        date.fromisoformat(v)
    except ValueError:
        return False
    return True


def _opt(check: Any) -> Any:
    return lambda v: v is None or check(v)


_COMMON = {
    "kind": lambda v: v in ("reserve", "settle"),
    "ts": lambda v: _str_ok(v, _TS_RE),
    "call_id": lambda v: _str_ok(v, _ULID_RE),
}
_RESERVE_FIELDS = {
    **_COMMON,
    "attempt": lambda v: _is_int(v) and 1 <= v <= 2,
    "accounting_day": _day_ok,
    "function": lambda v: _str_ok(v, _FN_RE),
    "provider": lambda v: _str_ok(v, _ID_RE),
    "model": lambda v: _str_ok(v, _ID_RE),
    "budget_group": lambda v: _str_ok(v, _ID_RE),
    "max_cost_usd": _is_money,
    "subject_ref": _opt(lambda v: isinstance(v, str) and SUBJECT_REF_RE.match(v) is not None),
}
_SETTLE_FIELDS = {
    **_COMMON,
    "attempt": lambda v: _is_int(v) and 0 <= v <= 2,
    **{name: _opt(lambda v: _is_int(v) and v >= 0) for name in _TOKEN_FIELDS},
    "cost_usd": _is_money,
    "outcome": lambda v: v in OUTCOMES + ("refused",),
    "cause": _opt(lambda v: v in _CAUSES),
    "reason": _opt(lambda v: v in UNDECIDED_REASONS),
    "truncated": lambda v: isinstance(v, bool),
    "escalate_to": _opt(lambda v: _str_ok(v, _FN_RE)),
}
# A refused entry may also name where the call was routed (closed identifiers,
# no free text). Entries written before this field set existed lack all four.
_REFUSED_ATTRIBUTION_FIELDS = {
    "function": lambda v: _str_ok(v, _FN_RE),
    "provider": lambda v: _str_ok(v, _ID_RE),
    "model": lambda v: _str_ok(v, _ID_RE),
    "budget_group": lambda v: _str_ok(v, _ID_RE),
}


def validate_entry(entry: Any) -> str:
    """Return the entry kind, or raise JournalError('invalid_entry')."""
    ok = False
    kind = ""
    if isinstance(entry, dict):
        kind = entry.get("kind") if isinstance(entry.get("kind"), str) else ""
        spec = {"reserve": _RESERVE_FIELDS, "settle": _SETTLE_FIELDS}.get(kind)
        if kind == "settle" and "function" in entry:
            spec = {**_SETTLE_FIELDS, **_REFUSED_ATTRIBUTION_FIELDS}
        if spec is not None and set(entry) == set(spec):
            try:
                ok = all(spec[name](entry[name]) for name in spec)
                if ok and kind == "settle":
                    # attempt 0 is the refused shape and only that shape.
                    refused = entry["outcome"] == "refused"
                    if "function" in entry and not refused:
                        raise ValueError("attribution is only for refused entries")
                    ok = refused == (entry["attempt"] == 0)
                    if refused:
                        ok = ok and entry["cause"] == "budget_exhausted" and entry["cost_usd"] == 0
            except (OverflowError, ValueError, TypeError):
                ok = False
    if not ok:
        raise JournalError("invalid_entry")
    return kind


def reserve_entry(
    call_id: str,
    attempt: int,
    accounting_day: str,
    fn: str,
    provider: str,
    model: str,
    budget_group: str,
    max_cost_usd: float,
    subject_ref: str | None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    entry = {
        "kind": "reserve",
        "ts": format_ts(now or utc_now()),
        "call_id": call_id,
        "attempt": attempt,
        "accounting_day": accounting_day,
        "function": fn,
        "provider": provider,
        "model": model,
        "budget_group": budget_group,
        "max_cost_usd": max_cost_usd,
        "subject_ref": subject_ref,
    }
    validate_entry(entry)
    return entry


def settle_entry(
    call_id: str,
    attempt: int,
    usage: dict[str, int | None] | None,
    cost_usd: float,
    outcome: str,
    cause: str | None,
    reason: str | None,
    truncated: bool,
    escalate_to: str | None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    usage = usage or {}
    entry: dict[str, Any] = {
        "kind": "settle",
        "ts": format_ts(now or utc_now()),
        "call_id": call_id,
        "attempt": attempt,
        "cost_usd": cost_usd,
        "outcome": outcome,
        "cause": cause,
        "reason": reason,
        "truncated": truncated,
        "escalate_to": escalate_to,
    }
    for name in _TOKEN_FIELDS:
        entry[name] = usage.get(name)
    validate_entry(entry)
    return entry


def refused_entry(
    call_id: str,
    function: str,
    provider: str,
    model: str,
    budget_group: str,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Settle-shaped: attempt 0, outcome refused, budget_exhausted, cost 0.

    Carries the routing identifiers so a refusal is attributable (FR-016).
    """
    entry = settle_entry(
        call_id, 0, None, 0.0, "refused", "budget_exhausted", None, False, None, now=now
    )
    entry.update(function=function, provider=provider, model=model, budget_group=budget_group)
    validate_entry(entry)
    return entry


# ------------------------------------------------------------------- journal


@dataclass
class DayRead:
    entries: list[dict[str, Any]]
    corrupt_lines: int


class ViewResult(list):  # type: ignore[type-arg]
    """A list of rows that also reports how many journal lines were skipped."""

    corrupt_lines: int = 0


class Journal:
    def __init__(self, state_dir: str | Path | None = None) -> None:
        self.state_dir = Path(state_dir) if state_dir is not None else default_state_dir()
        self.dir = self.state_dir / "journal"
        self._depth = 0

    # -- lock
    @contextmanager
    def locked(self, timeout: float = LOCK_TIMEOUT_SECONDS) -> Iterator[None]:
        """Exclusive lock on journal/.lock. Re-entrant within this object."""
        if self._depth:
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        failure: str | None = None
        fd = -1
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.dir / ".lock", os.O_RDWR | os.O_CREAT, 0o640)
        except OSError:
            failure = "write_failed"
        if failure is None:
            deadline = time.monotonic() + timeout
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        failure = "lock_timeout"
                        break
                    time.sleep(0.01)
        if failure is not None:
            if fd >= 0:
                os.close(fd)
            raise JournalError(failure)
        self._depth = 1
        try:
            yield
        finally:
            self._depth = 0
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    def day_path(self, day: str) -> Path:
        if not _day_ok(day):
            raise JournalError("invalid_entry")
        return self.dir / f"{day}.jsonl"

    # -- write
    def append(
        self,
        entry: dict[str, Any],
        *,
        accounting_day: str,
        lock_timeout: float = LOCK_TIMEOUT_SECONDS,
    ) -> None:
        """Validate and append one entry to `accounting_day`'s file under the lock."""
        kind = validate_entry(entry)
        if kind == "reserve" and entry["accounting_day"] != accounting_day:
            raise JournalError("invalid_entry")
        path = self.day_path(accounting_day)
        line = json.dumps(entry, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
        with self.locked(lock_timeout):
            failed = False
            fd = -1
            try:
                fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o640)
                size = os.fstat(fd).st_size
                # Never glue a new line onto a torn (unterminated) last line.
                if size and os.pread(fd, 1, size - 1) != b"\n":
                    line = b"\n" + line
                failed = os.write(fd, line) != len(line)
                os.fsync(fd)
            except OSError:
                failed = True
            finally:
                if fd >= 0:
                    os.close(fd)
            if failed:
                raise JournalError("write_failed")
        self._maybe_prune()

    # -- read
    def read_day(self, day: str) -> DayRead:
        """Parse one day's file. Bad lines are counted, never raised."""
        path = self.day_path(day)
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return DayRead([], 0)
        except OSError:
            raise JournalError("journal_corrupt") from None
        entries: list[dict[str, Any]] = []
        corrupt = 0
        lines = raw.split(b"\n")
        tail = lines.pop()  # text after the last newline; empty when well-formed
        if tail:
            corrupt += 1
        for line in lines:
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                validate_entry(entry)
            except (ValueError, JournalError):
                corrupt += 1
                continue
            entries.append(entry)
        reserved = {(e["call_id"], e["attempt"]) for e in entries if e["kind"] == "reserve"}
        kept: list[dict[str, Any]] = []
        for e in entries:
            # A real settle with no reserve cannot be attributed to a group.
            if e["kind"] == "settle" and e["attempt"] > 0 and (e["call_id"], e["attempt"]) not in reserved:
                corrupt += 1
                continue
            kept.append(e)
        return DayRead(kept, corrupt)

    # -- views
    @staticmethod
    def _spent(read: DayRead, group: str) -> float:
        settles: dict[tuple[str, int], float] = {}
        for e in read.entries:
            if e["kind"] == "settle":
                key = (e["call_id"], e["attempt"])
                settles[key] = max(settles.get(key, 0.0), float(e["cost_usd"]))
        parts: list[float] = []
        for e in read.entries:
            if e["kind"] == "reserve" and e["budget_group"] == group:
                key = (e["call_id"], e["attempt"])
                parts.append(settles[key] if key in settles else float(e["max_cost_usd"]))
        return math.fsum(parts)

    def spent(self, group: str, day: str) -> float:
        """Settled cost plus the max of every open reservation. Skips corrupt lines."""
        return self._spent(self.read_day(day), group)

    def spent_checked(self, group: str, day: str) -> float:
        """As `spent`, but any corrupt line raises JournalError('journal_corrupt')."""
        read = self.read_day(day)
        if read.corrupt_lines:
            raise JournalError("journal_corrupt")
        return self._spent(read, group)

    def _joined(self, day: str) -> tuple[list[dict[str, Any]], int]:
        read = self.read_day(day)
        reserves = {(e["call_id"], e["attempt"]): e for e in read.entries if e["kind"] == "reserve"}
        rows = []
        for e in read.entries:
            if e["kind"] != "settle" or e["attempt"] == 0:
                continue
            r = reserves[(e["call_id"], e["attempt"])]
            rows.append(
                {
                    "ts": e["ts"],
                    "call_id": e["call_id"],
                    "attempt": e["attempt"],
                    "accounting_day": r["accounting_day"],
                    "function": r["function"],
                    "provider": r["provider"],
                    "model": r["model"],
                    "budget_group": r["budget_group"],
                    "subject_ref": r["subject_ref"],
                    **{n: e[n] for n in _TOKEN_FIELDS},
                    "cost_usd": e["cost_usd"],
                    "outcome": e["outcome"],
                    "cause": e["cause"],
                    "reason": e["reason"],
                    "truncated": e["truncated"],
                    "escalate_to": e["escalate_to"],
                }
            )
        return rows, read.corrupt_lines

    def usage(self, day: str, group: str | None = None) -> ViewResult:
        rows, corrupt = self._joined(day)
        out = ViewResult(r for r in rows if group is None or r["budget_group"] == group)
        out.corrupt_lines = corrupt
        return out

    def refusals(self, day: str, group: str | None = None) -> ViewResult:
        """Budget refusals for `day` (cost 0, never spend). Pre-attribution entries are skipped."""
        read = self.read_day(day)
        out = ViewResult(
            {
                "ts": e["ts"], "call_id": e["call_id"], "function": e["function"],
                "provider": e["provider"], "model": e["model"], "budget_group": e["budget_group"],
            }
            for e in read.entries
            if e["kind"] == "settle" and e["outcome"] == "refused" and "function" in e
            and (group is None or e["budget_group"] == group)
        )
        out.corrupt_lines = read.corrupt_lines
        return out

    def undecided(
        self,
        start_day: str,
        end_day: str,
        function: str | None = None,
        reason: str | None = None,
        model: str | None = None,
    ) -> ViewResult:
        if not (_day_ok(start_day) and _day_ok(end_day)):
            raise JournalError("invalid_entry")
        out = ViewResult()
        day = date.fromisoformat(start_day)
        last = date.fromisoformat(end_day)
        while day <= last:
            rows, corrupt = self._joined(day.isoformat())
            out.corrupt_lines += corrupt
            for r in rows:
                if r["outcome"] != "undecided":
                    continue
                if function is not None and r["function"] != function:
                    continue
                if reason is not None and r["reason"] != reason:
                    continue
                if model is not None and r["model"] != model:
                    continue
                out.append(r)
            day += timedelta(days=1)
        return out

    # -- retention
    def prune(self, now: datetime | None = None) -> None:
        """Delete journal files older than 365 days and alert markers older than 30."""
        today = (now or utc_now()).astimezone(timezone.utc).date()
        for directory, suffix, keep in (
            (self.dir, ".jsonl", JOURNAL_RETENTION_DAYS),
            (self.state_dir / "alerts", ".json", ALERT_RETENTION_DAYS),
        ):
            try:
                names = os.listdir(directory)
            except OSError:
                continue
            for name in names:
                stem = name[: -len(suffix)]
                if not name.endswith(suffix) or not _day_ok(stem):
                    continue
                if (today - date.fromisoformat(stem)).days > keep:
                    try:
                        os.unlink(directory / name)
                    except OSError:
                        pass  # retention is best effort

    def _maybe_prune(self) -> None:
        key = str(self.state_dir)
        mono = time.monotonic()
        last = _last_prune.get(key)
        if last is not None and mono - last < PRUNE_INTERVAL_SECONDS:
            return
        _last_prune[key] = mono
        self.prune()
