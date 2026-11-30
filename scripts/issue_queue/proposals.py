"""Strict, deterministic validation for untrusted administrative proposals.

A version-1 bundle has trusted-envelope fields version/repository/policy_hash/mode,
``decisions=[{issue, classifier, organizer}]``, ``groups`` and numeric usage. A null
organizer means classification abstained. A null priority means preserve priority,
not remove it. All evidence IDs refer to collected issue/comment/event identities.
This validator grants no live write authority; writer must refresh state independently.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

from .policy import validate_policy
from .snapshot import canonical_hash, fingerprint


class ProposalError(ValueError):
    """Untrusted output violates the administrative data contract."""

    usage: dict[str, Any] | None = None


def _object(value: Any, keys: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != keys:
        raise ProposalError("Unknown or missing proposal fields")
    return value


def _number(value: Any) -> int:
    if type(value) is not int or value <= 0:
        raise ProposalError("Invalid issue identity")
    return value


def _text(value: Any, maximum: int = 500) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > maximum
        or any(ord(c) < 32 for c in value)
        or re.search(
            r"@|www\.|[<>]|//|\]\s*[\[(]|\[[^\]]+\]\s*:|\b[A-Za-z][A-Za-z0-9+.-]*:[^\s]",
            value,
            re.IGNORECASE,
        )
    ):
        raise ProposalError("Invalid bounded rationale or summary")
    return value


def _list(value: Any, maximum: int) -> list[Any]:
    if not isinstance(value, list) or len(value) > maximum:
        raise ProposalError("Invalid proposal list budget")
    return value


def evidence_ids(issue: dict[str, Any]) -> set[str]:
    """Return evidence identifiers, not text that can invent its own authority."""
    result = {f"issue:{_number(issue.get('number'))}"}
    for name, prefix in (("comments", "comment"), ("events", "event")):
        for item in issue.get(name, []):
            if not isinstance(item, dict):
                raise ProposalError("Malformed collected evidence")
            result.add(f"{prefix}:{_number(item.get('id'))}")
    return result


def known_issues(snapshot: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Collected comparison IDs may be linked, but cannot become mutation targets."""
    result: dict[int, dict[str, Any]] = {}
    for issue in snapshot.get("candidates", []) + snapshot.get("targets", []):
        if not isinstance(issue, dict) or issue.get("state") not in {"open", "closed"}:
            raise ProposalError("Malformed issue context")
        result[_number(issue.get("number"))] = issue
    return result


def _evidence(value: Any, allowed: set[str], required: set[str]) -> None:
    values = _list(value, 100)
    if any(not isinstance(x, str) for x in values):
        raise ProposalError("Invalid evidence identity")
    if (
        len(values) != len(set(values))
        or not set(values) <= allowed
        or not required <= set(values)
    ):
        raise ProposalError("Evidence outside collected scope")


def validate_snapshot(snapshot: dict[str, Any], policy: dict[str, Any]) -> None:
    """Check trusted collector envelope and budgets before any inference request."""
    if (
        not isinstance(snapshot, dict)
        or snapshot.get("version") != 1
        or snapshot.get("repository") != policy["repository"]
        or snapshot.get("policy_hash") != canonical_hash(policy)
        or snapshot.get("policy") != policy
        or snapshot.get("mode") not in {"event", "catchup", "group", "preview", "apply"}
    ):
        raise ProposalError("Snapshot does not match trusted policy")
    targets = _list(snapshot.get("targets"), policy["limits"]["max_targets"])
    numbers: list[int] = []
    for issue in targets:
        if not isinstance(issue, dict) or issue.get("state") != "open":
            raise ProposalError("Invalid collected target")
        numbers.append(_number(issue.get("number")))
        if issue.get("fingerprint") != fingerprint(issue, policy["bot_login"]):
            raise ProposalError("Collected target fingerprint mismatch")
        if not isinstance(issue.get("complete"), dict):
            raise ProposalError("Missing context completeness")
        evidence_ids(issue)
    if len(numbers) != len(set(numbers)):
        raise ProposalError("Duplicate collected targets")
    known_issues(snapshot)
    if (
        len(json.dumps(snapshot, ensure_ascii=True))
        > policy["limits"]["max_input_chars"]
    ):
        raise ProposalError("Snapshot context exceeds input budget")


def validate_classifier(
    value: Any, issue: dict[str, Any], policy: dict[str, Any]
) -> dict[str, Any]:
    """Classifier owns a type and managed nonpriority labels only."""
    out = _object(value, {"abstain", "type", "labels", "rationale", "evidence"})
    if type(out["abstain"]) is not bool:
        raise ProposalError("Invalid abstention")
    _text(out["rationale"])
    labels = _list(out["labels"], 100)
    if any(
        not isinstance(x, str) or x not in policy["classifier_labels"] for x in labels
    ):
        raise ProposalError("Classifier label outside policy")
    if len(labels) != len(set(labels)):
        raise ProposalError("Duplicate classifier labels")
    if out["abstain"]:
        if out["type"] is not None or labels:
            raise ProposalError("Abstention cannot mutate classification")
    elif (
        out["type"] not in policy["types"]
        or policy["hold_label"] in issue["labels"]
        or not all(
            issue["complete"].get(k) is True
            for k in ("comments", "events", "hierarchy", "content")
        )
    ):
        raise ProposalError("Issue type outside policy or target requires abstention")
    _evidence(
        out["evidence"],
        evidence_ids(issue),
        set() if out["abstain"] else {f"issue:{issue['number']}"},
    )
    return copy.deepcopy(out)


def validate_organizer(
    value: Any, issue: dict[str, Any], snapshot: dict[str, Any], policy: dict[str, Any]
) -> dict[str, Any]:
    """Organizer proposes priority/duplicate links; never closure or assignment."""
    out = _object(value, {"abstain", "priority", "duplicates", "rationale", "evidence"})
    if type(out["abstain"]) is not bool:
        raise ProposalError("Invalid abstention")
    _text(out["rationale"])
    if out["priority"] is not None and (
        not isinstance(out["priority"], str)
        or out["priority"] not in policy["priority_labels"]
    ):
        raise ProposalError("Priority outside policy")
    duplicates = _list(out["duplicates"], 10)
    if out["abstain"] and (out["priority"] is not None or duplicates):
        raise ProposalError("Abstention cannot mutate organization")
    known = known_issues(snapshot)
    allowed = evidence_ids(issue) | {f"issue:{x}" for x in known}
    _evidence(
        out["evidence"],
        allowed,
        set() if out["abstain"] else {f"issue:{issue['number']}"},
    )
    seen: set[int] = set()
    for duplicate in duplicates:
        duplicate = _object(duplicate, {"issue", "rationale", "evidence"})
        number = _number(duplicate["issue"])
        if number == issue["number"] or number not in known or number in seen:
            raise ProposalError("Invalid duplicate relationship")
        seen.add(number)
        _text(duplicate["rationale"])
        _evidence(
            duplicate["evidence"],
            allowed,
            {f"issue:{issue['number']}", f"issue:{number}"},
        )
    return copy.deepcopy(out)


def validate_groups(
    value: Any, snapshot: dict[str, Any], policy: dict[str, Any]
) -> list[dict[str, Any]]:
    """Grouping is bounded to complete target reports and known existing parents."""
    groups = _list(value, policy["limits"]["max_groups"])
    if groups and snapshot["mode"] != "group":
        raise ProposalError("Grouping requires explicit grouping mode")
    targets = {i["number"]: i for i in snapshot["targets"]}
    known = known_issues(snapshot)
    allowed = set().union(*(evidence_ids(i) for i in targets.values())) | {
        f"issue:{x}" for x in known
    }
    used: set[int] = set()
    for group in groups:
        group = _object(
            group, {"parent", "members", "summary", "rationale", "evidence"}
        )
        members = _list(group["members"], policy["limits"]["max_targets"])
        numbers = [_number(x) for x in members]
        if (
            len(numbers) < policy["limits"]["min_group_size"]
            or len(numbers) != len(set(numbers))
            or used & set(numbers)
        ):
            raise ProposalError("Invalid symptom group membership")
        for number in numbers:
            if number not in targets or not all(
                targets[number]["complete"].get(k) is True
                for k in ("comments", "events", "hierarchy", "content")
            ):
                raise ProposalError("Group member lacks complete target evidence")
            if policy["hold_label"] in targets[number]["labels"]:
                raise ProposalError("Held issue cannot join an automated group")
        parent = group["parent"]
        if parent is not None:
            parent = _number(parent)
            if (
                parent in numbers
                or parent not in known
                or known[parent]["state"] != "open"
            ):
                raise ProposalError("Invalid existing parent")
        elif snapshot.get("completeness", {}).get("open") is not True:
            raise ProposalError(
                "Cannot create parent with incomplete open comparison context"
            )
        used.update(numbers)
        _text(group["summary"], 120)
        _text(group["rationale"])
        _evidence(group["evidence"], allowed, {f"issue:{x}" for x in numbers})
    return copy.deepcopy(groups)


def validate_bundle(
    bundle: dict[str, Any], snapshot: dict[str, Any], policy: dict[str, Any]
) -> dict[str, Any]:
    """Validate all proposals and trusted envelope before any writer may inspect them."""
    policy = validate_policy(policy)
    validate_snapshot(snapshot, policy)
    out = _object(
        bundle,
        {
            "version",
            "repository",
            "policy_hash",
            "mode",
            "decisions",
            "groups",
            "usage",
            "grouping",
        },
    )
    if (
        type(out["version"]) is not int
        or out["version"] != 1
        or any(out[k] != snapshot[k] for k in ("repository", "policy_hash", "mode"))
    ):
        raise ProposalError("Proposal envelope mismatch")
    targets = {x["number"]: x for x in snapshot["targets"]}
    seen: set[int] = set()
    for decision in _list(out["decisions"], policy["limits"]["max_targets"]):
        decision = _object(decision, {"issue", "classifier", "organizer"})
        number = _number(decision["issue"])
        if number not in targets or number in seen or snapshot["mode"] == "group":
            raise ProposalError("Decision target outside collected scope")
        seen.add(number)
        classification = validate_classifier(
            decision["classifier"], targets[number], policy
        )
        if classification["abstain"]:
            if decision["organizer"] is not None:
                raise ProposalError("Organizer requires successful classification")
        elif decision["organizer"] is None:
            raise ProposalError("Successful classification lacks organizer decision")
        else:
            validate_organizer(decision["organizer"], targets[number], snapshot, policy)
    if snapshot["mode"] != "group" and seen != set(targets):
        raise ProposalError("Proposal omits collected target")
    validate_groups(out["groups"], snapshot, policy)
    usage = _object(
        out["usage"],
        {
            "calls",
            "input_tokens",
            "output_tokens",
            "input_characters",
            "per_call",
            "unknown_calls",
        },
    )
    for key in (
        "calls",
        "input_tokens",
        "output_tokens",
        "input_characters",
        "unknown_calls",
    ):
        value = usage[key]
        if type(value) is not int or value < 0:
            raise ProposalError("Invalid usage metrics")
    if (
        usage["calls"] > policy["limits"]["max_calls"]
        or usage["unknown_calls"] != 0
        or usage["output_tokens"]
        > policy["limits"]["max_output_tokens"] * usage["calls"]
        or usage["input_characters"]
        > policy["limits"]["max_input_chars"] * usage["calls"]
        or usage["input_tokens"] > 2_000_000 * usage["calls"]
    ):
        raise ProposalError("Usage exceeds configured budget")
    records = _list(usage["per_call"], policy["limits"]["max_calls"])
    if len(records) != usage["calls"]:
        raise ProposalError("Per-call usage count mismatch")
    for record in records:
        record = _object(record, {"input_tokens", "output_tokens"})
        for key, maximum in (
            ("input_tokens", 2_000_000),
            ("output_tokens", policy["limits"]["max_output_tokens"]),
        ):
            if type(record[key]) is not int or not 0 <= record[key] <= maximum:
                raise ProposalError("Invalid per-call usage metrics")
    if any(
        sum(record[key] for record in records) != usage[key]
        for key in ("input_tokens", "output_tokens")
    ):
        raise ProposalError("Per-call usage aggregates mismatch")
    grouping = _object(out["grouping"], {"status", "checked_at"})
    if (
        grouping["status"] not in {"not_requested", "analyzed", "incomplete", "skipped"}
        or grouping["checked_at"] != snapshot["generated_at"]
        or (snapshot["mode"] != "group" and grouping["status"] != "not_requested")
        or (snapshot["mode"] == "group" and grouping["status"] == "not_requested")
        or (out["groups"] and grouping["status"] != "analyzed")
    ):
        raise ProposalError("Invalid grouping status")
    return copy.deepcopy(out)


def _obj(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _array(items: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": items}


def _nullable_enum(values: list[str]) -> dict[str, Any]:
    return {"anyOf": [{"type": "string", "enum": values}, {"type": "null"}]}


def output_schema(mode: str, policy: dict[str, Any]) -> dict[str, Any]:
    """Anthropic-compatible schema; local validation owns all unsupported bounds."""
    evidence = _array({"type": "string"})
    rationale = {"type": "string"}
    if mode == "classify":
        names = policy["classifier_labels"]
        labels: dict[str, Any] = {
            "type": "string",
            **({"enum": names} if names else {}),
        }
        return _obj(
            {
                "abstain": {"type": "boolean"},
                "type": _nullable_enum(policy["types"]),
                "labels": _array(labels),
                "rationale": rationale,
                "evidence": evidence,
            }
        )
    if mode == "organize":
        duplicate = _obj(
            {"issue": {"type": "integer"}, "rationale": rationale, "evidence": evidence}
        )
        return _obj(
            {
                "abstain": {"type": "boolean"},
                "priority": _nullable_enum(list(policy["priority_labels"])),
                "duplicates": _array(duplicate),
                "rationale": rationale,
                "evidence": evidence,
            }
        )
    if mode == "group":
        group = _obj(
            {
                "parent": {"type": ["integer", "null"]},
                "members": _array({"type": "integer"}),
                "summary": rationale,
                "rationale": rationale,
                "evidence": evidence,
            }
        )
        return _obj({"groups": _array(group)})
    raise ProposalError("Unknown inference mode")
