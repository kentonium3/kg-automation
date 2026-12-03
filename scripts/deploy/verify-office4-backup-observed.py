#!/usr/bin/env python3
"""Deploy entrypoint — verify office2's canary observes office4's backup.

Mission: ``office4-scheduled-backup-01M8WD9P`` (issue
kentonium3/kg-automation#913), contract rev 2 §3.

Verification-only, with NO state mutation. Run on office2 by felix-deployer
(as ``claude``) when the activation manifest is queued, after the inventory
entry ``office4-restic-backup`` is flipped from ``planned`` to ``active``. It
checks, in order, and stops at the first failure:

1. the inventory entry exists and is ``active``;
2. the canary registry (``load_targets``) yields an alert-eligible target for it;
3. the observed record at the target's pointer path exists and is readable by
   the invoking user (the ``chmod 640`` / ``claude`` group setup);
4. the record parses as a JSON object;
5. the canary's own evaluation (``health.evaluate``, which runs the key-ledger
   evaluator and the anchor freshness check) reads it ``healthy``.

The canary code is used unchanged (C-004). Output is exactly one plain line.
It names the component, the failed check and the outcome, and never prints a
record value.

CLI contract (per docs/runbooks/deploy/discipline.md):
  --dry-run          report what would be verified; reads nothing.
  --apply            run the checks; exit non-zero on any failure.
  --inventory PATH   inventory to read (default: this checkout's copy).

Exit codes:
  0   dry-run printed; OR apply confirmed every check.
  1   apply: a check failed.
  2   usage error.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.canary.health import evaluate as health_evaluate
from scripts.canary.registry import load_targets

COMPONENT = "office4-restic-backup"
DEFAULT_INVENTORY = _REPO_ROOT / "docs" / "design" / "architecture" / "data" / "service-inventory.json"
USAGE = "usage: verify-office4-backup-observed.py --dry-run|--apply [--inventory PATH]\n"


class CheckFailed(Exception):
    """One failed check; the message is the plain line (no record values)."""


def _line(prefix: str, summary: str) -> None:
    sys.stdout.write(f"{prefix}: {summary}\n")


def _no_effect(*_args: Any, **_kwargs: Any) -> Any:
    raise RuntimeError("a state-file probe uses no http or subprocess effect")


def _read_record(path: str) -> dict[str, Any]:
    """Read the record once; the canary evaluates this exact parsed object."""
    if not os.path.exists(path):
        raise CheckFailed(f"state file is missing: {path}")
    if not os.access(path, os.R_OK):
        raise CheckFailed(f"state file is not readable by this user: {path}")
    try:
        with open(path, encoding="utf-8") as fh:
            record = json.load(fh)
    except OSError as exc:
        raise CheckFailed(f"state file is not readable by this user: {path} ({type(exc).__name__})") from exc
    except ValueError as exc:
        raise CheckFailed(f"state file is not valid JSON: {path}") from exc
    if not isinstance(record, dict):
        raise CheckFailed(f"state file is not a JSON object: {path}")
    return record


def _verify(inventory_path: Path, now: datetime) -> str:
    try:
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CheckFailed(f"inventory unreadable: {inventory_path} ({type(exc).__name__})") from exc

    entries = [e for e in inventory.get("services", [])
               if isinstance(e, dict) and e.get("name") == COMPONENT]
    if len(entries) != 1:
        raise CheckFailed(f"{COMPONENT}: expected one inventory entry, found {len(entries)}")
    status = entries[0].get("status")
    if status != "active":
        raise CheckFailed(f"{COMPONENT}: inventory status is {status!r}, not 'active'")

    targets, _gaps = load_targets(inventory)
    target = next((t for t in targets if t.component_id == COMPONENT), None)
    if target is None or not target.alert_eligible:
        raise CheckFailed(f"{COMPONENT}: the canary registry yields no alert-eligible target")
    if not target.pointer_path:
        raise CheckFailed(f"{COMPONENT}: the canary target has no pointer path")

    record = _read_record(target.pointer_path)
    result = health_evaluate(
        target, now,
        http_get=_no_effect, run_cmd=_no_effect,
        read_state=lambda _path: record,
    )
    if result.outcome != "healthy":
        raise CheckFailed(f"{COMPONENT}: canary outcome is {result.outcome!r}, not 'healthy'")
    return f"{COMPONENT}: active, targeted, record readable, canary outcome 'healthy'"


def main(argv: list[str] | None = None, *, now: datetime | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    inventory = DEFAULT_INVENTORY
    if "--inventory" in args:
        i = args.index("--inventory")
        if i + 1 >= len(args):
            sys.stderr.write(USAGE)
            return 2
        inventory = Path(args[i + 1])
        del args[i:i + 2]
    if len(args) != 1 or args[0] not in ("--dry-run", "--apply"):
        sys.stderr.write(USAGE)
        return 2

    if args[0] == "--dry-run":
        _line("DRY-RUN", f"would verify {COMPONENT} in {inventory}: status active, "
                         "canary target present, record readable, canary outcome healthy")
        return 0

    try:
        summary = _verify(inventory, now or datetime.now(UTC))
    except CheckFailed as exc:
        _line("APPLY", f"FAILED {exc}")
        return 1
    _line("APPLY", f"OK {summary}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
