"""Strict, executable-free repository enrollment policy (JSON schema version 1)."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z")
POLICY_PATH = ".github/issue-queue.json"
LIMITS: dict[str, tuple[int, int]] = {
    "max_targets": (1, 20),
    "max_open": (1, 200),
    "max_comments": (1, 100),
    "max_events": (1, 100),
    "max_input_chars": (1000, 150000),
    "max_output_tokens": (256, 8192),
    "max_calls": (1, 40),
    "max_groups": (1, 1),
    "min_group_size": (3, 100),
}


class PolicyError(ValueError):
    """Policy cannot grant safe bounded authority."""


def valid_repository(value: object) -> bool:
    """Return whether a value is a plain owner/repository identity."""
    return (
        isinstance(value, str)
        and bool(REPOSITORY.fullmatch(value))
        and value.split("/")[1] not in {".", ".."}
    )


def _text(value: Any, name: str, maximum: int = 100) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > maximum
        or any(ord(c) < 32 for c in value)
    ):
        raise PolicyError(f"Invalid {name}")
    return value


def _names(value: Any, name: str) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= 100:
        raise PolicyError(f"Invalid {name}")
    result = [_text(x, name) for x in value]
    if len(result) != len(set(result)):
        raise PolicyError(f"Duplicate {name}")
    return result


def validate_policy(value: dict[str, Any]) -> dict[str, Any]:
    """Validate plain-data policy, returning a defensive normalized copy.

    ``enabled`` defaults to False; optional ``type_definitions`` supplies trusted
    meanings for exactly the configured native types. No hooks,
    templates, endpoints, references or other executable extensions are accepted.
    """
    fields = {
        "version",
        "repository",
        "enabled",
        "types",
        "type_definitions",
        "labels",
        "classifier_labels",
        "priority_labels",
        "triage_label",
        "hold_label",
        "bot_login",
        "model",
        "limits",
    }
    if (
        not isinstance(value, dict)
        or set(value) - fields
        or (fields - {"enabled", "type_definitions"}) - set(value)
    ):
        raise PolicyError("Unknown or missing policy fields")
    result = copy.deepcopy(value)
    if (
        type(result["version"]) is not int
        or result["version"] != 1
        or not valid_repository(result["repository"])
    ):
        raise PolicyError("Invalid policy version or repository")
    if "enabled" not in result:
        result["enabled"] = False
    if type(result["enabled"]) is not bool:
        raise PolicyError("Invalid enabled flag")
    result["types"] = _names(result["types"], "types")
    if "type_definitions" in result:
        definitions = result["type_definitions"]
        if (
            not isinstance(definitions, dict)
            or not 1 <= len(definitions) <= 100
            or set(definitions) != set(result["types"])
        ):
            raise PolicyError("Type definitions must exactly cover configured types")
        for definition in definitions.values():
            _text(definition, "type definition", 1000)
            if any(127 <= ord(character) <= 159 for character in definition):
                raise PolicyError("Invalid type definition")
    classifier = result["classifier_labels"]
    if classifier == []:
        result["classifier_labels"] = []
    else:
        result["classifier_labels"] = _names(classifier, "classifier labels")
    for field in ("labels", "priority_labels"):
        mapping = result[field]
        if not isinstance(mapping, dict) or not 1 <= len(mapping) <= 200:
            raise PolicyError(f"Invalid {field}")
        for name, description in mapping.items():
            _text(name, "label")
            _text(description, "label description", 1000)
    if len(result["priority_labels"]) > 20:
        raise PolicyError("Too many priority labels")
    for field in ("triage_label", "hold_label", "bot_login", "model"):
        _text(result[field], field)
    bot = result["bot_login"]
    if not re.fullmatch(r"[A-Za-z0-9-]+\[bot\]", bot):
        raise PolicyError("Bot identity must be a GitHub bot account")
    sets = [
        set(result["classifier_labels"]),
        set(result["priority_labels"]),
        {result["triage_label"]},
        {result["hold_label"]},
    ]
    if any(a & b for i, a in enumerate(sets) for b in sets[i + 1 :]):
        raise PolicyError("Managed label sets overlap")
    if not set.union(*sets) <= set(result["labels"]):
        raise PolicyError("Managed labels missing from catalog")
    limits = result["limits"]
    if not isinstance(limits, dict) or set(limits) != set(LIMITS):
        raise PolicyError("Unknown or missing limit fields")
    for name, (low, high) in LIMITS.items():
        if type(limits[name]) is not int or not low <= limits[name] <= high:
            raise PolicyError(f"Invalid limit {name}")
    if limits["max_targets"] > limits["max_open"]:
        raise PolicyError("Target budget exceeds candidate budget")
    return result


def effective_target_limit(policy: dict[str, Any], mode: str) -> int:
    """Return the conservative target cap for an already validated policy.

    Classification may need both classifier and organizer calls for every target;
    explicit grouping uses one call for the whole group. This does not grant work
    eligibility or alter configured global ceilings.
    """
    if mode == "group":
        return int(policy["limits"]["max_targets"])
    if mode not in {"event", "catchup", "preview", "apply"}:
        raise PolicyError("Unknown queue mode")
    return min(
        int(policy["limits"]["max_targets"]), int(policy["limits"]["max_calls"]) // 2
    )


def load_policy(path: str | Path) -> dict[str, Any]:
    """Load a bounded local JSON policy; caller establishes trusted provenance."""
    try:
        raw = Path(path).read_bytes()
        if len(raw) > 65536:
            raise PolicyError("Policy exceeds size budget")
        value = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise PolicyError("Cannot read policy JSON") from None
    return validate_policy(value)
