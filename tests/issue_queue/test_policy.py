"""Trusted classification definitions and conservative mode-specific budgets."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from scripts.issue_queue import policy as rules
from scripts.issue_queue.snapshot import canonical_hash
from tests.issue_queue.test_inference import policy


def test_optional_definitions_preserve_legacy_policy_and_hash_when_absent() -> None:
    original = policy()
    normalized = rules.validate_policy(original)
    assert normalized == original and "type_definitions" not in normalized
    assert canonical_hash(normalized) == canonical_hash(original)


def test_explicit_definitions_are_exact_and_defensively_copied() -> None:
    original = policy()
    definitions = {name: f"Trusted meaning of {name}." for name in original["types"]}
    original["type_definitions"] = definitions
    normalized = rules.validate_policy(original)
    assert normalized["type_definitions"] == definitions
    normalized["type_definitions"]["Bug"] = "Changed only in result"
    assert definitions["Bug"] == "Trusted meaning of Bug."


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        {},
        {"Bug": "Meaning"},
        {
            "Bug": "Meaning",
            "Feature": "Meaning",
            "Task": "Meaning",
            "Unknown": "Meaning",
        },
        {"Bug": "", "Feature": "Meaning", "Task": "Meaning"},
        {"Bug": " \t", "Feature": "Meaning", "Task": "Meaning"},
        {"Bug": "x" * 1001, "Feature": "Meaning", "Task": "Meaning"},
        {"Bug": "line\nbreak", "Feature": "Meaning", "Task": "Meaning"},
        {"Bug": 1, "Feature": "Meaning", "Task": "Meaning"},
        {str(i): "Meaning" for i in range(101)},
    ],
)
def test_invalid_definition_maps_are_rejected(value: Any) -> None:
    original = policy()
    original["type_definitions"] = value
    with pytest.raises(rules.PolicyError):
        rules.validate_policy(original)


@pytest.mark.parametrize(
    ("targets", "calls", "classification", "group"),
    [(3, 4, 2, 3), (3, 5, 2, 3), (2, 8, 2, 2), (3, 1, 0, 3)],
)
def test_effective_target_budget_preserves_group_capacity(
    targets: int, calls: int, classification: int, group: int
) -> None:
    original = policy()
    original["limits"].update(max_targets=targets, max_calls=calls)
    before = copy.deepcopy(original)
    for mode in ("event", "catchup", "preview", "apply"):
        assert rules.effective_target_limit(original, mode) == classification
    assert rules.effective_target_limit(original, "group") == group
    assert original == before


def test_unknown_budget_mode_is_rejected() -> None:
    with pytest.raises(rules.PolicyError):
        rules.effective_target_limit(policy(), "unexpected")
