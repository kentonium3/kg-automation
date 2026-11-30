#!/usr/bin/env python3
"""Deploy entrypoint — verify the rebaseline confirmation window is live.

Mission: ``rebaseline-cutover-writer-pause-01M8Q5VN`` (issue
kentonium3/kg-automation#1164).

Verification-only, with NO state mutation. felix-deployer self-updates by
``git pull`` each tick, so the changed ``rebaseline.py`` engine goes live on
office2 on the next tick after merge. This script confirms the engine that
landed carries the confirmation-window exports, and reports how many applied
records are waiting in the stamp-pending file (read-only).

CLI contract (per docs/runbooks/deploy/discipline.md):
  --dry-run   report what would be verified; no side effects.
  --apply     run the checks; exit non-zero on any failure.

Exit codes:
  0   dry-run printed; OR apply confirmed every check.
  1   apply: the engine is not importable or an export is missing or wrong.
  2   usage error.

Invocation note: felix-deployer invokes entrypoints by file path, not via
``python3 -m``. The shim below puts the felix-deployer directory on sys.path
(same bootstrap as deployer.py) so ``import rebaseline`` resolves.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import ModuleType

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_FELIX_DIR = _REPO_ROOT / "scripts" / "deploy" / "felix-deployer"
if str(_FELIX_DIR) not in sys.path:
    sys.path.insert(0, str(_FELIX_DIR))

ENGINE_MODULE = "rebaseline"
EXPECTED_WINDOW_SECONDS = 900
EXPECTED_HELD_OUTCOME = "unexpected_held"
REQUIRED_CALLABLES = ("pending_stamp", "ack_stamp")


def _print_line(prefix: str, summary: str) -> None:
    sys.stdout.write(f"{prefix}: {summary}\n")


def _check_engine(engine: ModuleType) -> list[str]:
    """Return one failure message per missing or wrong export."""
    failures: list[str] = []
    missing = object()
    window = getattr(engine, "CONFIRM_WINDOW_SECONDS", missing)
    if window is missing:
        failures.append("MISSING: CONFIRM_WINDOW_SECONDS")
    elif window != EXPECTED_WINDOW_SECONDS:
        failures.append(f"WRONG: CONFIRM_WINDOW_SECONDS={window!r}, expected {EXPECTED_WINDOW_SECONDS}")
    held = getattr(engine, "OUTCOME_UNEXPECTED_HELD", missing)
    if held is missing:
        failures.append("MISSING: OUTCOME_UNEXPECTED_HELD")
    elif held != EXPECTED_HELD_OUTCOME:
        failures.append(f"WRONG: OUTCOME_UNEXPECTED_HELD={held!r}, expected {EXPECTED_HELD_OUTCOME!r}")
    for name in REQUIRED_CALLABLES:
        if not callable(getattr(engine, name, None)):
            failures.append(f"MISSING: {name} is absent or not callable")
    return failures


def _dry_run() -> int:
    _print_line("DRY-RUN", f"would import {ENGINE_MODULE} from {_FELIX_DIR}")
    _print_line("DRY-RUN", f"would assert CONFIRM_WINDOW_SECONDS == {EXPECTED_WINDOW_SECONDS}")
    _print_line("DRY-RUN", f"would assert OUTCOME_UNEXPECTED_HELD == {EXPECTED_HELD_OUTCOME!r}")
    _print_line("DRY-RUN", f"would assert callable: {', '.join(REQUIRED_CALLABLES)}")
    _print_line("DRY-RUN", "would read the stamp-pending file (read-only) and print its record count")
    return 0


def _apply() -> int:
    try:
        engine = importlib.import_module(ENGINE_MODULE)
    except ImportError as exc:
        _print_line("APPLY", f"IMPORT-FAILED: {ENGINE_MODULE} — {exc}")
        _print_line("APPLY", "FAILED: 1 check(s) did not pass")
        return 1
    _print_line("APPLY", f"OK import: {ENGINE_MODULE}")
    failures = _check_engine(engine)
    for msg in failures:
        _print_line("APPLY", msg)
    if failures:
        _print_line("APPLY", f"FAILED: {len(failures)} check(s) did not pass")
        return 1
    # Read-only: pending_stamp() never writes, moves or deletes the file.
    batch = engine.pending_stamp()
    count = len(batch["records"]) if batch else 0
    _print_line("APPLY", f"stamp-pending records: {count}")
    _print_line("APPLY", "ALL OK: confirmation-window engine exports present")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0] not in ("--dry-run", "--apply"):
        sys.stderr.write("usage: verify-felix-deployer-confirmation-window.py --dry-run|--apply\n")
        return 2
    return _dry_run() if args[0] == "--dry-run" else _apply()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
