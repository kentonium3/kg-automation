"""`.github/issue-queue.json` agrees with label-taxonomy.json (FR-010, plan ruling 1).

The issue-queue runtime reads only its own config, so the catalog keeps a copy
of the live label set; these checks keep the copy honest.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from scripts.issue_queue.policy import validate_policy
from scripts.repo_labels import taxonomy
from tests.repo_labels.test_retired_label_guard import (
    build_pattern,
    retired_tokens,
    scan_text,
)

CONFIG_PATH = taxonomy.REPO_ROOT / ".github" / "issue-queue.json"


@pytest.fixture(scope="module")
def tax() -> taxonomy.Taxonomy:
    return taxonomy.load()


@pytest.fixture(scope="module")
def config() -> dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_config_validates(config: dict[str, Any]) -> None:
    validate_policy(config)


def test_labels_equal_taxonomy_live_set(tax: taxonomy.Taxonomy, config: dict[str, Any]) -> None:
    assert set(config["labels"]) == set(tax.labels)
    for name, description in config["labels"].items():
        assert description == tax.labels[name].description, name


def test_priority_labels_are_taxonomy_priority_axis(
    tax: taxonomy.Taxonomy, config: dict[str, Any]
) -> None:
    assert tuple(config["priority_labels"]) == tax.priority_labels()
    for name, description in config["priority_labels"].items():
        assert description == tax.labels[name].description


def test_triage_and_hold_are_live_status_labels(
    tax: taxonomy.Taxonomy, config: dict[str, Any]
) -> None:
    assert config["triage_label"] == "status/needs-triage"
    assert config["hold_label"] == "status/blocked"
    for key in ("triage_label", "hold_label"):
        assert tax.labels[config[key]].axis == "status"


def test_classifier_labels_are_live(tax: taxonomy.Taxonomy, config: dict[str, Any]) -> None:
    assert set(config["classifier_labels"]) <= set(tax.labels)


def test_types_are_native_and_include_task(config: dict[str, Any]) -> None:
    assert set(config["types"]) <= taxonomy.ISSUE_TYPES
    assert "Task" in config["types"]
    assert set(config["type_definitions"]) == set(config["types"])


def test_no_retired_name_anywhere_in_config(tax: taxonomy.Taxonomy) -> None:
    pattern = build_pattern(retired_tokens(tax))
    assert scan_text(CONFIG_PATH.read_text(encoding="utf-8"), pattern) == []
