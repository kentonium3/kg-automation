"""CLI: python -m scripts.common.inference <validate-config|spend|undecided|smoke>.

Output is counts, identifiers, enums and money only. Never keys, never content.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date, timedelta
from typing import Any

from scripts.common.inference.config import InferenceConfig, load_config
from scripts.common.inference.journal import Journal, JournalError, accounting_day_for, utc_now
from scripts.common.inference.outcomes import UNDECIDED_REASONS, InferenceError
from scripts.common.inference.seam import infer

SMOKE_PROMPT = "Synthetic smoke input SMOKE-MARKER-0000. Reply with echo set to ok."
SMOKE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["echo"],
    "properties": {"echo": {"type": "string", "enum": ["ok"]}},
    "additionalProperties": False,
}
MAX_RANGE_DAYS = 366


def _config_errors(message: str) -> list[str]:
    lines = [ln[2:] for ln in message.splitlines() if ln.startswith("- ")]
    return lines or [f"config: {message.splitlines()[0] if message else 'invalid'}"]


def _print_errors(errors: list[str]) -> int:
    for e in errors:
        print(f"ERROR: {e}")
    return 2


def _day(value: str | None) -> str | None:
    if value is None:
        return accounting_day_for(utc_now())
    try:
        return date.fromisoformat(value).isoformat() if len(value) == 10 else None
    except ValueError:
        return None


def _cfg(path: str | None) -> InferenceConfig | list[str]:
    err = ""
    try:
        return load_config(path)
    except InferenceError as e:
        err = str(e)
    return _config_errors(err)


def _cmd_validate(args: argparse.Namespace, **_: Any) -> int:
    cfg = _cfg(args.config)
    if isinstance(cfg, list):
        return _print_errors(cfg)
    print(f"SUMMARY: functions={len(cfg.functions)} providers={len(cfg.providers)}")
    return 0


def _cmd_spend(args: argparse.Namespace, journal: Journal, **_: Any) -> int:
    cfg = _cfg(args.config)
    if isinstance(cfg, list):
        return _print_errors(cfg)
    day = _day(args.date)
    if day is None:
        return _print_errors(["--date: invalid_date"])
    if args.group is not None and args.group not in cfg.budgets:
        return _print_errors(["--group: unknown_group"])
    groups = [args.group] if args.group else sorted(cfg.budgets)
    functions: dict[str, dict[str, Any]] = {}
    for row in journal.usage(day, args.group):
        f = functions.setdefault(
            row["function"], {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
        )
        f["calls"] += 1
        f["input_tokens"] += row["input_tokens"] or 0
        f["output_tokens"] += row["output_tokens"] or 0
        f["cost_usd"] += float(row["cost_usd"])
    refusals = Counter(r["function"] for r in journal.refusals(day, args.group))
    totals = {}
    for g in groups:
        spent = journal.spent(g, day)  # settled cost plus open reservations
        cap = cfg.budgets[g].daily_cap_usd
        totals[g] = {"spent_usd": spent, "cap_usd": cap, "remaining_usd": max(cap - spent, 0.0)}
    if args.json:
        print(json.dumps({"day": day, "functions": functions, "groups": totals,
                          "refusals": dict(sorted(refusals.items()))}, sort_keys=True))
        return 0
    for name in sorted(functions):
        f = functions[name]
        print(
            f"FUNCTION {name} calls={f['calls']} input_tokens={f['input_tokens']} "
            f"output_tokens={f['output_tokens']} cost_usd={f['cost_usd']:.6f}"
        )
    for name in sorted(refusals):
        print(f"REFUSED function={name} n={refusals[name]}")
    for g in groups:
        t = totals[g]
        print(
            f"GROUP {g} spent_usd={t['spent_usd']:.6f} cap_usd={t['cap_usd']:.2f} "
            f"remaining_usd={t['remaining_usd']:.6f}"
        )
    print(f"SUMMARY: op=spend day={day} groups={len(groups)}")
    return 0


def _cmd_undecided(args: argparse.Namespace, journal: Journal, **_: Any) -> int:
    start, end = _day(args.from_day), _day(args.to_day)
    if start is None or end is None:
        return _print_errors(["--from/--to: invalid_date"])
    if end < start or (date.fromisoformat(end) - date.fromisoformat(start)) > timedelta(days=MAX_RANGE_DAYS):
        return _print_errors(["--from/--to: invalid_range"])
    rows = journal.undecided(start, end, args.function, args.reason, args.model)
    by_reason = Counter(r["reason"] for r in rows)
    by_function = Counter(r["function"] for r in rows)
    if args.json:
        print(json.dumps({"records": list(rows), "counts": {
            "by_reason": dict(sorted(by_reason.items())),
            "by_function": dict(sorted(by_function.items()))}}, sort_keys=True))
        return 0
    for r in rows:
        print(
            f"RECORD ts={r['ts']} call_id={r['call_id']} function={r['function']} model={r['model']} "
            f"reason={r['reason']} truncated={str(r['truncated']).lower()} "
            f"subject_ref={r['subject_ref']} escalate_to={r['escalate_to']}"
        )
    for k, v in sorted(by_reason.items()):
        print(f"COUNT reason={k} n={v}")
    for k, v in sorted(by_function.items()):
        print(f"COUNT function={k} n={v}")
    print(f"SUMMARY: op=undecided records={len(rows)}")
    return 0


def _cmd_smoke(args: argparse.Namespace, adapter_factory: Any, emit: Any, state_dir: Any, **_: Any) -> int:
    cfg = _cfg(args.config)
    if isinstance(cfg, list):
        return _print_errors(cfg)
    kind = "error"
    try:
        outcome = infer(
            function="smoke.echo", prompt=SMOKE_PROMPT, schema=SMOKE_SCHEMA, subject_ref=None,
            config=cfg, adapter_factory=adapter_factory, emit=emit, state_dir=state_dir,
        )
        kind = type(outcome).__name__.lower()
    except InferenceError:
        kind = "error"
    print(f"SUMMARY: op=smoke outcome={kind}")
    return 0 if kind in ("decided", "undecided") else 1


def main(
    argv: list[str] | None = None,
    *,
    adapter_factory: Any = None,
    emit: Any = None,
    state_dir: Any = None,
) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.common.inference")
    p.add_argument("--config", default=None)
    sub = p.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate-config")
    v.add_argument("--config", dest="config", default=argparse.SUPPRESS)
    s = sub.add_parser("spend")
    s.add_argument("--config", dest="config", default=argparse.SUPPRESS)
    s.add_argument("--date")
    s.add_argument("--group")
    s.add_argument("--json", action="store_true")
    u = sub.add_parser("undecided")
    u.add_argument("--config", dest="config", default=argparse.SUPPRESS)
    u.add_argument("--from", dest="from_day")
    u.add_argument("--to", dest="to_day")
    u.add_argument("--function")
    u.add_argument("--reason", choices=UNDECIDED_REASONS)
    u.add_argument("--model")
    u.add_argument("--json", action="store_true")
    m = sub.add_parser("smoke")
    m.add_argument("--config", dest="config", default=argparse.SUPPRESS)
    args = p.parse_args(argv)

    journal = Journal(state_dir)
    try:
        journal.prune()
    except Exception:  # noqa: BLE001 - retention is best effort
        pass
    handlers = {
        "validate-config": _cmd_validate, "spend": _cmd_spend,
        "undecided": _cmd_undecided, "smoke": _cmd_smoke,
    }
    try:
        return handlers[args.command](
            args, journal=journal, adapter_factory=adapter_factory, emit=emit, state_dir=state_dir
        )
    except JournalError as e:
        print(f"ERROR: journal: {e.code}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
