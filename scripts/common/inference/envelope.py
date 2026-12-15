"""Decision envelope: build the provider schema and validate replies in two steps.

Error codes are fixed strings. Validator messages are never surfaced because
they can quote reply content (R12 #7).
"""

from __future__ import annotations

import copy
import json
import math
import re
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from scripts.common.inference.outcomes import (
    UNDECIDED_REASONS,
    ConfigError,
    Decided,
    Undecided,
)

ENVELOPE_SCHEMA: dict[str, Any] = {
    "oneOf": [
        {
            "type": "object",
            "required": ["outcome", "decision"],
            "additionalProperties": False,
            "properties": {"outcome": {"const": "decided"}, "decision": {}},
        },
        {
            "type": "object",
            "required": ["outcome", "reason"],
            "additionalProperties": False,
            "properties": {
                "outcome": {"const": "undecided"},
                "reason": {"enum": list(UNDECIDED_REASONS)},
            },
        },
    ]
}

_ENVELOPE_VALIDATOR = Draft202012Validator(ENVELOPE_SCHEMA)


class ReplyInvalid(Exception):
    """A reply failed validation. `code` is one of a fixed set; nothing else is kept."""

    CODES = (
        "envelope_invalid",
        "decision_invalid",
        "extraction_invalid",
        "not_json",
        "non_finite_number",
    )

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


_UNSUPPORTED_KEYS = frozenset(
    {"$id", "$anchor", "$dynamicRef", "$dynamicAnchor", "$recursiveRef", "$recursiveAnchor"}
)
_SUPPORTED_REF_RE = re.compile(r"^#/\$defs/([A-Za-z0-9_-]+)\Z")


def _unsupported_reference(node: Any, defs: Any) -> bool:
    """True when `node` uses a reference form the hoisted wrapper cannot keep intact."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in _UNSUPPORTED_KEYS:
                return True
            if key == "$ref":
                match = _SUPPORTED_REF_RE.match(value) if isinstance(value, str) else None
                if match is None or not isinstance(defs, dict) or match.group(1) not in defs:
                    return True
            if _unsupported_reference(value, defs):
                return True
    elif isinstance(node, list):
        return any(_unsupported_reference(item, defs) for item in node)
    return False


MAX_SCHEMA_BYTES = 32 * 1024


def schema_json_bytes(schema: Any) -> int:
    """Serialized size of a schema as sent on the wire; ConfigError when it cannot be measured."""
    size = -1
    try:
        size = len(json.dumps(schema, allow_nan=False).encode("utf-8"))
    except (TypeError, ValueError, RecursionError):
        size = -1
    if size < 0:
        raise ConfigError("caller schema is not a valid JSON Schema")
    return size


def check_caller_schema(caller_schema: Any) -> None:
    """Raise ConfigError when the caller's schema is unusable. Fixed messages only.

    Rejects invalid schemas and reference forms the decision wrapper cannot
    preserve: `$id`, `$anchor`, `$dynamicRef` and friends, and any `$ref` that
    is not `#/$defs/<name>` naming an existing root `$defs` entry.
    """
    # Exceptions are caught into a flag and raised outside the handler so no
    # content-bearing __context__ or __cause__ is attached.
    invalid = False
    try:
        Draft202012Validator.check_schema(caller_schema)
    except SchemaError:
        invalid = True
    if invalid or not isinstance(caller_schema, dict):
        raise ConfigError("caller schema is not a valid JSON Schema")
    if schema_json_bytes(caller_schema) > MAX_SCHEMA_BYTES:
        raise ConfigError("schema_too_large")
    if _unsupported_reference(caller_schema, caller_schema.get("$defs")):
        raise ConfigError("unsupported_schema_reference")


def provider_schema(kind: str, caller_schema: dict[str, Any]) -> dict[str, Any]:
    """Schema the adapters send to the model.

    For `decision`, a flat object with no `oneOf` (native structured output
    supports only a subset: no `oneOf`, `additionalProperties: false` on every
    object). Every property is listed in `required`, and `decision` and
    `reason` are nullable through `anyOf` with `{"type": "null"}`, which the
    claude-api skill's structured-output notes list as supported. The caller's
    schema sits under `decision` and the model sees its structure.
    The caller's root `$defs` are hoisted to the wrapper root so `#/$defs/...`
    references keep resolving; check_caller_schema has already rejected every
    other reference form. For `extraction`, the caller schema unchanged.

    The seam's own validation stays strict: see `normalize_provider_reply`,
    which maps this flat shape onto the strict envelope.
    """
    check_caller_schema(caller_schema)
    if kind == "extraction":
        return caller_schema
    inner = copy.deepcopy(caller_schema)
    inner.pop("$schema", None)
    hoisted = {"$defs": inner.pop("$defs")} if "$defs" in inner else {}
    return {
        "type": "object",
        "properties": {
            "outcome": {"enum": ["decided", "undecided"]},
            "decision": {"anyOf": [inner, {"type": "null"}]},
            "reason": {"anyOf": [{"enum": list(UNDECIDED_REASONS)}, {"type": "null"}]},
        },
        "required": ["outcome", "decision", "reason"],
        "additionalProperties": False,
        **hoisted,
    }


class _NonFinite(Exception):
    pass


def _reject_constant(_name: str) -> Any:
    raise _NonFinite


def _has_non_finite(node: Any) -> bool:
    """Iterative walk (no recursion limit) for NaN or infinite floats."""
    stack = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, float):
            if not math.isfinite(cur):
                return True
        elif isinstance(cur, dict):
            stack.extend(cur.values())
        elif isinstance(cur, (list, tuple)):
            stack.extend(cur)
    return False


def _parse(reply: Any) -> Any:
    if not isinstance(reply, (str, bytes, bytearray)):
        return reply
    # json errors quote the document (`.doc`); record the failure and raise
    # outside the handler so the exception chain carries nothing.
    failure = ""
    try:
        return json.loads(reply, parse_constant=_reject_constant)
    except _NonFinite:
        failure = "non_finite_number"
    except (ValueError, RecursionError):
        failure = "not_json"
    raise ReplyInvalid(failure)


def normalize_provider_reply(parsed: Any) -> Any:
    """Map the flat provider shape onto the strict envelope.

    Drops only a null-valued key that does not belong to the stated outcome:
    `reason` when `outcome` is `decided`, `decision` when it is `undecided`.
    Anything else is left for the strict envelope check to reject.
    """
    if not isinstance(parsed, dict):
        return parsed
    outcome = parsed.get("outcome")
    out = dict(parsed)
    if outcome == "decided" and out.get("reason", 0) is None:
        del out["reason"]
    elif outcome == "undecided" and out.get("decision", 0) is None:
        del out["decision"]
    return out


def validate_reply(
    kind: str, caller_schema: dict[str, Any], reply: Any
) -> Decided | Undecided:
    """Validate a model reply. Raises ReplyInvalid(code) on any failure."""
    check_caller_schema(caller_schema)
    parsed = _parse(reply)
    if _has_non_finite(parsed):
        raise ReplyInvalid("non_finite_number")
    if kind == "extraction":
        if not Draft202012Validator(caller_schema).is_valid(parsed):
            raise ReplyInvalid("extraction_invalid")
        return Decided(parsed)
    parsed = normalize_provider_reply(parsed)
    if not _ENVELOPE_VALIDATOR.is_valid(parsed):
        raise ReplyInvalid("envelope_invalid")
    if parsed["outcome"] == "undecided":
        return Undecided(reason=parsed["reason"])
    # Step 2: the decision alone, so the caller's refs resolve at its own root.
    if not Draft202012Validator(caller_schema).is_valid(parsed["decision"]):
        raise ReplyInvalid("decision_invalid")
    return Decided(parsed["decision"])
