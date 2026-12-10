#!/usr/bin/env python3
"""Deploy entrypoint: verify the canary's nightly deadline rule for office4's backup.

Mission: ``office4-backup-backoff-alert-01M9EJ9K`` (issue
kentonium3/kg-automation#1205), contract ``deadline-rule.md``.

Verification-only, with NO state mutation: it never emits an alert and never
writes dedup, ledger or tick state. Run on office2 by felix-deployer (as
``claude``). It checks, in order, and stops at the first failure:

1. the inventory entry ``office4-restic-backup`` exists, is ``active`` and
   declares ``health_check.deadline``;
2. the canary registry (``load_targets``) yields an alert-eligible target for it
   with a pointer path;
3. the record is read the way the canary's deadline stage reads it: a missing
   file counts as "no record"; an unreadable or non-object file fails;
4. ``scripts.canary.deadline.evaluate_deadline`` judges it without error, with
   the canary's own skew tolerance.

The verdict is printed with the judged night and its evidence (which carries
only the arrival timestamp). ``healthy`` passes. ``missed`` also passes, with a
WARNING line: the rule is wired and reporting truthfully, and the canary pages
for a really missed night; the deploy must not fail for it. Only wiring faults
fail.

CLI contract (per docs/runbooks/deploy/discipline.md):
  --dry-run          the same read-only checks (everything here is read-only),
                     labelled DRY-RUN.
  --apply            run the checks; exit non-zero on any failure.
  --inventory PATH   inventory to read (default: this checkout's copy).

Exit codes:
  0   every check passed (verdict healthy, or missed with a warning).
  1   a check failed.
  2   usage error.
"""
from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.canary.deadline import DeadlineVerdict, evaluate_deadline
from scripts.canary.probes import _FUTURE_SKEW_TOLERANCE
from scripts.canary.registry import load_targets

COMPONENT = "office4-restic-backup"
DEFAULT_INVENTORY = _REPO_ROOT / "docs" / "design" / "architecture" / "data" / "service-inventory.json"
USAGE = "usage: verify-office4-backup-deadline.py --dry-run|--apply [--inventory PATH]\n"


class CheckFailed(Exception):
    """One failed check; the message is the plain line (no record values)."""


def _line(prefix: str, summary: str) -> None:
    sys.stdout.write(f"{prefix}: {summary}\n")


def _read_record(path: str) -> dict[str, Any] | None:
    """Read as the canary's deadline stage does; missing file means no record."""
    try:
        with open(path, encoding="utf-8") as fh:
            record = json.load(fh)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise CheckFailed(f"state file is not readable by this user: {path} ({type(exc).__name__})") from exc
    except ValueError as exc:
        raise CheckFailed(f"state file is not valid JSON: {path}") from exc
    if not isinstance(record, dict):
        raise CheckFailed(f"state file is not a JSON object: {path}")
    return record


def _verify(inventory_path: Path, now: datetime) -> tuple[str, DeadlineVerdict]:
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
    health_check = entries[0].get("health_check")
    block = health_check.get("deadline") if isinstance(health_check, dict) else None
    if not isinstance(block, dict):
        raise CheckFailed(f"{COMPONENT}: health_check declares no deadline block")

    targets, _gaps = load_targets(inventory)
    target = next((t for t in targets if t.component_id == COMPONENT), None)
    if target is None or not target.alert_eligible:
        raise CheckFailed(f"{COMPONENT}: the canary registry yields no alert-eligible target")
    if not target.pointer_path:
        raise CheckFailed(f"{COMPONENT}: the canary target has no pointer path")

    record = _read_record(target.pointer_path)
    try:
        verdict = evaluate_deadline(block, record, now, skew_tolerance=_FUTURE_SKEW_TOLERANCE)
    except Exception as exc:  # any evaluator fault is a wiring fault
        raise CheckFailed(f"{COMPONENT}: deadline evaluator raised {type(exc).__name__}") from exc
    cid = block.get("component_id", "?")
    return (f"{cid}: night {verdict.night.isoformat()} outcome {verdict.outcome!r} "
            f"({verdict.evidence})"), verdict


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

    prefix = "DRY-RUN" if args[0] == "--dry-run" else "APPLY"
    if prefix == "DRY-RUN":
        _line(prefix, "read-only; running the same checks as --apply")
    try:
        summary, verdict = _verify(inventory, now or datetime.now(UTC))
    except CheckFailed as exc:
        _line(prefix, f"FAILED {exc}")
        return 1
    if verdict.outcome == "missed":
        _line(prefix, f"WARNING night {verdict.night.isoformat()} is missed; "
                      "the rule is wired and the canary pages for it")
    _line(prefix, f"OK {summary}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
