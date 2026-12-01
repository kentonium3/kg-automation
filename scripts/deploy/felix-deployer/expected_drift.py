#!/usr/bin/env python3
"""Which baselines have FRESH, EXPECTED in-flight drift? (kentonium3/kg-automation#862)

Read-only bridge from the security-monitor audit (``audit.sh``) to felix-deployer's
pending-rebaseline token. The audit calls this once, at push time, to learn which
drifted baselines belong to an in-flight deploy that felix-deployer is already
rebaselining, so it can withhold the *push* for those (never the detection) while
still paging for everything else.

Design (see kitty-specs/drift-alert-rebaseline-suppression-01KY7GZZ/):

- **Single source of truth for the token**: reuse ``rebaseline.read_token`` — we never
  reparse or redefine the token schema (C-002). ``read_token`` already treats an
  absent or malformed token as ``None``.
- **Dedicated SHORT suppression window**: ``AUDIT_SUPPRESS_WINDOW_SECONDS`` (~15 min),
  deliberately NOT felix-deployer's 24 h ``MAX_AGE_SECONDS`` stale threshold. A
  lingering or maliciously planted token must never mute the security push for a day
  (post-plan Codex F3). In practice the token clears within ~10 s.
- **Held baselines (#1164)**: a baseline the rebaseline engine is holding in an
  open episode is withheld from the push only while the episode is inside
  ``rebaseline.CONFIRM_WINDOW_SECONDS``; after that it pages.  A pinned
  baseline with no open episode is never withheld (C-001).
- **Fresh token, no episode yet (#1164 F1b)**: the reconcile audit runs before
  the engine opens an episode, so while a token with no episode is younger than
  the window every baseline-drift record (pinned ones excepted) is withheld;
  felix-deployer's window alert is the authority.  IOC records always push.
- **Fail-safe by construction**: ANY error (import failure, missing/malformed token,
  unparseable timestamp, future timestamp) yields an EMPTY set and exit 0, so the
  audit pages exactly as it does today (FR-004/FR-005/NFR-002/NFR-003).

Usage:
    expected_drift.py --list            # print withheld baseline names, one per line
    expected_drift.py --filter-alerts   # read an audit alert file on stdin, write to stdout
                                        # only the alert records to PUSH (expected-baseline
                                        # drift records — header AND their multi-line diff
                                        # body — are dropped; IOC and unexpected records kept)

Env:
    EXPECTED_DRIFT_TOKEN_PATH    # override the token path (tests / live-verify);
                                 # unset -> felix-deployer's default token path.
"""
# ruff: noqa: EXE001 - run as `python3 expected_drift.py` by audit.sh; mode is irrelevant
from __future__ import annotations

import datetime as _dt
import logging
import os
import pathlib
import re
import sys

_log = logging.getLogger(__name__)

# A baseline-drift alert record header, as emitted by audit.sh's alert():
#   "[ALERT] <name> changed since baseline: <first diff line>"
# The diff body continues on the following lines (which do NOT start with "[ALERT]").
_BASELINE_ALERT_RE = re.compile(r"^\[ALERT\] (\S+) changed since baseline:")

# Dedicated SHORT suppression window (#862, Codex F3): ~15 min = a small multiple of
# the felix-deployer ~5-min deploy tick. NOT rebaseline.MAX_AGE_SECONDS (24 h).
AUDIT_SUPPRESS_WINDOW_SECONDS = 900


def _override_token_path() -> pathlib.Path | None:
    """Return the env-overridden token path, or ``None`` to use the default.

    ``EXPECTED_DRIFT_TOKEN_PATH`` lets tests and live-verify point at a temp token
    so felix-deployer's real state is never read/raced (Codex F4).
    """
    override = os.environ.get("EXPECTED_DRIFT_TOKEN_PATH")
    return pathlib.Path(override) if override else None


def _import_rebaseline():
    """Import the sibling engine; raises on failure (callers fail safe)."""
    # A sibling of rebaseline.py: its own dir on sys.path[0] resolves the import
    # when run as a script; insert defensively for the imported-in-tests case.
    here = str(pathlib.Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import rebaseline  # type: ignore[import-not-found]

    return rebaseline


def confirm_window_seconds() -> int:
    """The engine's episode confirmation window (single source: rebaseline.py)."""
    return int(_import_rebaseline().CONFIRM_WINDOW_SECONDS)


def held_episode_baselines(now: _dt.datetime | None = None) -> set[str]:
    """Baselines the engine is HOLDING inside its confirmation window (#1164 F1).

    felix-deployer's reconcile runs ``audit.sh`` every tick, and the audit
    pushes every record this helper does not withhold — so a held baseline
    would page during the very hold meant to absorb it.  Returns
    ``episode_unexpected`` iff an episode is open AND
    ``0 <= now - episode_since_utc < CONFIRM_WINDOW_SECONDS``; once the window
    has passed the held baselines are pushed (the engine alerts at the same
    point).  Fail-safe: absent/malformed fields, a naive or future start, or
    any error withhold nothing extra.  Never raises.
    """
    try:
        rebaseline = _import_rebaseline()
        token = rebaseline.read_token(_override_token_path())
        if not isinstance(token, dict):
            return set()
        members = token.get("episode_unexpected")
        since = token.get("episode_since_utc")
        if not (isinstance(members, list) and members
                and all(isinstance(m, str) and m for m in members)):
            return set()
        if not isinstance(since, str) or not since:
            return set()
        since_dt = _dt.datetime.fromisoformat(since)
        if since_dt.tzinfo is None:
            return set()
        now_dt = now if now is not None else _dt.datetime.now(tz=_dt.UTC)
        elapsed = (now_dt - since_dt).total_seconds()
        if 0 <= elapsed < int(rebaseline.CONFIRM_WINDOW_SECONDS):
            return set(members)
        return set()
    except Exception:  # noqa: BLE001 - fail-safe: withhold nothing extra (push)
        return set()


def pre_episode_blanket(now: _dt.datetime | None = None) -> set[str] | None:
    """F1b (#1164): withhold ALL baseline drift for a fresh token with no episode.

    The reconcile audit runs BEFORE the engine opens an episode, so the first
    tick of a new unexpected drift would page.  While a pending token exists,
    has NO episode fields at all, and is fresh
    (``0 <= now - pending_since_utc < CONFIRM_WINDOW_SECONDS``),
    felix-deployer is reconciling exactly that drift and its own
    confirmation-window alert is the authority.  Returns the baselines
    EXCLUDED from the blanket (``pinned_unexpected``: the engine already
    adjudicated them, so they are withheld only by the episode rule), or
    ``None`` when the blanket does not apply.  Fail-safe: a malformed,
    naive or future ``pending_since_utc``, malformed pins, any episode field
    present, or any error -> ``None`` (withhold nothing extra).  Never raises.
    """
    try:
        rebaseline = _import_rebaseline()
        token = rebaseline.read_token(_override_token_path())
        if not isinstance(token, dict):
            return None
        if "episode_since_utc" in token or "episode_unexpected" in token:
            return None
        since = token.get("pending_since_utc")
        if not isinstance(since, str) or not since:
            return None
        since_dt = _dt.datetime.fromisoformat(since)
        if since_dt.tzinfo is None:
            return None
        now_dt = now if now is not None else _dt.datetime.now(tz=_dt.UTC)
        elapsed = (now_dt - since_dt).total_seconds()
        if not 0 <= elapsed < int(rebaseline.CONFIRM_WINDOW_SECONDS):
            return None
        pinned = token.get("pinned_unexpected")
        if pinned is None:
            return set()
        if isinstance(pinned, list) and all(isinstance(b, str) and b for b in pinned):
            return set(pinned)
        return None
    except Exception:  # noqa: BLE001 - fail-safe: withhold nothing extra (push)
        return None


def withheld_baselines(
    now: _dt.datetime | None = None, drifted: set[str] | None = None
) -> set[str]:
    """The baselines whose drift records the audit push withholds.

    ``(fresh expected - pinned) | (episode_unexpected, while inside the
    confirmation window) | (every drifted baseline except pinned, while a
    token with no episode is inside the window — F1b)``.  *drifted* names the
    baselines in the alert file; without it the F1b term is empty.
    Never raises.
    """
    out = fresh_expected_baselines(now) | held_episode_baselines(now)
    if drifted:
        excluded = pre_episode_blanket(now)
        if excluded is not None:
            out |= set(drifted) - excluded
    return out


def push_lines(lines: list[str], now: _dt.datetime | None = None) -> list[str]:
    """The alert lines to PUSH (the ``--filter-alerts`` core)."""
    drifted = {m.group(1) for m in map(_BASELINE_ALERT_RE.match, lines) if m}
    return filter_alert_lines(lines, withheld_baselines(now, drifted))


def fresh_expected_baselines(now: _dt.datetime | None = None) -> set[str]:
    """Return baseline names with fresh, expected in-flight drift.

    Never raises. Returns an empty set on any error, or when the token is absent,
    malformed, stale (age > ``AUDIT_SUPPRESS_WINDOW_SECONDS``), or has a bad/future
    ``pending_since_utc``.
    """
    try:
        # Lazy import so an import failure degrades to an empty set (fail-safe).
        rebaseline = _import_rebaseline()

        token = rebaseline.read_token(_override_token_path())
        if not token:
            return set()

        expected = token.get("expected_baselines") or []
        pending_since = token.get("pending_since_utc")
        if not expected or not pending_since:
            return set()
        # Only a list of non-empty strings can suppress anything; any other
        # shape is corrupt and pages (#1072 post-merge Codex).
        if not isinstance(expected, list) or not all(isinstance(b, str) and b for b in expected):
            return set()

        now_dt = now if now is not None else _dt.datetime.now(tz=_dt.UTC)

        def _fresh(stamp: object) -> bool:
            since_dt = _dt.datetime.fromisoformat(str(stamp))
            age_seconds = (now_dt - since_dt).total_seconds()
            # Reject stale (older than the short window) AND future-dated stamps.
            return 0 <= age_seconds <= AUDIT_SUPPRESS_WINDOW_SECONDS

        # Each expectation is fresh from when it entered the token: a baseline
        # folded in by a later deploy (#1072, folded_at_utc) from its fold
        # time, everything else from pending_since_utc. A bad per-baseline
        # stamp makes only that baseline not-fresh (fail-safe: page).
        # Absent fold metadata means nothing was folded in; present but not a
        # mapping is corrupt, and a corrupt token suppresses nothing (page).
        folded = token.get("folded_at_utc", {})
        if not isinstance(folded, dict):
            return set()
        # A future-dated token is rejected outright, before any fold override.
        since_dt = _dt.datetime.fromisoformat(str(pending_since))
        if (now_dt - since_dt).total_seconds() < 0:
            return set()
        token_fresh = _fresh(pending_since)
        out: set[str] = set()
        for b in expected:
            if not b:
                continue
            try:
                if b in folded:
                    # Present means it must be a valid, fresh, non-future
                    # timestamp string; anything else pages (never falls back).
                    stamp = folded[b]
                    fresh = isinstance(stamp, str) and bool(stamp) and _fresh(stamp)
                else:
                    fresh = token_fresh
            except Exception:  # noqa: BLE001, S112 - this baseline pages as usual
                continue
            if fresh:
                out.add(str(b))
        return out - _pinned_unexpected(token)
    except Exception:  # noqa: BLE001 - fail-safe: any error -> empty (page as usual)
        return set()


def _pinned_unexpected(token: dict) -> set[str]:
    """Baselines the rebaseline engine is holding as unexpected (#1164, C-001).

    A pinned baseline is never suppressed, even if a later fold added it to
    ``expected_baselines``: the engine treats it as unexpected for the token's
    life (FR-009), so the daily audit must still page for it. A malformed
    field subtracts nothing (logged; stderr is discarded by audit.sh). Never
    raises.
    """
    try:
        pinned = token.get("pinned_unexpected")
        if pinned is None:
            return set()
        if isinstance(pinned, list) and all(isinstance(b, str) and b for b in pinned):
            return set(pinned)
        _log.warning("expected_drift: malformed pinned_unexpected=%r — subtracting nothing", pinned)
        return set()
    except Exception:  # noqa: BLE001 - read-only helper: on error subtract nothing
        return set()


def filter_alert_lines(lines: list[str], expected: set[str]) -> list[str]:
    """Return the alert lines to PUSH, dropping whole records for expected baselines.

    An audit alert *record* is a ``[ALERT] …`` header line followed by zero or more
    continuation lines (the multi-line ``diff`` body, which do not start with
    ``[ALERT]``). When a baseline-drift header names an *expected* baseline, the header
    **and its whole diff body** are dropped. IOC records (``[ALERT] IOC: …`` etc., which
    do not match "changed since baseline:") and unexpected-drift records are kept in
    full. Pure function — no I/O; trivially testable.
    """
    out: list[str] = []
    suppress = False
    for line in lines:
        if line.startswith("[ALERT]"):
            m = _BASELINE_ALERT_RE.match(line)
            name = m.group(1) if m else None
            if name is not None and name in expected:
                suppress = True  # drop this header and its following diff body
                continue
            suppress = False
            out.append(line)
        elif not suppress:
            out.append(line)
    return out


def _run_filter_alerts() -> int:
    """stdin (audit alert file) -> stdout (lines to push). Fail-safe: on ANY error,
    pass the input through unchanged so the audit pushes everything."""
    raw = sys.stdin.read()
    try:
        lines = raw.splitlines()
        kept = push_lines(lines)
        sys.stdout.write("\n".join(kept) + ("\n" if kept else ""))
    except Exception:  # noqa: BLE001 - fail-safe: emit original input, push everything
        sys.stdout.write(raw)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--filter-alerts" in args:
        return _run_filter_alerts()
    if "--list" in args:
        for name in sorted(withheld_baselines()):
            print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
