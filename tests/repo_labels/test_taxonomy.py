"""Tests for scripts.repo_labels.taxonomy: the real file loads, and every rule can fail."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.repo_labels import taxonomy
from scripts.repo_labels.taxonomy import TaxonomyError

REAL = json.loads(taxonomy.DEFAULT_PATH.read_text(encoding="utf-8"))


def _write(tmp_path: Path, doc: dict[str, Any]) -> Path:
    path = tmp_path / "label-taxonomy.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_real_file_loads_and_validates() -> None:
    tax = taxonomy.load()
    assert tax.repository == "kentonium3/kg-automation"
    assert tax.priority_labels() == ("P0", "P1", "P2", "P3")
    assert "area/escalation" not in tax.labels
    assert len(tax.digest) == 64


def test_default_path_is_independent_of_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert taxonomy.load().repository == "kentonium3/kg-automation"


def test_live_set_is_complete() -> None:
    tax = taxonomy.load()
    expected_new = {
        "P0", "P1", "P2", "P3",
        "status/needs-triage", "status/needs-decision", "status/blocked",
        "status/deferred", "status/in-progress",
        "spec/brief", "spec/pending", "spec/ready", "wontfix", "duplicate",
    }
    assert expected_new <= set(tax.labels)
    assert len(tax.labels) == 34


def test_retired_mapping_matches_approved_table() -> None:
    tax = taxonomy.load()
    got = {n: (r.to, r.type, r.rename) for n, r in tax.retired.items()}
    expected = {
        "P0-bug": (("P0",), "Bug", False),
        "P0-infra": (("P0",), "Task", False),
        "P1-bug": (("P1",), "Bug", False),
        "P2-bug": (("P2",), "Bug", False),
        "P3-bug": (("P3",), "Bug", False),
        "P1-feature": (("P1",), "Feature", False),
        "P2-feature": (("P2",), "Feature", False),
        "P3 - feature": (("P3",), "Feature", False),
        "P1-infra": (("P1",), "Task", False),
        "P2-infra": (("P2",), "Task", False),
        "P1-debt": (("P1",), "Debt", False),
        "P2-debt": (("P2",), "Debt", False),
        "P3-debt": (("P3",), "Debt", False),
        "P1-rfc": (("P1",), "RFC", False),
        "P2-rfc": (("P2",), "RFC", False),
        "P3-candidate": (("status/needs-triage",), None, False),
        "status:triage": (("status/needs-triage",), None, False),
        "status:blocked": (("status/blocked",), None, True),
        "status:in-progress": (("status/in-progress",), None, True),
        "status:judgment-required": (("status/needs-decision",), None, True),
        "spec: brief": (("spec/brief",), None, True),
        "spec: pending": (("spec/pending",), None, True),
        "spec: ready": (("spec/ready",), None, True),
        "won't fix": (("wontfix",), None, True),
    }
    assert got == expected


def test_rename_pairs_are_exactly_the_seven_one_to_one() -> None:
    assert taxonomy.load().rename_pairs() == [
        ("spec: brief", "spec/brief"),
        ("spec: pending", "spec/pending"),
        ("spec: ready", "spec/ready"),
        ("status:blocked", "status/blocked"),
        ("status:in-progress", "status/in-progress"),
        ("status:judgment-required", "status/needs-decision"),
        ("won't fix", "wontfix"),
    ]


# --- every validation rule has a failing fixture ------------------------------


def _set(doc: dict[str, Any], path: tuple[Any, ...], value: Any) -> None:
    node = doc
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value


def _delete(doc: dict[str, Any], path: tuple[Any, ...]) -> None:
    node = doc
    for key in path[:-1]:
        node = node[key]
    del node[path[-1]]


MUTATIONS: list[tuple[str, Any, str]] = [
    ("unknown axis", lambda d: _set(d, ("labels", "P0", "axis"), "kind"), "axis 'kind'"),
    ("empty description", lambda d: _set(d, ("labels", "P1", "description"), " "), "description must be non-empty"),
    ("long description", lambda d: _set(d, ("labels", "P1", "description"), "x" * 101), "101 chars"),
    ("bad colour", lambda d: _set(d, ("labels", "P2", "color"), "#fff"), "6 hex"),
    ("extra priority", lambda d: _set(d, ("labels", "P4"), {"axis": "priority", "description": "x", "color": "000000"}), "priority axis"),
    ("missing priority", lambda d: _delete(d, ("labels", "P3")), "P3"),
    ("dangling target", lambda d: _set(d, ("retired", "P2-bug", "to"), ["P9"]), "not live labels"),
    ("retired also live", lambda d: _set(d, ("labels", "P2-bug"), {"axis": "area", "description": "x", "color": "000000"}), "also a live label"),
    ("bad type", lambda d: _set(d, ("retired", "P2-bug", "type"), "Infra"), "type 'Infra'"),
    ("rename with two targets", lambda d: _set(d, ("retired", "won't fix", "to"), ["wontfix", "duplicate"]), "exactly one target"),
    ("rename shared target", lambda d: _set(d, ("retired", "status:triage", "rename"), True), "cannot rename in place"),
    ("rename not bool", lambda d: _set(d, ("retired", "P2-bug", "rename"), "no"), "rename must be"),
    ("empty to", lambda d: _set(d, ("retired", "P2-bug", "to"), []), "non-empty list"),
    ("missing field", lambda d: _delete(d, ("historical_paths",)), "historical_paths"),
    ("bad repository", lambda d: _set(d, ("repository",), "kg-automation"), "OWNER/NAME"),
    ("bad globs", lambda d: _set(d, ("guard_exempt_paths",), [""]), "glob"),
]


@pytest.mark.parametrize(("case", "mutate", "message"), MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_each_rule_can_fail(tmp_path: Path, case: str, mutate: Any, message: str) -> None:
    doc = copy.deepcopy(REAL)
    mutate(doc)
    with pytest.raises(TaxonomyError, match=message.replace("(", r"\(")):
        taxonomy.load(_write(tmp_path, doc))


def test_unmutated_copy_passes(tmp_path: Path) -> None:
    taxonomy.load(_write(tmp_path, copy.deepcopy(REAL)))


def test_invalid_json_and_missing_file(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(TaxonomyError, match="not valid JSON"):
        taxonomy.load(bad)
    with pytest.raises(TaxonomyError, match="cannot read"):
        taxonomy.load(tmp_path / "absent.json")


# --- map_labels --------------------------------------------------------------


def test_map_single_priority_kind() -> None:
    added, removed, types = taxonomy.load().map_labels({"P2-bug", "area/tooling"})
    assert (added, removed, types) == ({"P2"}, {"P2-bug"}, {"Bug"})


def test_map_double_priority_implies_both_kinds() -> None:
    added, removed, types = taxonomy.load().map_labels({"P1-feature", "P2-bug"})
    assert added == {"P1", "P2"}
    assert removed == {"P1-feature", "P2-bug"}
    assert types == {"Feature", "Bug"}


def test_map_two_triage_sources_give_one_target() -> None:
    added, removed, types = taxonomy.load().map_labels({"P3-candidate", "status:triage"})
    assert added == {"status/needs-triage"}
    assert removed == {"P3-candidate", "status:triage"}
    assert types == set()


def test_map_leaves_unrelated_labels_alone() -> None:
    assert taxonomy.load().map_labels({"area/docs", "duplicate", "P1"}) == (set(), set(), set())


def test_map_does_not_re_add_present_target() -> None:
    added, removed, _ = taxonomy.load().map_labels({"P2-bug", "P2"})
    assert added == set() and removed == {"P2-bug"}


# --- path globs --------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "historical"),
    [
        ("kitty-specs/foo/spec.md", True),
        ("docs/diagnostics/a/b/c.md", True),
        ("docs/design/coherence/decisions.jsonl", True),
        ("docs/design/coherence/other.jsonl", False),
        ("scripts/openclaw/agents/tests/fixtures/capture-AGENTS-pre-1143.txt", True),
        ("scripts/openclaw/agents/tests/fixtures/sub/x-pre-1143.txt", False),
        ("CLAUDE.md", False),
        ("docs/runbooks/label-taxonomy.md", False),
    ],
)
def test_is_historical(path: str, historical: bool) -> None:
    assert taxonomy.load().is_historical(path) is historical


def test_is_guard_exempt_accepts_relative_and_absolute() -> None:
    tax = taxonomy.load()
    assert tax.is_guard_exempt("scripts/repo_labels/migrate.py")
    assert tax.is_guard_exempt(taxonomy.DEFAULT_PATH)
    assert tax.is_guard_exempt("./tests/repo_labels/test_taxonomy.py")
    assert not tax.is_guard_exempt("scripts/escalation/hard_fail.py")
