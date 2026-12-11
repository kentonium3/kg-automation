"""Migrate kg-automation's GitHub labels to the scheme in ``label-taxonomy.json``.

Usage: ``python3 -m scripts.repo_labels.migrate [--repo R] [--taxonomy PATH] COMMAND``

Commands (contract: kitty-specs/repo-label-scheme-01M9K4R4/contracts/label-migration-cli.md):

- ``create-labels --log FILE``      create missing new labels, sync colour/description (additive)
- ``rename-labels --log FILE``      rename the one-to-one retired labels in place (a pair whose
                                    target already exists falls back to per-item migration)
- ``plan --out FILE``               dry run over every issue and PR; writes nothing to GitHub
- ``apply --plan FILE --log FILE``  apply exactly the saved plan, one PATCH per item, resumable
- ``verify --plan FILE --out FILE`` check every plan item equals ``after``; write a record
- ``delete-retired --verified FILE --log FILE``  delete retired labels after a passing verify

Stdout is one JSON object per command. Exit 0 success, 1 refused or failed, 2 usage error.
Every mutating command requires ``--log`` and records intent before each write, then the
outcome. Plans, apply runs and verification records carry the repository and are refused
for any other ``--repo``. Authentication is the caller's existing ``gh`` session; no token
is read, written or logged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from . import taxonomy as taxonomy_mod
from .github import GhClient, GhError, Item, RateLimitExhausted, redact
from .taxonomy import Taxonomy, TaxonomyError

MAX_WRITE_ATTEMPTS = 3
EXIT_OK, EXIT_REFUSED, EXIT_USAGE = 0, 1, 2


class Client(Protocol):
    """What the commands need from GitHub (implemented by :class:`GhClient`)."""

    def list_labels(self) -> list[dict[str, str]]: ...
    def create_label(self, name: str, color: str, description: str) -> None: ...
    def update_label(self, name: str, new_name: str | None = None,
                     color: str | None = None, description: str | None = None) -> None: ...
    def delete_label(self, name: str) -> None: ...
    def iter_issues(self) -> Iterable[Item]: ...
    def get_issue(self, number: int) -> Item: ...
    def patch_issue(self, number: int, labels: Sequence[str], type: str | None = None) -> None: ...


ClientFactory = Callable[[str, float], Client]
Clock = Callable[[], datetime]


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text)


class Refused(Exception):
    """A precondition failed; the command refuses with exit 1 and a reason."""


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #

def _write_json(path: Path, doc: Any) -> bytes:
    data = (json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return data


def _read_json(path: Path, what: str) -> tuple[Any, bytes]:
    try:
        raw = path.read_bytes()
        return json.loads(raw), raw
    except OSError as exc:
        raise Refused(f"cannot read {what} {path}: {exc.strerror}") from None
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Refused(f"{what} {path} is not valid JSON: {exc}") from None


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class ChangeLog:
    """Append-only JSONL change log; each line is flushed and fsynced before returning."""

    def __init__(self, path: Path, now: Clock) -> None:
        self.path = path
        self._now = now

    def write(self, record: dict[str, Any]) -> dict[str, Any]:
        line = {"at": _iso(self._now()), **record}
        text = redact(json.dumps(line, sort_keys=True, ensure_ascii=False))
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(text + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return line

    def read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        lines = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            if raw.strip():
                lines.append(json.loads(raw))
        return lines


def _state(labels: Iterable[str], issue_type: str | None) -> dict[str, Any]:
    return {"labels": sorted(labels), "type": issue_type}


def _item_state(item: Item) -> dict[str, Any]:
    return _state(item.labels, item.type)


def _same(state: dict[str, Any], item: Item) -> bool:
    return set(state["labels"]) == set(item.labels) and state["type"] == item.type


# --------------------------------------------------------------------------- #
# create-labels / rename-labels
# --------------------------------------------------------------------------- #

def _meta(name: str, label: dict[str, str]) -> dict[str, str]:
    return {"name": name, "color": label["color"].lower(), "description": label["description"]}


def _spec_meta(name: str, tax: Taxonomy) -> dict[str, str]:
    spec = tax.labels[name]
    return {"name": name, "color": spec.color, "description": spec.description}


def cmd_create_labels(tax: Taxonomy, client: Client, log: ChangeLog) -> tuple[int, dict[str, Any]]:
    """Create missing labels and sync metadata. Intent is logged before every write."""
    present = {lab["name"]: lab for lab in client.list_labels()}
    rename_targets = {new for _, new in tax.rename_pairs()}
    created: list[str] = []
    updated: list[str] = []
    for name in sorted(tax.labels):
        spec = tax.labels[name]
        current = present.get(name)
        if current is None:
            if name in rename_targets:
                continue  # rename-labels creates it by renaming the old label
            record = {"op": "create", "before": None, "after": _spec_meta(name, tax)}
            log.write({**record, "phase": "intent"})
            client.create_label(name, spec.color, spec.description)
            log.write({**record, "phase": "done"})
            created.append(name)
        elif current["color"].lower() != spec.color or current["description"] != spec.description:
            record = {"op": "update", "before": _meta(name, current), "after": _spec_meta(name, tax)}
            log.write({**record, "phase": "intent"})
            client.update_label(name, color=spec.color, description=spec.description)
            log.write({**record, "phase": "done"})
            updated.append(name)
    return EXIT_OK, {"command": "create-labels", "created": created, "updated": updated,
                     "changes": len(created) + len(updated)}


def cmd_rename_labels(tax: Taxonomy, client: Client, log: ChangeLog) -> tuple[int, dict[str, Any]]:
    """Rename one-to-one labels in place.

    The original name, colour and description are logged before each write. A
    write whose outcome is unknown (transport failure) is resolved by re-reading
    the label list: source gone and target present means done.

    When both the source and the target already exist (for example a filer's
    REST issue creation made the target during the rollout window), the pair is
    not renamed: the target's colour and description are synced to the taxonomy
    and the pair is reported as ``fallback_per_item``. ``plan`` then migrates
    every item still carrying the source label, and ``delete-retired`` removes it.
    """
    present = {lab["name"]: lab for lab in client.list_labels()}
    renamed: list[list[str]] = []
    skipped: list[list[str]] = []
    fallback: list[list[str]] = []
    missing: list[list[str]] = []
    for old, new in tax.rename_pairs():
        spec = tax.labels[new]
        if old in present and new not in present:
            record = {"op": "rename", "before": _meta(old, present[old]), "after": _spec_meta(new, tax)}
            log.write({**record, "phase": "intent"})
            try:
                client.update_label(old, new_name=new, color=spec.color, description=spec.description)
            except RateLimitExhausted:
                log.write({**record, "phase": "skipped", "reason": "rate_limit_exhausted"})
                raise
            except GhError as exc:
                names = {lab["name"] for lab in client.list_labels()}
                if old not in names and new in names:
                    log.write({**record, "phase": "done", "reason": f"confirmed after: {exc}"})
                elif old in names and new not in names:
                    log.write({**record, "phase": "skipped", "reason": f"not applied: {exc}"})
                    raise
                else:
                    log.write({**record, "phase": "uncertain", "reason": str(exc)})
                    raise
            else:
                log.write({**record, "phase": "done"})
            renamed.append([old, new])
        elif old not in present and new in present:
            skipped.append([old, new])
        elif old in present and new in present:
            current = present[new]
            if current["color"].lower() != spec.color or current["description"] != spec.description:
                record = {"op": "update", "before": _meta(new, current), "after": _spec_meta(new, tax)}
                log.write({**record, "phase": "intent"})
                client.update_label(new, color=spec.color, description=spec.description)
                log.write({**record, "phase": "done"})
            fallback.append([old, new])
        else:
            missing.append([old, new])
    return EXIT_OK, {"command": "rename-labels", "renamed": renamed, "already": skipped,
                     "fallback_per_item": fallback, "neither_exists": missing}


# --------------------------------------------------------------------------- #
# plan
# --------------------------------------------------------------------------- #

def plan_item(tax: Taxonomy, item: Item) -> dict[str, Any] | None:
    """The planned change for one item, or None when it carries no retired label."""
    added, removed, implied = tax.map_labels(item.labels)
    if not removed:
        return None
    after_labels = (set(item.labels) - removed) | added
    conflicts: list[dict[str, Any]] = []
    priorities = sorted(after_labels & set(tax.priority_labels()))
    if len(priorities) > 1:
        conflicts.append({"code": "priority_conflict", "detail": priorities})
    after_type: str | None
    if item.kind == "pull":
        after_type = None
    elif item.type is not None:
        after_type = item.type
        if implied and item.type not in implied:
            conflicts.append({"code": "type_disagrees",
                              "detail": {"existing": item.type, "implied": sorted(implied)}})
    elif len(implied) == 1:
        after_type = next(iter(implied))
    else:
        after_type = None
        if len(implied) > 1:
            conflicts.append({"code": "type_ambiguous", "detail": sorted(implied)})
    return {
        "number": item.number,
        "kind": item.kind,
        "state": item.state,
        "before": _item_state(item),
        "after": _state(after_labels, after_type),
        "conflicts": conflicts,
    }


def _priority_before(tax: Taxonomy, labels: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for name in labels:
        entry = tax.retired.get(name)
        if entry is not None:
            out.update(t for t in entry.to if tax.labels[t].axis == "priority")
    return out


def build_plan(tax: Taxonomy, client: Client, repo: str, now: Clock) -> dict[str, Any]:
    present = {lab["name"] for lab in client.list_labels()}
    items: list[dict[str, Any]] = []
    for item in client.iter_issues():
        planned = plan_item(tax, item)
        if planned is not None:
            items.append(planned)
    items.sort(key=lambda p: p["number"])
    priorities = tax.priority_labels()
    before = {p: 0 for p in priorities}
    after = {p: 0 for p in priorities}
    conflict_codes: dict[str, int] = {}
    for planned in items:
        for p in _priority_before(tax, planned["before"]["labels"]):
            before[p] += 1
        for p in set(planned["after"]["labels"]) & set(priorities):
            after[p] += 1
        for conflict in planned["conflicts"]:
            conflict_codes[conflict["code"]] = conflict_codes.get(conflict["code"], 0) + 1
    targets = sorted({name for p in items for name in p["after"]["labels"]} - present)
    totals = {
        "items": len(items),
        "issues": sum(1 for p in items if p["kind"] == "issue"),
        "pulls": sum(1 for p in items if p["kind"] == "pull"),
        "open": sum(1 for p in items if p["state"] == "open"),
        "closed": sum(1 for p in items if p["state"] == "closed"),
        "type_backfills": sum(
            1 for p in items if p["before"]["type"] is None and p["after"]["type"] is not None
        ),
        "items_with_conflicts": sum(1 for p in items if p["conflicts"]),
        "conflicts": conflict_codes,
    }
    return {
        "generated_at": _iso(now()),
        "repo": repo,
        "taxonomy_digest": tax.digest,
        "items": items,
        "totals": totals,
        "priority_counts": {"before": before, "after": after},
        "missing_target_labels": targets,
    }


def cmd_plan(tax: Taxonomy, client: Client, repo: str, out: Path, now: Clock) -> tuple[int, dict[str, Any]]:
    plan = build_plan(tax, client, repo, now)
    raw = _write_json(out, plan)
    return EXIT_OK, {
        "command": "plan", "out": str(out), "plan_digest": digest(raw),
        "totals": plan["totals"], "priority_counts": plan["priority_counts"],
        "missing_target_labels": plan["missing_target_labels"],
    }


# --------------------------------------------------------------------------- #
# apply
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class LoadedPlan:
    doc: dict[str, Any]
    digest: str


def load_plan(path: Path, repo: str) -> LoadedPlan:
    doc, raw = _read_json(path, "plan")
    if not isinstance(doc, dict) or not isinstance(doc.get("items"), list):
        raise Refused(f"plan {path} has no items list")
    if doc.get("repo") != repo:
        raise Refused(f"plan is for {doc.get('repo')!r}, not {repo!r}")
    for entry in doc["items"]:
        if not (isinstance(entry, dict) and isinstance(entry.get("number"), int)
                and isinstance(entry.get("before"), dict) and isinstance(entry.get("after"), dict)):
            raise Refused(f"plan {path} has a malformed item: {entry!r}")
    return LoadedPlan(doc=doc, digest=digest(raw))


def _write_type(entry: dict[str, Any]) -> str | None:
    """Type to send: only for an untyped issue whose plan sets one."""
    if entry.get("kind") == "pull" or entry["before"]["type"] is not None:
        return None
    return entry["after"]["type"]


def _apply_one(client: Client, entry: dict[str, Any], log: ChangeLog,
               base: dict[str, Any]) -> tuple[str, int]:
    """Apply one plan item. Returns (outcome, writes)."""
    number = entry["number"]
    log.write({**base, "phase": "intent"})
    current = client.get_issue(number)
    if _same(entry["after"], current):
        log.write({**base, "phase": "skipped", "reason": "already"})
        return "already", 0
    if not _same(entry["before"], current):
        log.write({**base, "phase": "skipped", "reason": "drift", "current": _item_state(current)})
        return "drift", 0
    writes = 0
    for _attempt in range(MAX_WRITE_ATTEMPTS):
        error: str | None = None
        writes += 1
        try:
            client.patch_issue(number, entry["after"]["labels"], type=_write_type(entry))
        except RateLimitExhausted:
            log.write({**base, "phase": "skipped", "reason": "rate_limit_exhausted"})
            raise
        except GhError as exc:
            error = str(exc)
        try:
            current = client.get_issue(number)
        except GhError as exc:
            log.write({**base, "phase": "uncertain", "reason": f"re-read failed: {exc}"})
            return "uncertain", writes
        if _same(entry["after"], current):
            log.write({**base, "phase": "done", "reason": None if error is None else f"confirmed after: {error}"})
            return "done", writes
        if error is None or not _same(entry["before"], current):
            log.write({**base, "phase": "uncertain", "current": _item_state(current),
                       "reason": error or "write returned success but item does not match after"})
            return "uncertain", writes
        # The write failed and nothing changed: retry.
    log.write({**base, "phase": "uncertain", "reason": f"write failed {MAX_WRITE_ATTEMPTS} times"})
    return "uncertain", writes


def cmd_apply(client: Client, repo: str, plan_path: Path, log: ChangeLog) -> tuple[int, dict[str, Any]]:
    plan = load_plan(plan_path, repo)
    present = {lab["name"] for lab in client.list_labels()}
    needed = {name for entry in plan.doc["items"] for name in entry["after"]["labels"]}
    missing = sorted(needed - present)
    if missing:
        raise Refused(f"labels named by the plan do not exist yet: {missing} (run create-labels / rename-labels)")
    log.write({"op": "apply-start", "repo": repo, "plan_digest": plan.digest,
               "items": len(plan.doc["items"])})
    counts = {"done": 0, "already": 0, "drift": 0, "uncertain": 0}
    writes = 0
    drift: list[int] = []
    stopped: str | None = None
    processed = 0
    for entry in plan.doc["items"]:
        base = {"repo": repo, "number": entry["number"], "kind": entry.get("kind", "issue"),
                "before": entry["before"], "after": entry["after"], "plan_digest": plan.digest}
        try:
            outcome, n = _apply_one(client, entry, log, base)
        except RateLimitExhausted:
            stopped = "rate_limit_exhausted"
            break
        except GhError as exc:
            log.write({**base, "phase": "uncertain", "reason": f"read failed: {exc}"})
            stopped = "error"
            counts["uncertain"] += 1
            break
        processed += 1
        writes += n
        counts[outcome] += 1
        if outcome == "drift":
            drift.append(entry["number"])
        if outcome == "uncertain":
            stopped = "uncertain"
            break
    remaining = len(plan.doc["items"]) - processed
    log.write({"op": "apply-end", "repo": repo, "plan_digest": plan.digest, "stopped": stopped, **counts})
    summary = {"command": "apply", "plan_digest": plan.digest, "items": len(plan.doc["items"]),
               "writes": writes, **counts, "drift_numbers": drift, "stopped": stopped,
               "remaining": remaining, "resumable": stopped is not None}
    return (EXIT_REFUSED if stopped or drift else EXIT_OK), summary


# --------------------------------------------------------------------------- #
# verify / delete-retired
# --------------------------------------------------------------------------- #

def cmd_verify(tax: Taxonomy, client: Client, repo: str, plan_path: Path, out: Path,
               now: Clock) -> tuple[int, dict[str, Any]]:
    plan = load_plan(plan_path, repo)
    snapshot = {item.number: item for item in client.iter_issues()}
    failures: list[dict[str, Any]] = []
    for entry in plan.doc["items"]:
        current = snapshot.get(entry["number"])
        if current is None:
            failures.append({"number": entry["number"], "expected": entry["after"], "actual": None})
        elif not _same(entry["after"], current):
            failures.append({"number": entry["number"], "expected": entry["after"],
                             "actual": _item_state(current)})
    retired = tax.retired_names()
    for number in sorted(snapshot):
        leftover = sorted(snapshot[number].labels & retired)
        if leftover:
            failures.append({"number": number, "expected": "no retired labels",
                             "actual": {"retired_labels": leftover}})
    record = {"at": _iso(now()), "repo": repo, "plan_digest": plan.digest, "passed": not failures,
              "checked": len(plan.doc["items"]), "scanned": len(snapshot), "failures": failures}
    _write_json(out, record)
    summary = {"command": "verify", "out": str(out), "passed": record["passed"],
               "checked": record["checked"], "scanned": record["scanned"], "failures": len(failures)}
    return (EXIT_OK if record["passed"] else EXIT_REFUSED), summary


def _is_apply_write(line: dict[str, Any]) -> bool:
    """An apply item record (no ``op``, carries ``number``) whose write landed or may have."""
    return ("op" not in line and "number" in line
            and line.get("phase") in {"done", "uncertain"})


def cmd_delete_retired(tax: Taxonomy, client: Client, repo: str, verified_path: Path,
                       log: ChangeLog) -> tuple[int, dict[str, Any]]:
    record, _ = _read_json(verified_path, "verification record")
    if not isinstance(record, dict) or record.get("passed") is not True:
        raise Refused("verification record did not pass")
    if record.get("repo") != repo:
        raise Refused(
            f"verification record is for repository {record.get('repo')!r}, not {repo!r}"
        )
    lines = log.read()
    starts = [ln for ln in lines if ln.get("op") == "apply-start"]
    if not starts:
        raise Refused(f"log {log.path} records no apply run")
    if starts[-1].get("repo") != repo:
        raise Refused(
            f"last apply in the log was for repository {starts[-1].get('repo')!r}, not {repo!r}"
        )
    applied_digest = starts[-1].get("plan_digest")
    if record.get("plan_digest") != applied_digest:
        raise Refused("verification record is for a different plan than the last apply")
    try:
        verified_at = _parse_iso(str(record.get("at")))
    except ValueError:
        raise Refused("verification record has no valid 'at'") from None
    # Only apply runs count: label writes (create/rename/update, and this command's
    # own deletions) must not make the record stale, or a resumed or repeated
    # delete-retired would refuse after its first label.
    writes = [ln for ln in lines if ln.get("op") == "apply-start" or _is_apply_write(ln)]
    if writes and verified_at <= max(_parse_iso(ln["at"]) for ln in writes):
        raise Refused("verification record is older than the last apply write; run verify again")
    retired = tax.retired_names()
    carriers = sorted(item.number for item in client.iter_issues() if item.labels & retired)
    if carriers:
        raise Refused(f"items still carry retired labels: {carriers[:50]}")
    deleted: list[str] = []
    for label in client.list_labels():
        if label["name"] in retired:
            record = {"op": "delete", "before": _meta(label["name"], label), "after": None}
            log.write({**record, "phase": "intent"})
            client.delete_label(label["name"])
            log.write({**record, "phase": "done"})
            deleted.append(label["name"])
    return EXIT_OK, {"command": "delete-retired", "deleted": sorted(deleted)}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m scripts.repo_labels.migrate",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--repo", help="OWNER/NAME (default: the taxonomy's repository)")
    parser.add_argument("--taxonomy", type=Path, default=None,
                        help="taxonomy file (default: docs/design/architecture/data/label-taxonomy.json)")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-labels", help="create missing labels; sync colour/description")
    p.add_argument("--log", type=Path, required=True, help="change log (JSONL), appended")
    p = sub.add_parser("rename-labels", help="rename one-to-one retired labels in place")
    p.add_argument("--log", type=Path, required=True)
    p = sub.add_parser("plan", help="dry run; write the plan file")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("apply", help="apply a saved plan")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--log", type=Path, required=True)
    p.add_argument("--min-interval", type=float, default=2.0,
                   help="minimum seconds between writes (default 2.0)")
    p = sub.add_parser("verify", help="verify every plan item; write a record")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("delete-retired", help="delete retired labels after a passing verify")
    p.add_argument("--verified", type=Path, required=True)
    p.add_argument("--log", type=Path, required=True)
    return parser


def _default_factory(repo: str, min_interval: float) -> Client:
    return GhClient(repo, min_interval=min_interval)


def main(
    argv: Sequence[str] | None = None,
    *,
    client_factory: ClientFactory | None = None,
    now: Clock = _utcnow,
    stdout: Any = None,
) -> int:
    out_stream = stdout or sys.stdout
    args = build_parser().parse_args(argv)

    def emit(doc: dict[str, Any]) -> None:
        out_stream.write(redact(json.dumps(doc, sort_keys=True, ensure_ascii=False)) + "\n")

    try:
        tax = taxonomy_mod.load(args.taxonomy)
    except TaxonomyError as exc:
        emit({"command": args.command, "error": str(exc)})
        return EXIT_USAGE
    repo = args.repo or tax.repository
    factory = client_factory or _default_factory
    client = factory(repo, getattr(args, "min_interval", 2.0))
    try:
        if args.command == "create-labels":
            code, doc = cmd_create_labels(tax, client, ChangeLog(args.log, now))
        elif args.command == "rename-labels":
            code, doc = cmd_rename_labels(tax, client, ChangeLog(args.log, now))
        elif args.command == "plan":
            code, doc = cmd_plan(tax, client, repo, args.out, now)
        elif args.command == "apply":
            code, doc = cmd_apply(client, repo, args.plan, ChangeLog(args.log, now))
        elif args.command == "verify":
            code, doc = cmd_verify(tax, client, repo, args.plan, args.out, now)
        else:
            code, doc = cmd_delete_retired(tax, client, repo, args.verified, ChangeLog(args.log, now))
    except Refused as exc:
        emit({"command": args.command, "refused": str(exc)})
        return EXIT_REFUSED
    except GhError as exc:
        emit({"command": args.command, "error": str(exc),
              "rate_limited": isinstance(exc, RateLimitExhausted)})
        return EXIT_REFUSED
    emit(doc)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
