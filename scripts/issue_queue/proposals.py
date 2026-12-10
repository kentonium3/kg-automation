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
from .prose import ProseError, render_prose
from .snapshot import canonical_hash, fingerprint

MAX_EVIDENCE_BYTES = 65_536
_PROPOSAL_CODES = {
    "Unknown or missing proposal fields": "proposal_fields_invalid",
    "Unknown or missing grouping response fields": "proposal_fields_invalid",
    "Invalid bounded rationale or summary": "proposal_text_invalid",
    "Invalid evidence identity": "proposal_evidence_invalid",
    "Evidence outside collected scope": "proposal_evidence_invalid",
    "Classifier label outside policy": "classifier_labels_invalid",
    "Duplicate classifier labels": "classifier_labels_duplicate",
    "Invalid duplicate relationship": "duplicate_relationship_invalid",
    "Priority outside policy": "proposal_priority_invalid",
    "Invalid abstention": "proposal_abstention_invalid",
    "Abstention cannot mutate classification": "proposal_abstention_invalid",
    "Abstention cannot mutate organization": "proposal_abstention_invalid",
    "Issue type outside policy or target requires abstention": "classification_not_allowed",
    "Invalid proposal list budget": "proposal_list_invalid",
    "Invalid issue identity": "proposal_identity_invalid",
    "Invalid symptom group membership": "group_membership_invalid",
    "Group member lacks complete target evidence": "group_evidence_incomplete",
    "Held issue cannot join an automated group": "group_member_held",
    "Invalid existing parent": "group_parent_invalid",
    "Cannot create parent with incomplete open comparison context": "group_context_incomplete",
    "Grouping requires explicit grouping mode": "group_mode_invalid",
}
_CODES = frozenset(_PROPOSAL_CODES.values()) | {"proposal_validation_failed"}
REJECTION_CODES = _CODES
_STAGES = frozenset({"validation", "classify", "organize", "group"})


class ProposalError(ValueError):
    """Untrusted output violates the administrative data contract."""

    usage: dict[str, Any] | None = None

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.diagnostic_code = (
            _PROPOSAL_CODES.get(message, "proposal_validation_failed")
            if type(message) is str
            else "proposal_validation_failed"
        )
        self.diagnostic_stage = "validation"


def proposal_diagnostics(error: ProposalError) -> dict[str, str]:
    """Normalize mutable metadata at emission; never inspect exception text."""
    code = error.__dict__.get("diagnostic_code")
    stage = error.__dict__.get("diagnostic_stage")
    if type(code) is not str or code not in _CODES:
        code = "proposal_validation_failed"
    if type(stage) is not str or stage not in _STAGES:
        stage = "validation"
    return {"error_code": code, "error_stage": stage}


# These shapes describe diagnostic projection, never proposal acceptance.
_CLASSIFIER = {
    "abstain": "bool",
    "type": "optional_text",
    "labels": ["text"],
    "rationale": "text",
    "evidence": ["text"],
}
_ORGANIZER = {
    "abstain": "bool",
    "priority": "optional_text",
    "duplicates": [{"issue": "int", "rationale": "text", "evidence": ["text"]}],
    "rationale": "text",
    "evidence": ["text"],
}
_GROUP = {
    "groups": [
        {
            "parent": "optional_int",
            "members": ["int"],
            "summary": "text",
            "rationale": "text",
            "evidence": ["text"],
        }
    ]
}
_SHAPES = {"classify": _CLASSIFIER, "organize": _ORGANIZER, "group": _GROUP}
_OMIT = object()


class _Projection:
    """Bound work before copying/encoding; schema prevents arbitrary traversal."""

    def __init__(self) -> None:
        self.nodes = 256  # Reserve bounded context/envelope nodes as well as data.
        self.bytes = 1024  # Reserve envelope and minimal trusted context overhead.
        self.active: set[int] = set()
        self.omissions: set[str] = set()

    def copy(self, value: Any, shape: Any, depth: int = 0) -> Any:
        if depth > 8 or self.nodes >= 2048 or self.bytes >= MAX_EVIDENCE_BYTES:
            self.omissions.add("budget_exceeded")
            return _OMIT
        self.nodes += 1
        if type(shape) is dict:
            if type(value) is not dict:
                self.omissions.add("wrong_type")
                return _OMIT
            if len(value) > 100 or id(value) in self.active:
                self.omissions.add("budget_exceeded")
                return _OMIT
            if any(type(key) is not str or len(key) > 64 for key in value):
                self.omissions.add("unknown_fields")
                return _OMIT
            if set(value) - set(shape):
                self.omissions.add("unknown_fields")
            self.active.add(id(value))
            result: dict[str, Any] = {}
            self.bytes += 2
            for key, child_shape in shape.items():
                if key not in value:
                    continue
                if self.nodes >= 2048 or self.bytes >= MAX_EVIDENCE_BYTES:
                    self.omissions.add("budget_exceeded")
                    break
                self.bytes += len(key) + 4
                child = self.copy(value[key], child_shape, depth + 1)
                if child is not _OMIT:
                    result[key] = child
            self.active.remove(id(value))
            return result
        if type(shape) is list:
            if type(value) is not list:
                self.omissions.add("wrong_type")
                return _OMIT
            if len(value) > 100 or id(value) in self.active:
                self.omissions.add("budget_exceeded")
                return _OMIT
            self.active.add(id(value))
            items = []
            self.bytes += len(value) + 2
            for item in value:
                if self.nodes >= 2048 or self.bytes >= MAX_EVIDENCE_BYTES:
                    self.omissions.add("budget_exceeded")
                    break
                child = self.copy(item, shape[0], depth + 1)
                if child is not _OMIT:
                    items.append(child)
            self.active.remove(id(value))
            return items
        if value is None and shape in {"optional_int", "optional_text"}:
            self.bytes += 4
            return None
        if shape == "bool" and type(value) is bool:
            self.bytes += 5
            return value
        if shape in {"int", "optional_int"} and type(value) is int:
            if not -(2**63) <= value < 2**63:
                self.omissions.add("budget_exceeded")
                return _OMIT
            self.bytes += 21
            return value
        if shape in {"text", "optional_text"} and type(value) is str:
            if len(value) > 4096:
                self.omissions.add("budget_exceeded")
                return _OMIT
            encoded = json.dumps(value, ensure_ascii=True)
            if self.bytes + len(encoded) > MAX_EVIDENCE_BYTES:
                self.omissions.add("budget_exceeded")
                return _OMIT
            self.bytes += len(encoded)
            return value
        self.omissions.add("wrong_type")
        return _OMIT


def capture_proposal_failure(
    error: ProposalError,
    stage: str,
    proposal: Any,
    targets: list[int],
    allowed_evidence: set[str],
) -> None:
    """Attach projected application data only, never transport/provider envelopes."""
    stage = stage if type(stage) is str and stage in _STAGES else "validation"
    error.diagnostic_stage = stage
    projection = _Projection()
    shape = _SHAPES.get(stage)
    candidate = projection.copy(proposal, shape) if shape else _OMIT
    safe_targets = (
        list(targets)
        if type(targets) is list
        and len(targets) <= 100
        and all(type(n) is int and 0 < n < 2**63 for n in targets)
        else []
    )
    safe_evidence = (
        sorted(allowed_evidence)
        if type(allowed_evidence) is set
        and len(allowed_evidence) <= 100
        and all(
            type(s) is str
            and len(s) <= 28
            and re.fullmatch(r"(?:issue|comment|event):[0-9]{1,20}", s)
            for s in allowed_evidence
        )
        else []
    )
    envelope: dict[str, Any] = {
        "version": 1,
        "untrusted": True,
        **proposal_diagnostics(error),
        "targets": safe_targets,
        "available_evidence": safe_evidence,
        "omissions": sorted(projection.omissions),
    }
    if not safe_targets or not safe_evidence:
        envelope["omissions"].append("context_budget_exceeded")
    if candidate is not _OMIT:
        envelope["proposal"] = candidate
    else:
        envelope["omissions"].append("proposal_omitted")
    encoded = json.dumps(envelope, ensure_ascii=True, separators=(",", ":")).encode()
    if len(encoded) > MAX_EVIDENCE_BYTES:
        envelope = {
            "version": 1,
            "untrusted": True,
            **proposal_diagnostics(error),
            "omissions": ["budget_exceeded"],
        }
        encoded = json.dumps(envelope, separators=(",", ":")).encode()
    error.__dict__["failure_evidence"] = encoded


def proposal_failure_evidence(error: ProposalError) -> bytes | None:
    """Revalidate attached evidence before persistence, including mutated metadata."""
    raw = error.__dict__.get("failure_evidence")
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_EVIDENCE_BYTES:
        return None
    try:
        envelope = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        return None
    if (
        type(envelope) is not dict
        or set(envelope)
        - {
            "version",
            "untrusted",
            "error_code",
            "error_stage",
            "targets",
            "available_evidence",
            "omissions",
            "proposal",
        }
        or type(envelope.get("version")) is not int
        or envelope["version"] != 1
        or envelope.get("untrusted") is not True
        or any(
            envelope.get(key) != value
            for key, value in proposal_diagnostics(error).items()
        )
    ):
        return None
    targets = envelope.get("targets", [])
    identifiers = envelope.get("available_evidence", [])
    omissions = envelope.get("omissions")
    if (
        type(targets) is not list
        or len(targets) > 100
        or any(type(n) is not int or not 0 < n < 2**63 for n in targets)
        or type(identifiers) is not list
        or len(identifiers) > 100
        or any(
            type(s) is not str
            or len(s) > 28
            or not re.fullmatch(r"(?:issue|comment|event):[0-9]{1,20}", s)
            for s in identifiers
        )
        or type(omissions) is not list
        or len(omissions) > 5
        or any(
            type(s) is not str
            or s
            not in {
                "wrong_type",
                "unknown_fields",
                "budget_exceeded",
                "context_budget_exceeded",
                "proposal_omitted",
            }
            for s in omissions
        )
    ):
        return None
    if "proposal" in envelope:
        projection = _Projection()
        shape = _SHAPES.get(envelope["error_stage"])
        candidate = projection.copy(envelope["proposal"], shape) if shape else _OMIT
        if candidate is _OMIT or projection.omissions:
            return None
        envelope["proposal"] = candidate
    clean = json.dumps(envelope, ensure_ascii=True, separators=(",", ":")).encode()
    return clean if len(clean) <= MAX_EVIDENCE_BYTES else None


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
    try:
        rendered = render_prose(value, maximum)
    except ProseError:
        raise ProposalError("Invalid bounded rationale or summary") from None
    if rendered != value:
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
    if not isinstance(bundle, dict):
        raise ProposalError("Unknown or missing proposal fields")
    rejections = bundle.get("rejections", [])
    out = _object(
        {key: value for key, value in bundle.items() if key != "rejections"},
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
    for rejection in _list(rejections, policy["limits"]["max_targets"]):
        rejection = _object(rejection, {"issue", "error_code", "stage"})
        number = _number(rejection["issue"])
        if (
            number not in targets
            or number in seen
            or snapshot["mode"] == "group"
            or type(rejection["stage"]) is not str
            or rejection["stage"] not in {"classify", "organize"}
            or type(rejection["error_code"]) is not str
            or rejection["error_code"] not in REJECTION_CODES
        ):
            raise ProposalError("Invalid rejected target")
        seen.add(number)
    if "rejections" in bundle:
        out = {**out, "rejections": rejections}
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


def output_schema(
    mode: str, policy: dict[str, Any], allowed_evidence: set[str] | None = None
) -> dict[str, Any]:
    """Anthropic-compatible schema; local validation owns all unsupported bounds."""
    evidence = _array(
        {
            "type": "string",
            **(
                {"enum": sorted(allowed_evidence)}
                if allowed_evidence is not None
                else {}
            ),
        }
    )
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
