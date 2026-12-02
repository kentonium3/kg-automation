"""Trusted classification definitions and conservative mode-specific budgets."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from scripts.issue_queue import policy as rules
from scripts.issue_queue.snapshot import canonical_hash
from tests.issue_queue.test_inference import policy


@pytest.fixture
def legacy_priority_policy() -> dict[str, Any]:
    original = policy()
    priorities = {
        "P0-bug": "Critical / blocking active work",
        "P1-bug": "Confirmed bug, fix in current cycle",
        "P1-feature": "Approved, next cycle",
        "P2-bug": "Known bug, backlog",
        "P1-rfc": "RFC under active review",
        "P2-feature": "Approved, future backlog",
        "P3-candidate": "Proposed, not yet approved",
        "P1-infra": "Infra work, current cycle",
        "P2-infra": "Infra work, backlog",
        "P2-rfc": "RFC parked for future consideration",
        "P1-debt": "Tech debt, current cycle",
        "P2-debt": "Tech debt, backlog",
        "P0-infra": "Critical infra, blocking active work",
        "P3-bug": "Low-priority bug, future backlog",
        "P3-debt": "Tech debt, deferred indefinitely",
        "P3 - feature": "Approved, future backlog, low priority",
    }
    original["labels"].update(priorities)
    original["priority_labels"] = priorities
    return original


@pytest.mark.parametrize("additional", [0, 4], ids=["existing-sixteen", "twenty"])
def test_complete_priority_catalog_is_preserved(
    legacy_priority_policy: dict[str, Any], additional: int
) -> None:
    original = legacy_priority_policy
    extras = {f"priority-extra-{i}": "Additional priority" for i in range(additional)}
    original["labels"].update(extras)
    original["priority_labels"].update(extras)
    before = copy.deepcopy(original)
    assert len(original["priority_labels"]) == 16 + additional

    normalized = rules.validate_policy(original)

    assert normalized == before
    assert original == before


@pytest.mark.parametrize("invalid", ["twenty-one", "empty-description"])
def test_invalid_priority_catalog_still_refused(
    legacy_priority_policy: dict[str, Any], invalid: str
) -> None:
    original = legacy_priority_policy
    assert rules.validate_policy(original) == original
    if invalid == "twenty-one":
        extras = {f"priority-extra-{i}": "Additional priority" for i in range(5)}
        original["labels"].update(extras)
        original["priority_labels"].update(extras)
        assert len(original["priority_labels"]) == 21
    else:
        original["priority_labels"]["P0-bug"] = ""

    with pytest.raises(rules.PolicyError):
        rules.validate_policy(original)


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
