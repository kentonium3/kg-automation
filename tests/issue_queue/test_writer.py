"""Writer contracts through a stateful recording GitHub REST transport."""

from __future__ import annotations

import base64
import copy
import json
import urllib.parse
from typing import Any

import pytest

from scripts.issue_queue.github import GitHub
from scripts.issue_queue.snapshot import (
    RECEIPT_PREFIX,
    collect,
    owned_receipt,
    read_issue,
)
from scripts.issue_queue.writer import (
    WriterError,
    apply,
    eligible_snapshot,
    needs_apply,
)


@pytest.fixture(autouse=True)
def local_writer_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Direct transport fixtures explicitly run locally, including on Actions CI."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)


def hosted_writer(
    monkeypatch: pytest.MonkeyPatch, run: int, attempt: int = 1
) -> dict[str, Any]:
    context = {
        "repository": "example/project",
        "workflow_repository": "kentonium3/kg-automation",
        "workflow_revision": "b" * 40,
        "run_id": run,
        "run_attempt": attempt,
    }
    for key, value in {
        "GITHUB_ACTIONS": "true",
        "GITHUB_REPOSITORY": context["repository"],
        "GITHUB_RUN_ID": str(run),
        "GITHUB_RUN_ATTEMPT": str(attempt),
        "ISSUE_QUEUE_RUNTIME_SHA": context["workflow_revision"],
        "ISSUE_QUEUE_WORKFLOW_REPOSITORY": context["workflow_repository"],
    }.items():
        monkeypatch.setenv(key, str(value))
    return context


def policy() -> dict[str, Any]:
    return {
        "version": 1,
        "repository": "example/project",
        "enabled": True,
        "types": ["Bug", "Feature", "Task"],
        "labels": {
            "area/ui": "Interface",
            "bug": "Legacy type alias",
            "P1": "Blocking",
            "P2": "Workaround",
            "needs-triage": "Unclassified",
            "queue/hold": "Manual",
            "unrelated": "Preserve",
            "epic": "Tracking",
        },
        "classifier_labels": ["area/ui", "bug", "epic"],
        "priority_labels": {"P1": "Blocking", "P2": "Workaround"},
        "triage_label": "needs-triage",
        "hold_label": "queue/hold",
        "bot_login": "github-actions[bot]",
        "model": "claude-haiku-5-5",
        "limits": {
            "max_targets": 5,
            "max_open": 20,
            "max_comments": 100,
            "max_events": 100,
            "max_input_chars": 150000,
            "max_output_tokens": 4096,
            "max_calls": 10,
            "max_groups": 1,
            "min_group_size": 3,
        },
    }


class API:
    """Observed API shapes, neutral issue content and preserved external state."""

    def __init__(self, count: int = 1) -> None:
        self.policy = policy()
        self.issues: dict[int, dict[str, Any]] = {}
        self.comments: dict[int, list[dict[str, Any]]] = {}
        self.events: dict[int, list[dict[str, Any]]] = {}
        self.parents: dict[int, int] = {}
        self.writes: list[tuple[str, str, Any]] = []
        self.next_comment = 100
        self.next_event = 1000
        self.permission = "admin"
        self.ignore_type = False
        self.fail: tuple[str, str] | None = None
        self.fail_after = False
        self.fail_completed_receipt = False
        for number in range(1, count + 1):
            self.add_issue(number)

    def add_issue(
        self,
        number: int,
        *,
        body: str = "Save control is absent; keyboard shortcut works.",
        author: str = "reporter",
        actor_type: str = "User",
    ) -> None:
        self.issues[number] = {
            "number": number,
            "id": number + 1000,
            "node_id": f"I_{number}",
            "repository_url": "https://api.github.com/repos/example/project",
            "state": "open",
            "title": f"Save report {number}",
            "body": body,
            "labels": [
                {"name": "needs-triage"},
                {"name": "unrelated"},
                {"name": "bug"},
            ],
            "type": None,
            "user": {"login": author, "type": actor_type},
            "created_at": "2026-11-30T00:00:00Z",
            "updated_at": "2026-11-30T00:00:00Z",
        }
        self.comments[number] = []
        self.events[number] = []

    def label(
        self,
        number: int,
        name: str,
        *,
        actor: str = "github-actions[bot]",
        remove: bool = False,
    ) -> None:
        labels = {x["name"] for x in self.issues[number]["labels"]}
        if remove:
            labels.discard(name)
        else:
            labels.add(name)
        self.issues[number]["labels"] = [{"name": x} for x in sorted(labels)]
        self.next_event += 1
        self.events[number].append(
            {
                "id": self.next_event,
                "event": "unlabeled" if remove else "labeled",
                "actor": {
                    "login": actor,
                    "type": "Bot" if actor.endswith("[bot]") else "User",
                },
                "label": {"name": name},
                "created_at": "2026-11-30T12:00:00Z",
            }
        )

    def __call__(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        payload: bytes | None,
        timeout: float,
    ) -> tuple[int, dict[str, str], bytes]:
        path = urllib.parse.urlsplit(url).path.removeprefix("/repos/example/project")
        data: Any = json.loads(payload) if payload else None
        matched = self.fail == (method, path)
        if method != "GET":
            self.writes.append((method, path, copy.deepcopy(data)))
        if matched and not self.fail_after:
            self.fail = None
            raise RuntimeError("PRIVATE transport failure")
        status = 200
        result: Any = None
        if path == "":
            result = {"default_branch": "main"}
        elif path == "/commits/main":
            result = {"sha": "a" * 40}
        elif path == "/contents/.github/issue-queue.json":
            result = {
                "encoding": "base64",
                "type": "file",
                "content": base64.b64encode(json.dumps(self.policy).encode()).decode(),
            }
        elif path == "/labels":
            result = [{"name": n} for n in self.policy["labels"]]
        elif path == "/issue-types":
            result = [{"name": n} for n in self.policy["types"]]
        elif path.startswith("/collaborators/"):
            result = {"permission": self.permission}
        elif path == "/issues" and method == "GET":
            state = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get(
                "state", ["open"]
            )[0]
            result = [x for x in self.issues.values() if x["state"] == state]
        elif path == "/issues" and method == "POST":
            number = max(self.issues) + 1
            self.add_issue(
                number,
                body=data["body"],
                author="github-actions[bot]",
                actor_type="Bot",
            )
            self.issues[number].update(
                {
                    "title": data["title"],
                    "labels": [{"name": n} for n in data.get("labels", [])],
                    "type": {"name": data["type"]} if data.get("type") else None,
                }
            )
            result = self.issues[number]
        elif path.startswith("/issues/comments/"):
            comment_id = int(path.rsplit("/", 1)[1])
            comment = next(
                (
                    c
                    for rows in self.comments.values()
                    for c in rows
                    if c["id"] == comment_id
                ),
                None,
            )
            if comment is None:
                status = 404
            else:
                if method == "PATCH":
                    if (
                        self.fail_completed_receipt
                        and '"status":"completed"' in data["body"]
                    ):
                        self.fail_completed_receipt = False
                        raise RuntimeError("PRIVATE receipt failure")
                    comment["body"] = data["body"]
                result = comment
        else:
            parts = path.strip("/").split("/")
            if (
                len(parts) < 2
                or parts[0] != "issues"
                or not parts[1].isdigit()
                or int(parts[1]) not in self.issues
            ):
                status = 404
            else:
                number = int(parts[1])
                tail = "/".join(parts[2:])
                if not tail:
                    if method == "PATCH" and "type" in data and not self.ignore_type:
                        self.issues[number]["type"] = {"name": data["type"]}
                    result = self.issues[number]
                elif tail == "comments":
                    if method == "POST":
                        self.next_comment += 1
                        comment = {
                            "id": self.next_comment,
                            "body": data["body"],
                            "user": {"login": "github-actions[bot]", "type": "Bot"},
                            "created_at": "2026-11-30T12:00:00Z",
                            "updated_at": "2026-11-30T12:00:00Z",
                        }
                        self.comments[number].append(comment)
                        result = comment
                    else:
                        result = self.comments[number]
                elif tail == "events":
                    result = self.events[number]
                elif tail == "parent":
                    parent = self.parents.get(number)
                    result, status = (
                        (self.issues[parent], 200) if parent else (None, 404)
                    )
                elif tail == "sub_issues":
                    if method == "POST":
                        child = next(
                            n
                            for n, x in self.issues.items()
                            if x["id"] == data["sub_issue_id"]
                        )
                        if child in self.parents:
                            status = 422
                        else:
                            assert data["replace_parent"] is False
                            self.parents[child] = number
                            result = self.issues[child]
                    else:
                        result = [
                            self.issues[n]
                            for n, p in self.parents.items()
                            if p == number
                        ]
                elif tail == "labels" and method == "POST":
                    for label in data["labels"]:
                        self.label(number, label)
                    result = self.issues[number]["labels"]
                elif tail.startswith("labels/") and method == "DELETE":
                    self.label(number, urllib.parse.unquote(tail[7:]), remove=True)
                    result = self.issues[number]["labels"]
                else:
                    status = 404
        if matched and self.fail_after:
            self.fail = None
            raise RuntimeError("PRIVATE unknown response")
        return status, {}, json.dumps(result).encode()

    def github(self) -> GitHub:
        return GitHub("fake-token", "example/project", request=self)

    def snapshot(self, mode: str = "event", number: int | None = 1) -> dict[str, Any]:
        return collect(self.github(), self.policy, mode, number)


def bundle(
    s: dict[str, Any],
    *,
    priority: str | None = "P2",
    duplicates: list[dict[str, Any]] | None = None,
    groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "version": 1,
        "repository": s["repository"],
        "policy_hash": s["policy_hash"],
        "mode": s["mode"],
        "decisions": [
            {
                "issue": x["number"],
                "classifier": {
                    "abstain": False,
                    "type": "Bug",
                    "labels": ["area/ui"],
                    "rationale": "Expected control is absent.",
                    "evidence": [f"issue:{x['number']}"],
                },
                "organizer": {
                    "abstain": False,
                    "priority": priority,
                    "duplicates": duplicates or [],
                    "rationale": "Keyboard workaround is available.",
                    "evidence": [f"issue:{x['number']}"],
                },
            }
            for x in s["targets"]
        ]
        if s["mode"] != "group"
        else [],
        "groups": groups or [],
        "usage": {
            "calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "input_characters": 0,
            "per_call": [],
            "unknown_calls": 0,
        },
        "grouping": {
            "status": "analyzed" if s["mode"] == "group" else "not_requested",
            "checked_at": s["generated_at"],
        },
    }


def receipt(api: API, number: int = 1, kind: str = "issue") -> dict[str, Any]:
    for comment in api.snapshot("event", number)["targets"][0]["comments"]:
        value = owned_receipt(comment, api.policy["bot_login"])
        if value and value.get("kind") == kind:
            return value
    raise AssertionError("No receipt")


def test_historical_authenticated_receipt_keeps_writer_only_www_compatibility() -> None:
    api = API()
    s = api.snapshot()
    apply(api.github(), api.policy, s, bundle(s))
    old = receipt(api)
    old["classification_rationale"] = "www.example.com"
    old["organization_rationale"] = "www.example.com"
    api.comments[1][0]["body"] = RECEIPT_PREFIX + json.dumps(old) + "\n-->"
    fresh = api.snapshot()
    assert receipt(api)["classification_rationale"] == "www.example.com"
    assert eligible_snapshot(fresh, api.policy)["targets"] == []


def migrated_receipt_api(old_priority: str = "legacy-priority-a") -> API:
    """Produce real completed bot history, then migrate its managed taxonomy."""
    api = API()
    api.policy["labels"][old_priority] = api.policy["labels"].pop("P2")
    api.policy["priority_labels"][old_priority] = api.policy["priority_labels"].pop("P2")
    api.policy["labels"]["legacy-triage"] = api.policy["labels"].pop("needs-triage")
    api.policy["triage_label"] = "legacy-triage"
    api.label(1, "needs-triage", remove=True)
    api.label(1, "legacy-triage")
    s = api.snapshot()
    apply(api.github(), api.policy, s, bundle(s, priority=old_priority))
    api.policy["labels"]["P2"] = api.policy["labels"].pop(old_priority)
    api.policy["priority_labels"]["P2"] = api.policy["priority_labels"].pop(old_priority)
    api.policy["labels"]["status/needs-triage"] = api.policy["labels"].pop("legacy-triage")
    api.policy["triage_label"] = "status/needs-triage"
    api.label(1, old_priority, actor="maintainer", remove=True)
    api.label(1, "P2", actor="maintainer")
    api.writes.clear()
    return api


@pytest.mark.parametrize("old_priority", ["legacy-priority-a", "legacy-priority-b"])
def test_completed_receipts_survive_priority_and_triage_migration_without_authority(
    old_priority: str,
) -> None:
    api = migrated_receipt_api(old_priority)
    old = receipt(api)
    assert old["priority_value"] == old_priority
    assert old["operations"][-1]["value"] == "legacy-triage"
    s = api.snapshot()
    eligible = eligible_snapshot(s, api.policy)
    assert len(eligible["targets"]) == 1 and needs_apply(s, api.policy)
    # A fresh proposal is required; history neither suppresses classification
    # nor grants the bot permission to replace the migrated human priority.
    api.label(1, "status/needs-triage", actor="maintainer")
    s = api.snapshot()
    result = apply(api.github(), api.policy, s, bundle(s, priority="P1"))
    assert result["changed"] == 1
    labels = {x["name"] for x in api.issues[1]["labels"]}
    assert "P2" in labels and "P1" not in labels
    assert "status/needs-triage" not in labels
    new = receipt(api)
    assert new["priority_owned"] is False
    assert new["policy_hash"] == s["policy_hash"]
    assert all(op["value"] != old_priority for op in new["operations"])


@pytest.mark.parametrize("status", ["pending", "reconciliation_needed"])
def test_pending_receipt_does_not_receive_historical_taxonomy_exception(status: str) -> None:
    api = migrated_receipt_api()
    old = receipt(api)
    old["status"] = status
    api.comments[1][0]["body"] = RECEIPT_PREFIX + json.dumps(old) + "\n-->"
    with pytest.raises(WriterError, match="receipt"):
        eligible_snapshot(api.snapshot(), api.policy)
    assert not api.writes


@pytest.mark.parametrize("broken", ["operation_hash", "operation_kind", "operation_stage", "priority_value", "completion", "provenance"])
def test_historical_completed_receipt_still_requires_valid_shape_and_authorship(
    broken: str,
) -> None:
    from scripts.issue_queue.writer import _operation

    api = migrated_receipt_api()
    old = receipt(api)
    if broken == "operation_hash":
        old["operations"][0]["id"] = "0" * 64
    elif broken == "operation_kind":
        old["operations"][0] = _operation("close", "Bug", "classify")
        old["completed"][0] = old["operations"][0]["id"]
    elif broken == "operation_stage":
        old["operations"][0] = _operation("type", "Bug", "triage")
        old["completed"][0] = old["operations"][0]["id"]
    elif broken == "priority_value":
        old["priority_value"] = "x" * 101
    elif broken == "completion":
        old["completed"] = []
    else:
        old["provenance"] = {"origin": {}, "resumptions": []}
    api.comments[1][0]["body"] = RECEIPT_PREFIX + json.dumps(old) + "\n-->"
    with pytest.raises(WriterError, match="receipt|provenance"):
        eligible_snapshot(api.snapshot(), api.policy)
    assert not api.writes


def test_same_policy_receipt_cannot_claim_retired_priority() -> None:
    api = migrated_receipt_api()
    old = receipt(api)
    old["policy_hash"] = api.snapshot()["policy_hash"]
    api.comments[1][0]["body"] = RECEIPT_PREFIX + json.dumps(old) + "\n-->"
    with pytest.raises(WriterError, match="receipt"):
        eligible_snapshot(api.snapshot(), api.policy)
    assert not api.writes


def test_historical_receipt_cannot_transfer_ownership_even_for_retained_priority() -> None:
    api = API()
    s = api.snapshot()
    apply(api.github(), api.policy, s, bundle(s))
    assert receipt(api)["priority_owned"] is True
    api.policy["labels"]["status/needs-triage"] = api.policy["labels"].pop("needs-triage")
    api.policy["triage_label"] = "status/needs-triage"
    api.label(1, "status/needs-triage")
    s = api.snapshot()
    apply(api.github(), api.policy, s, bundle(s, priority="P1"))
    assert "P2" in {x["name"] for x in api.issues[1]["labels"]}
    assert receipt(api)["priority_owned"] is False


def test_effective_action_digest_binds_later_target_before_any_writes() -> None:
    api = API(2)
    s = api.snapshot("catchup", None)
    proposed = bundle(s)
    digest = apply(api.github(), api.policy, s, proposed, preview=True)[
        "actions_digest"
    ]
    assert len(digest) == 64 and not api.writes
    changed = copy.deepcopy(proposed)
    changed["decisions"][-1]["classifier"]["type"] = "Feature"
    with pytest.raises(WriterError) as refused:
        apply(api.github(), api.policy, s, changed, expected_actions_digest=digest)
    assert api.writes == []
    assert refused.value.summary is not None
    assert refused.value.summary["actions_digest_mismatch"] is True
    assert (
        apply(api.github(), api.policy, s, proposed, expected_actions_digest=digest)[
            "changed"
        ]
        == 2
    )


def test_digest_hashes_effective_protected_priority_not_ignored_proposal() -> None:
    api = API()
    api.issues[1]["labels"].append({"name": "P1"})
    s = api.snapshot()
    first = bundle(s, priority="P2")
    second = bundle(s, priority=None)
    second["decisions"][0]["classifier"]["rationale"] = (
        "Same classification with different prose."
    )
    a = apply(api.github(), api.policy, s, first, preview=True)["actions_digest"]
    b = apply(api.github(), api.policy, s, second, preview=True)["actions_digest"]
    assert a == b and not api.writes
    assert (
        apply(api.github(), api.policy, s, second, expected_actions_digest=a)["changed"]
        == 1
    )
    assert "P1" in {x["name"] for x in api.issues[1]["labels"]}


def test_research_and_debt_proposals_are_valid_but_different_reviewed_effects() -> None:
    api = API()
    api.policy["types"].extend(["Research", "Debt"])
    api.issues[1]["body"] = (
        "Measure Windows committed-write cost before choosing any remedy; product durability must not be weakened."
    )
    s = api.snapshot()
    research = bundle(s)
    research["decisions"][0]["classifier"]["type"] = "Research"
    expected = apply(api.github(), api.policy, s, research, preview=True)[
        "actions_digest"
    ]
    debt = copy.deepcopy(research)
    debt["decisions"][0]["classifier"]["type"] = "Debt"
    # Both remain structurally valid. This guard is not a semantic model oracle.
    with pytest.raises(WriterError) as refused:
        apply(api.github(), api.policy, s, debt, expected_actions_digest=expected)
    assert (
        refused.value.summary is not None
        and refused.value.summary["actions_digest_mismatch"] is True
    )
    assert not api.writes
    assert (
        apply(api.github(), api.policy, s, research, expected_actions_digest=expected)[
            "changed"
        ]
        == 1
    )


def test_digest_mismatch_does_not_save_pending_recovery_before_later_plan() -> None:
    api = API(2)
    initial = api.snapshot()
    api.fail, api.fail_after = ("POST", "/issues/1/labels"), True
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, initial, bundle(initial))
    fresh = api.snapshot("catchup", None)
    proposed = bundle(eligible_snapshot(fresh, api.policy))
    expected = apply(api.github(), api.policy, fresh, proposed, preview=True)[
        "actions_digest"
    ]
    proposed["decisions"][0]["classifier"]["type"] = "Feature"
    before = copy.deepcopy(api.writes)
    with pytest.raises(WriterError):
        apply(
            api.github(), api.policy, fresh, proposed, expected_actions_digest=expected
        )
    assert api.writes == before
    assert (
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
            expected_actions_digest=expected,
        )["resumed"]
        == 1
    )


def test_cross_target_duplicates_accept_verified_own_metadata_changes() -> None:
    api = API(2)
    s = api.snapshot("catchup", None)
    proposed = bundle(s)
    for decision in proposed["decisions"]:
        other = 3 - decision["issue"]
        decision["organizer"]["duplicates"] = [
            {
                "issue": other,
                "rationale": "Equivalent reported behavior.",
                "evidence": ["issue:1", "issue:2"],
            }
        ]
    expected = apply(api.github(), api.policy, s, proposed, preview=True)[
        "actions_digest"
    ]
    result = apply(
        api.github(), api.policy, s, proposed, expected_actions_digest=expected
    )
    assert result["changed"] == 2
    assert receipt(api, 1)["duplicates"][0]["issue"] == 2
    assert receipt(api, 2)["duplicates"][0]["issue"] == 1


def test_group_digest_binds_actual_new_parent_content() -> None:
    api = API(3)
    s = api.snapshot("group", None)
    proposed = bundle(s, groups=[group(parent=None)])
    expected = apply(api.github(), api.policy, s, proposed, preview=True)[
        "actions_digest"
    ]
    different = copy.deepcopy(proposed)
    different["groups"][0]["summary"] = "Different parent title"
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, different, expected_actions_digest=expected)
    assert not api.writes
    assert (
        apply(api.github(), api.policy, s, proposed, expected_actions_digest=expected)[
            "changed"
        ]
        == 1
    )
    assert len(api.issues) == 4


@pytest.mark.parametrize("change", ["type", "label", "priority", "duplicate"])
def test_changed_effective_metadata_refuses_with_same_fixture_positive(
    change: str,
) -> None:
    api = API(3)
    s = api.snapshot()
    proposed = bundle(s)
    expected = apply(api.github(), api.policy, s, proposed, preview=True)[
        "actions_digest"
    ]
    changed = copy.deepcopy(proposed)
    decision = changed["decisions"][0]
    if change == "type":
        decision["classifier"]["type"] = "Feature"
    elif change == "label":
        decision["classifier"]["labels"] = []
    elif change == "priority":
        decision["organizer"]["priority"] = "P1"
    else:
        decision["organizer"]["duplicates"] = [
            {
                "issue": 2,
                "rationale": "Equivalent symptom.",
                "evidence": ["issue:1", "issue:2"],
            }
        ]
    with pytest.raises(WriterError) as rejected:
        apply(api.github(), api.policy, s, changed, expected_actions_digest=expected)
    assert (
        rejected.value.summary is not None
        and rejected.value.summary["actions_digest_mismatch"] is True
    )
    assert not api.writes
    assert (
        apply(api.github(), api.policy, s, proposed, expected_actions_digest=expected)[
            "changed"
        ]
        == 1
    )


@pytest.mark.parametrize(
    "change", ["body", "type", "labels", "comment", "reservation", "failed-first"]
)
def test_cross_target_external_or_uncertain_changes_do_not_advance_arbitrary_state(
    change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.issue_queue import writer

    api = API(2)
    s = api.snapshot("catchup", None)
    s["targets"].sort(key=lambda issue: issue["number"])
    proposed = bundle(s)
    for decision in proposed["decisions"]:
        decision["organizer"]["duplicates"] = [
            {
                "issue": 3 - decision["issue"],
                "rationale": "Equivalent symptom.",
                "evidence": ["issue:1", "issue:2"],
            }
        ]
    expected = apply(api.github(), api.policy, s, proposed, preview=True)[
        "actions_digest"
    ]
    original_execute = writer._execute_issue

    def execute(*args: Any, **kwargs: Any) -> dict[str, Any]:
        verified = original_execute(*args, **kwargs)
        if verified["number"] == 1:
            if change == "body":
                api.issues[1]["body"] += " External change"
            elif change == "type":
                api.issues[1]["type"] = {"name": "Feature"}
            elif change == "labels":
                api.issues[1]["labels"].append({"name": "external-label"})
            elif change == "comment":
                api.comments[1].append(
                    {
                        "id": 9999,
                        "body": "External conversation",
                        "user": {"login": "person", "type": "User"},
                        "created_at": "2026-12-01T00:00:00Z",
                        "updated_at": "2026-12-01T00:00:00Z",
                    }
                )
        return verified

    monkeypatch.setattr(writer, "_execute_issue", execute)
    if change == "reservation":
        original_advance = writer._advance_comparisons

        def conflicting(
            completed: dict[str, Any],
            verified: dict[str, Any],
            later: list[dict[str, Any]],
            policy: dict[str, Any],
        ) -> None:
            if later:
                later[0]["row"]["duplicate_baselines"]["1"] = "0" * 64
            original_advance(completed, verified, later, policy)

        monkeypatch.setattr(writer, "_advance_comparisons", conflicting)
    if change == "failed-first":
        api.fail_completed_receipt = True
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, proposed, expected_actions_digest=expected)
    assert api.issues[2]["type"] is None


def test_matching_digest_does_not_bypass_fresh_source_or_hold_guards() -> None:
    api = API()
    s = api.snapshot()
    proposed = bundle(s)
    expected = apply(api.github(), api.policy, s, proposed, preview=True)[
        "actions_digest"
    ]
    api.issues[1]["body"] += " Later evidence"
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, proposed, expected_actions_digest=expected)
    assert not api.writes


@pytest.mark.parametrize(
    "change", ["members", "parent", "new-body", "new-labels", "new-type"]
)
def test_digest_binds_group_relationships_and_complete_parent_mutation(
    change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.issue_queue import writer

    api = API(5)
    s = api.snapshot("group", None)
    proposed = bundle(
        s, groups=[group(parent=None if change.startswith("new-") else 4)]
    )
    expected = apply(api.github(), api.policy, s, proposed, preview=True)[
        "actions_digest"
    ]
    changed = copy.deepcopy(proposed)
    original_parent_data = writer._new_parent_data
    if change == "members":
        changed["groups"][0].update(
            members=[1, 2, 5], evidence=["issue:1", "issue:2", "issue:5"]
        )
    elif change == "parent":
        changed["groups"][0]["parent"] = 5
    else:

        def data(row: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
            value = original_parent_data(row, policy)
            if change == "new-body":
                value["body"] += " Different operative parent content."
            elif change == "new-labels":
                value["labels"] = ["epic", "unrelated"]
            else:
                value["type"] = "Feature"
            return value

        monkeypatch.setattr(writer, "_new_parent_data", data)
    with pytest.raises(WriterError) as refused:
        apply(api.github(), api.policy, s, changed, expected_actions_digest=expected)
    assert (
        refused.value.summary is not None
        and refused.value.summary["actions_digest_mismatch"] is True
    )
    assert not api.writes
    monkeypatch.setattr(writer, "_new_parent_data", original_parent_data)
    assert (
        apply(api.github(), api.policy, s, proposed, expected_actions_digest=expected)[
            "changed"
        ]
        == 1
    )


def test_digest_ignores_order_usage_time_and_nonoperative_group_explanation() -> None:
    api = API(4)
    s = api.snapshot("group", None)
    proposed = bundle(s, groups=[group(parent=4)])
    a = apply(api.github(), api.policy, s, proposed, preview=True)["actions_digest"]
    reordered = copy.deepcopy(proposed)
    reordered["groups"][0].update(
        members=[3, 1, 2],
        rationale="Different explanatory rationale.",
        summary="Different ignored existing-parent summary",
    )
    reordered["usage"] = {
        "calls": 1,
        "input_tokens": 100,
        "output_tokens": 50,
        "input_characters": 1000,
        "unknown_calls": 0,
        "per_call": [{"input_tokens": 100, "output_tokens": 50}],
    }
    s["generated_at"] = "2026-12-02T00:00:00+00:00"
    reordered["grouping"]["checked_at"] = s["generated_at"]
    assert (
        apply(api.github(), api.policy, s, reordered, preview=True)["actions_digest"]
        == a
    )
    assert not api.writes


@pytest.mark.parametrize(("before", "after"), [(5, None), (None, 5), (5, 6)])
def test_group_digest_binds_each_members_retained_parent_outcome(
    before: int | None, after: int | None
) -> None:
    api = API(6)
    if before is not None:
        api.parents[1] = before

    def selected() -> dict[str, Any]:
        return collect(api.github(), api.policy, "group", issue_numbers=[1, 2, 3])

    s = selected()
    expected = apply(
        api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]), preview=True
    )["actions_digest"]
    if after is None:
        api.parents.pop(1, None)
    else:
        api.parents[1] = after
    fresh = selected()
    with pytest.raises(WriterError) as rejected:
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(fresh, groups=[group(parent=4)]),
            expected_actions_digest=expected,
        )
    assert (
        rejected.value.summary is not None
        and rejected.value.summary["actions_digest_mismatch"] is True
    )
    assert not api.writes
    if before is None:
        api.parents.pop(1, None)
    else:
        api.parents[1] = before
    matching = selected()
    assert (
        apply(
            api.github(),
            api.policy,
            matching,
            bundle(matching, groups=[group(parent=4)]),
            expected_actions_digest=expected,
        )["changed"]
        == 1
    )
    assert api.parents[1] == (before or 4)


@pytest.mark.parametrize("failure", ["lost-parent", "partial-members"])
def test_original_group_digest_survives_authenticated_own_creation_and_partial_progress(
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = API(3)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    origin = hosted_writer(monkeypatch, 901)

    def selected() -> dict[str, Any]:
        return collect(api.github(), api.policy, "group", issue_numbers=[1, 2, 3])

    s = selected()
    proposed = bundle(s, groups=[group(parent=None)])
    expected = apply(
        api.github(), api.policy, s, proposed, preview=True, provenance=origin
    )["actions_digest"]
    api.fail, api.fail_after = (
        ("POST", "/issues" if failure == "lost-parent" else "/issues/4/sub_issues"),
        True,
    )
    with pytest.raises(WriterError):
        apply(
            api.github(),
            api.policy,
            s,
            proposed,
            expected_actions_digest=expected,
            provenance=origin,
        )
    resume = hosted_writer(monkeypatch, 902)
    fresh = selected()
    recovery = bundle(eligible_snapshot(fresh, api.policy))
    preview = apply(
        api.github(), api.policy, fresh, recovery, preview=True, provenance=resume
    )
    assert preview["actions_digest"] == expected
    assert (
        apply(
            api.github(),
            api.policy,
            fresh,
            recovery,
            expected_actions_digest=expected,
            provenance=resume,
        )["resumed"]
        == 1
    )
    assert len(api.issues) == 4 and api.parents == {1: 4, 2: 4, 3: 4}


def test_group_member_parent_change_after_digest_is_not_silently_replanned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts.issue_queue import writer

    api = API(5)
    api.parents[1] = 5
    s = collect(api.github(), api.policy, "group", issue_numbers=[1, 2, 3])
    proposed = bundle(s, groups=[group(parent=4)])
    expected = apply(api.github(), api.policy, s, proposed, preview=True)[
        "actions_digest"
    ]
    original_digest = writer._actions_digest

    def changed(*args: Any, **kwargs: Any) -> str:
        digest = original_digest(*args, **kwargs)
        del api.parents[1]
        return digest

    monkeypatch.setattr(writer, "_actions_digest", changed)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, proposed, expected_actions_digest=expected)
    assert not any(path.endswith("/sub_issues") for _, path, _ in api.writes)


def test_positive_changes_are_verified_and_replay_is_zero_write() -> None:
    api = API()
    s = api.snapshot()
    result = apply(api.github(), api.policy, s, bundle(s))
    assert result["changed"] == 1
    assert api.issues[1]["type"] == {"name": "Bug"}
    assert {x["name"] for x in api.issues[1]["labels"]} == {
        "area/ui",
        "P2",
        "unrelated",
    }
    metadata = [(m, p) for m, p, _ in api.writes if "/comments" not in p]
    assert metadata[0] == ("PATCH", "/issues/1")
    assert metadata[-1] == ("DELETE", "/issues/1/labels/needs-triage")
    assert api.writes[0][:2] == ("POST", "/issues/1/comments")
    visible = api.comments[1][0]["body"].split("\n-->\n", 1)[1]
    assert "Added area/ui; removed bug; type Bug — Expected control is absent." in visible
    assert "Added P2 — Keyboard workaround is available." in visible
    assert "unrelated" not in visible and "managed labels" not in visible
    fresh = api.snapshot()
    assert not eligible_snapshot(fresh, api.policy)["targets"]
    assert needs_apply(fresh, api.policy) is False
    before = len(api.writes)
    assert (
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
        )["changed"]
        == 0
    )
    assert len(api.writes) == before and len(api.comments[1]) == 1


def _visible_comment(api: API, number: int = 1) -> str:
    return str(api.comments[number][0]["body"].split("\n-->\n", 1)[1])


def test_classification_comment_omits_unchanged_human_priority() -> None:
    api = API()
    api.issues[1]["labels"].append({"name": "P1"})
    snapshot = api.snapshot()
    apply(api.github(), api.policy, snapshot, bundle(snapshot))
    visible = _visible_comment(api)
    assert "Added area/ui; removed bug; type Bug" in visible
    assert "Expected control is absent." in visible
    assert "Keyboard workaround" not in visible
    assert "P1" not in visible and "P2" not in visible


def test_priority_only_comment_omits_unchanged_classification() -> None:
    api = API()
    api.issues[1]["type"] = {"name": "Bug"}
    api.issues[1]["labels"] = [{"name": "area/ui"}, {"name": "unrelated"}]
    snapshot = api.snapshot()
    apply(api.github(), api.policy, snapshot, bundle(snapshot))
    assert _visible_comment(api) == "Added P2 — Keyboard workaround is available."


def test_triage_only_comment_does_not_repeat_ticket_or_stage_rationales() -> None:
    api = API()
    api.issues[1]["type"] = {"name": "Bug"}
    api.issues[1]["labels"] = [{"name": "area/ui"}, {"name": "needs-triage"}]
    snapshot = api.snapshot()
    apply(api.github(), api.policy, snapshot, bundle(snapshot, priority=None))
    assert _visible_comment(api) == "Removed needs-triage after classification."


def test_successful_noop_never_creates_a_receipt_comment() -> None:
    api = API()
    api.issues[1]["type"] = {"name": "Bug"}
    api.issues[1]["labels"] = [{"name": "area/ui"}, {"name": "unrelated"}]
    snapshot = api.snapshot()
    result = apply(api.github(), api.policy, snapshot, bundle(snapshot, priority=None))
    assert result["processed"] == 1 and result["changed"] == 0
    assert not api.writes and not api.comments[1]


def test_duplicate_only_comment_preserves_link_reason_without_stage_recaps() -> None:
    api = API(2)
    api.issues[1]["type"] = {"name": "Bug"}
    api.issues[1]["labels"] = [{"name": "area/ui"}]
    snapshot = api.snapshot()
    duplicate = {
        "issue": 2,
        "rationale": "Both fail at the same empty-input boundary.",
        "evidence": ["issue:1", "issue:2"],
    }
    apply(
        api.github(), api.policy, snapshot,
        bundle(snapshot, priority=None, duplicates=[duplicate]),
    )
    assert _visible_comment(api) == (
        "Related duplicate #2 — Both fail at the same empty-input boundary."
    )


def test_hosted_comment_keeps_provenance_hidden() -> None:
    from scripts.issue_queue.writer import _body

    api = API()
    snapshot = api.snapshot()
    apply(api.github(), api.policy, snapshot, bundle(snapshot))
    row = receipt(api)
    context = {
        "repository": "example/project",
        "workflow_repository": "kentonium3/kg-automation",
        "workflow_revision": "b" * 40,
        "run_id": 50,
        "run_attempt": 1,
    }
    row["provenance"] = {"origin": context, "resumptions": [{**context, "run_id": 51}]}
    body = _body(row, api.policy)
    raw, visible = body.removeprefix(RECEIPT_PREFIX).split("\n-->\n", 1)
    assert json.loads(raw) == row
    assert "Origin run" not in visible and "resumption" not in visible


def test_hosted_group_preserves_origin_and_all_partial_resumption_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = API(3)
    origin = hosted_writer(monkeypatch, 50)
    snapshot = api.snapshot("group", None)
    api.fail, api.fail_after = ("POST", "/issues"), True
    with pytest.raises(WriterError):
        apply(
            api.github(),
            api.policy,
            snapshot,
            bundle(snapshot, groups=[group()]),
            provenance=origin,
        )
    assert receipt(api, kind="group")["provenance"] == {
        "origin": origin,
        "resumptions": [],
    }
    # The origin is already durable before a new parent can be created.
    assert (
        json.loads(
            api.writes[0][2]["body"].removeprefix(RECEIPT_PREFIX).split("\n-->")[0]
        )["provenance"]["origin"]
        == origin
    )
    resume1 = hosted_writer(monkeypatch, 60)
    fresh = api.snapshot("group", None)
    api.fail, api.fail_after = ("POST", "/issues/4/sub_issues"), True
    writes = len(api.writes)
    with pytest.raises(WriterError):
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
            provenance=resume1,
        )
    assert api.writes[writes][0:2] == (
        "PATCH",
        f"/issues/comments/{api.comments[1][0]['id']}",
    )
    assert json.loads(
        api.writes[writes][2]["body"].removeprefix(RECEIPT_PREFIX).split("\n-->")[0]
    )["provenance"]["resumptions"] == [resume1]
    assert receipt(api, kind="group")["provenance"]["resumptions"] == [resume1]
    resume2 = hosted_writer(monkeypatch, 50, 2)  # rerun of an older run is legitimate
    resume2["workflow_revision"] = "c" * 40
    monkeypatch.setenv("ISSUE_QUEUE_RUNTIME_SHA", "c" * 40)
    fresh = api.snapshot("group", None)
    result = apply(
        api.github(),
        api.policy,
        fresh,
        bundle(eligible_snapshot(fresh, api.policy)),
        provenance=resume2,
    )
    assert result["resumed"] == 1 and len(api.issues) == 4
    assert receipt(api, kind="group")["provenance"] == {
        "origin": origin,
        "resumptions": [resume1, resume2],
    }
    assert api.parents == {1: 4, 2: 4, 3: 4}


def test_normal_completed_classification_updates_do_not_exhaust_recovery_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = API()
    for run in range(1, 21):
        context = hosted_writer(monkeypatch, run)
        api.issues[1]["body"] = f"Updated report with evidence revision {run}."
        fresh = api.snapshot()
        proposed = bundle(fresh)
        proposed["decisions"][0]["classifier"]["labels"] = (
            ["area/ui"] if run % 2 else ["epic"]
        )
        assert (
            apply(api.github(), api.policy, fresh, proposed, provenance=context)[
                "changed"
            ]
            == 1
        )
        assert receipt(api)["provenance"] == {"origin": context, "resumptions": []}
        assert len(api.comments[1]) == 1


@pytest.mark.parametrize(
    "corruption",
    [
        "missing-context",
        "forged-url",
        "same-run-revision",
        "history-bound",
        "legacy-pending",
        "duplicate-history",
        "cross-repository-origin",
    ],
)
def test_hosted_writer_refuses_untrusted_or_unrecordable_provenance_before_writes(
    monkeypatch: pytest.MonkeyPatch,
    corruption: str,
) -> None:
    api = API()
    origin = hosted_writer(monkeypatch, 50)
    snapshot = api.snapshot()
    if corruption in {"missing-context", "forged-url"}:
        supplied = (
            None
            if corruption == "missing-context"
            else {**origin, "run_url": "https://attacker.invalid"}
        )
        with pytest.raises(WriterError):
            apply(
                api.github(),
                api.policy,
                snapshot,
                bundle(snapshot),
                provenance=supplied,
            )
        assert api.writes == []
        return
    api.fail_completed_receipt = True
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, snapshot, bundle(snapshot), provenance=origin)
    row = receipt(api)
    current = hosted_writer(monkeypatch, 70)
    if corruption == "same-run-revision":
        current = {**origin, "workflow_revision": "c" * 40}
        monkeypatch.setenv("GITHUB_RUN_ID", "50")
        monkeypatch.setenv("ISSUE_QUEUE_RUNTIME_SHA", "c" * 40)
    elif corruption == "history-bound":
        row["provenance"]["resumptions"] = [
            {**origin, "run_id": n} for n in range(100, 116)
        ]
    elif corruption == "duplicate-history":
        row["provenance"]["resumptions"] = [{**origin, "workflow_revision": "c" * 40}]
    elif corruption == "cross-repository-origin":
        row["provenance"]["origin"]["repository"] = "other/project"
    else:
        row.pop("provenance")
    api.comments[1][0]["body"] = RECEIPT_PREFIX + json.dumps(row) + "\n-->"
    fresh = api.snapshot()
    before = len(api.writes)
    with pytest.raises(WriterError):
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
            provenance=current,
        )
    assert len(api.writes) == before


def test_preview_and_stale_refusal_share_positive_fixture() -> None:
    api = API()
    s = api.snapshot()
    preview = apply(api.github(), api.policy, s, bundle(s), preview=True)
    assert preview["changed"] == 0 and preview["would_change"] == 1 and not api.writes
    api.issues[1]["body"] = "New evidence"
    with pytest.raises(WriterError, match="stale"):
        apply(api.github(), api.policy, s, bundle(s))
    assert not api.writes
    fresh = api.snapshot()
    assert apply(api.github(), api.policy, fresh, bundle(fresh))["changed"] == 1


@pytest.mark.parametrize("preview", [False, True])
def test_closed_target_with_valid_abstention_is_a_distinct_zero_write_skip(preview: bool) -> None:
    api = API()
    s = api.snapshot()
    proposed = bundle(s)
    proposed["decisions"][0]["classifier"].update(
        {"abstain": True, "type": None, "labels": [], "rationale": "Operator review required."}
    )
    proposed["decisions"][0]["organizer"] = None
    api.issues[1]["state"] = "closed"
    result = apply(api.github(), api.policy, s, proposed, preview=preview)
    assert result["processed"] == result["abstained"] == result["skipped_closed"] == 1
    assert result["changed"] == result["would_change"] == result["failed"] == 0
    assert not api.writes and not api.comments[1]


def test_closed_target_does_not_allow_stale_mutation_proposal() -> None:
    api = API()
    s = api.snapshot()
    api.issues[1]["state"] = "closed"
    with pytest.raises(WriterError, match="stale"):
        apply(api.github(), api.policy, s, bundle(s))
    assert not api.writes


def test_changed_open_target_still_refuses_even_an_abstention() -> None:
    api = API()
    s = api.snapshot()
    proposed = bundle(s)
    proposed["decisions"][0]["classifier"].update(
        {"abstain": True, "type": None, "labels": [], "rationale": "Operator review required."}
    )
    proposed["decisions"][0]["organizer"] = None
    api.issues[1]["body"] = "New evidence after collection."
    with pytest.raises(WriterError, match="stale"):
        apply(api.github(), api.policy, s, proposed)
    assert not api.writes


def test_type_readback_failure_preserves_legacy_and_triage() -> None:
    api = API()
    api.ignore_type = True
    s = api.snapshot()
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s))
    assert {x["name"] for x in api.issues[1]["labels"]} == {
        "needs-triage",
        "unrelated",
        "bug",
    }
    api.ignore_type = False
    fresh = api.snapshot()
    assert (
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
        )["resumed"]
        == 1
    )
    assert api.issues[1]["type"]["name"] == "Bug"


def test_human_priority_removal_and_remove_readd_are_sticky() -> None:
    for restore in [False, True]:
        api = API()
        s = api.snapshot()
        apply(api.github(), api.policy, s, bundle(s))
        api.label(1, "P2", actor="maintainer", remove=True)
        if restore:
            api.label(1, "P2", actor="maintainer")
        fresh = api.snapshot()
        previous = receipt(api)
        writes = len(api.writes)
        apply(api.github(), api.policy, fresh, bundle(fresh, priority="P1"))
        priorities = {x["name"] for x in api.issues[1]["labels"]} & {"P1", "P2"}
        assert priorities == ({"P2"} if restore else set())
        assert receipt(api) == previous and len(api.writes) == writes
        # An unchanged review need not rewrite ownership; actor history still
        # prevents reacquisition on the next review using that older receipt.
        fresh = api.snapshot()
        apply(api.github(), api.policy, fresh, bundle(fresh, priority="P1"))
        assert ({x["name"] for x in api.issues[1]["labels"]} & {"P1", "P2"}) == priorities
        assert len(api.writes) == writes
        fresh = api.snapshot()
        assert (
            apply(
                api.github(),
                api.policy,
                fresh,
                bundle(eligible_snapshot(fresh, api.policy)),
            )["changed"]
            == 0
        )


def test_initial_priority_and_removed_before_enrollment_remain_human_owned() -> None:
    for remove in [False, True]:
        api = API()
        api.label(1, "P1", actor="maintainer")
        if remove:
            api.label(1, "P1", actor="maintainer", remove=True)
        s = api.snapshot()
        apply(api.github(), api.policy, s, bundle(s))
        assert ("P1" in {x["name"] for x in api.issues[1]["labels"]}) is not remove
        assert "P2" not in {x["name"] for x in api.issues[1]["labels"]}


def test_pending_unknown_mutation_and_failed_final_receipt_reconcile_without_duplicate() -> (
    None
):
    for failure in ["mutation", "receipt"]:
        api = API()
        if failure == "mutation":
            api.fail, api.fail_after = ("POST", "/issues/1/labels"), True
        else:
            api.fail_completed_receipt = True
        s = api.snapshot()
        with pytest.raises(WriterError):
            apply(api.github(), api.policy, s, bundle(s))
        assert receipt(api)["status"] == "pending"
        fresh = api.snapshot()
        eligible = eligible_snapshot(fresh, api.policy)
        assert not eligible["targets"] and needs_apply(fresh, api.policy)
        result = apply(api.github(), api.policy, fresh, bundle(eligible))
        assert result["resumed"] == 1 and receipt(api)["status"] == "completed"
        assert len(api.comments[1]) == 1


def test_pending_human_change_stops_instead_of_guessing() -> None:
    api = API()
    api.fail, api.fail_after = ("POST", "/issues/1/labels"), True
    s = api.snapshot()
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s))
    api.label(1, "P1", actor="maintainer")
    fresh = api.snapshot()
    before = len(api.writes)
    with pytest.raises(WriterError, match="reconciliation"):
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
        )
    assert len(api.writes) == before


@pytest.mark.parametrize(
    "kind",
    [
        "issue-priority",
        "issue-priority-history",
        "issue-duplicate",
        "group-member",
        "group-parent",
        "group-parent-hold",
        "group-parent-capacity",
        "group-parent-cycle",
        "group-policy",
        "group-lost-parent",
    ],
)
@pytest.mark.parametrize("changed", [False, True])
def test_pending_preview_runs_same_readonly_guards_as_apply(
    kind: str, changed: bool
) -> None:
    grouping = kind.startswith("group-")
    api = API(4 if kind.startswith("group-parent") else 3 if grouping else 2)
    if kind == "issue-priority-history":
        api.label(1, "P1", actor="maintainer")
    original = api.snapshot("group" if grouping else "event", None if grouping else 1)
    if grouping:
        api.fail = (
            "POST",
            "/issues" if kind == "group-lost-parent" else "/issues/4/sub_issues",
        )
        api.fail_after = kind == "group-lost-parent"
        proposed = bundle(
            original,
            groups=[group(parent=4 if kind.startswith("group-parent") else None)],
        )
    else:
        api.fail, api.fail_after = ("POST", "/issues/1/labels"), True
        proposed = bundle(
            original,
            duplicates=[
                {
                    "issue": 2,
                    "rationale": "Same build and control.",
                    "evidence": ["issue:1", "issue:2"],
                }
            ]
            if kind == "issue-duplicate"
            else [],
        )
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, original, proposed)
    if changed:
        if kind == "issue-priority":
            api.label(1, "P1", actor="maintainer")
        elif kind == "issue-priority-history":
            api.label(1, "P1", actor="maintainer", remove=True)
            api.label(1, "P1", actor="maintainer")
        elif kind == "issue-duplicate":
            api.issues[2]["body"] = "The comparison describes a different behavior."
        elif kind == "group-member":
            api.issues[2]["body"] = "New member evidence."
        elif kind == "group-policy":
            api.policy["labels"]["area/ui"] = "A changed policy meaning."
        elif kind == "group-parent-hold":
            api.label(4, "queue/hold", actor="maintainer")
        elif kind == "group-parent-capacity":
            pass  # exercise a live capacity change after bounded collection
        elif kind == "group-parent-cycle":
            api.parents[4] = 1
        else:
            api.issues[4]["body"] = "The parent now tracks another purpose."
    fresh = api.snapshot("group" if grouping else "event", None if grouping else 1)
    if changed and kind == "group-parent-capacity":
        for n in range(5, 105):
            api.add_issue(n)
            api.parents[n] = 4
    inference = bundle(eligible_snapshot(fresh, api.policy))
    before = len(api.writes)
    receipt_before = copy.deepcopy(api.comments)
    if changed:
        for preview in [True, False]:
            with pytest.raises(WriterError):
                apply(api.github(), api.policy, fresh, inference, preview=preview)
            assert len(api.writes) == before
    else:
        summary = apply(api.github(), api.policy, fresh, inference, preview=True)
        assert summary["would_change"] == 1 and summary["changed"] == 0
        assert len(api.writes) == before and api.comments == receipt_before
        assert apply(api.github(), api.policy, fresh, inference)["resumed"] == 1


def test_pending_preview_unknown_parent_outcome_refuses_without_adoption() -> None:
    api = API(3)
    api.fail = ("POST", "/issues")  # attempted creation, no visible parent
    original = api.snapshot("group", None)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, original, bundle(original, groups=[group()]))
    fresh = api.snapshot("group", None)
    before, comments = len(api.writes), copy.deepcopy(api.comments)
    for preview in [True, False]:
        with pytest.raises(WriterError, match="Unknown parent creation"):
            apply(
                api.github(),
                api.policy,
                fresh,
                bundle(eligible_snapshot(fresh, api.policy)),
                preview=preview,
            )
        assert len(api.writes) == before and api.comments == comments


def test_selected_nonmember_receipt_edits_do_not_invalidate_completed_group() -> None:
    api = API(5)
    api.issues[5]["state"] = "closed"
    classified = api.snapshot("event", 4)
    apply(api.github(), api.policy, classified, bundle(classified))
    source = api.snapshot("group", None)
    apply(api.github(), api.policy, source, bundle(source, groups=[group()]))
    before = api.snapshot("group", None)
    api.comments[4][0]["body"] += "\nAuthenticated administrative receipt edit."
    api.issues[4]["updated_at"] = "2026-11-30T18:00:00Z"
    writes = len(api.writes)
    for _ in range(2):
        fresh = api.snapshot("group", None)
        assert {i["number"]: i["fingerprint"] for i in fresh["targets"]} == {
            i["number"]: i["fingerprint"] for i in before["targets"]
        }
        assert eligible_snapshot(fresh, api.policy)["targets"] == []
        assert not needs_apply(fresh, api.policy)
        assert (
            apply(
                api.github(),
                api.policy,
                fresh,
                bundle(eligible_snapshot(fresh, api.policy)),
            )["changed"]
            == 0
        )
        assert len(api.writes) == writes
    # Summary-only timestamp changes remain a conservative evidence signal.
    api.issues[5]["updated_at"] = "2026-11-30T18:00:00Z"
    assert needs_apply(api.snapshot("group", None), api.policy)


def test_completed_group_guard_reconsiders_a_new_selected_target_window() -> None:
    api = API(6)
    original = api.snapshot("group", None)
    selected = sorted(i["number"] for i in original["targets"])
    members = selected[:3]
    apply(
        api.github(),
        api.policy,
        original,
        bundle(original, groups=[group(members=members)]),
    )
    fresh = api.snapshot("group", None)
    fresh["targets"] = [read_issue(api.github(), api.policy, n) for n in selected]
    assert eligible_snapshot(fresh, api.policy)["targets"] == []
    assert not needs_apply(fresh, api.policy)
    assert eligible_snapshot(fresh, api.policy, takeover=True)["targets"]
    # Candidate coverage is unchanged. A newly selected report's full evidence
    # was not reviewed by the old group, so it must not inherit completion.
    unseen = next(n for n in range(1, 7) if n not in selected)
    fresh["targets"][-1] = read_issue(api.github(), api.policy, unseen)
    assert eligible_snapshot(fresh, api.policy)["targets"]
    assert needs_apply(fresh, api.policy)


def test_pending_intent_takes_precedence_over_completed_group_guard() -> None:
    api = API(4)
    original = api.snapshot("group", None)
    apply(api.github(), api.policy, original, bundle(original, groups=[group()]))
    api.fail, api.fail_after = ("POST", "/issues/4/labels"), True
    event = api.snapshot("event", 4)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, event, bundle(event))
    fresh = api.snapshot("group", None)
    assert eligible_snapshot(fresh, api.policy)["targets"] == []
    assert needs_apply(fresh, api.policy)
    before = len(api.writes)
    assert (
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
            preview=True,
        )["would_change"]
        == 1
    )
    assert len(api.writes) == before


def test_takeover_requires_permission_and_hold_is_always_respected() -> None:
    api = API()
    api.label(1, "P1", actor="maintainer")
    api.permission = "read"
    s = api.snapshot()
    with pytest.raises(WriterError, match="takeover"):
        apply(api.github(), api.policy, s, bundle(s), takeover=True, actor="maintainer")
    assert not api.writes
    api.permission = "admin"
    assert (
        apply(
            api.github(), api.policy, s, bundle(s), takeover=True, actor="maintainer"
        )["changed"]
        == 1
    )
    assert "P2" in {x["name"] for x in api.issues[1]["labels"]}
    api.label(1, "queue/hold", actor="maintainer")
    s = api.snapshot()
    assert eligible_snapshot(s, api.policy, takeover=True)["targets"] == []
    assert not needs_apply(s, api.policy, takeover=True)


def test_forged_human_receipt_cannot_take_priority_ownership() -> None:
    api = API()
    api.label(1, "P1", actor="maintainer")
    api.comments[1].append(
        {
            "id": 55,
            "body": RECEIPT_PREFIX
            + '{"version":1,"kind":"issue","status":"completed","priority_owned":true}'
            + "\n-->",
            "user": {"login": "reporter", "type": "User"},
            "created_at": "2026-11-30T00:00:00Z",
        }
    )
    s = api.snapshot()
    apply(api.github(), api.policy, s, bundle(s))
    assert "P1" in {x["name"] for x in api.issues[1]["labels"]}
    assert "P2" not in {x["name"] for x in api.issues[1]["labels"]}


def group(
    members: list[int] | None = None, parent: int | None = None
) -> dict[str, Any]:
    members = members or [1, 2, 3]
    return {
        "parent": parent,
        "members": members,
        "summary": "Save controls",
        "rationale": "Reports describe similar visible controls.",
        "evidence": [f"issue:{n}" for n in members],
    }


def test_new_group_parent_lost_response_is_discovered_and_not_recreated() -> None:
    api = API(3)
    s = api.snapshot("group", None)
    api.fail, api.fail_after = ("POST", "/issues"), True
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s, groups=[group()]))
    assert len(api.issues) == 4
    fresh = api.snapshot("group", None)
    result = apply(api.github(), api.policy, fresh, bundle(fresh))
    assert result["resumed"] == 1 and len(api.issues) == 4
    assert api.parents == {1: 4, 2: 4, 3: 4}
    before = len(api.writes)
    fresh = api.snapshot("group", None)
    apply(api.github(), api.policy, fresh, bundle(eligible_snapshot(fresh, api.policy)))
    assert len(api.writes) == before


def test_existing_parent_reused_and_already_parented_child_crossreferenced() -> None:
    api = API(5)
    api.parents[1] = 4
    api.parents[2] = 5
    s = api.snapshot("group", None)
    apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]))
    assert len(api.issues) == 5 and api.parents == {1: 4, 2: 5, 3: 4}
    assert "#2" in api.comments[1][0]["body"] and "#4" in api.comments[1][0]["body"]
    assert not any(p == "/issues" and m == "POST" for m, p, _ in api.writes)


def test_cycle_and_unknown_scope_refusals_have_positive_controls() -> None:
    api = API(4)
    api.parents[4] = 1
    s = api.snapshot("group", None)
    with pytest.raises(WriterError, match="cycle"):
        apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]))
    assert not api.writes
    api.parents.clear()
    fresh = api.snapshot("group", None)
    assert (
        apply(api.github(), api.policy, fresh, bundle(fresh, groups=[group(parent=4)]))[
            "changed"
        ]
        == 1
    )


def test_changed_policy_and_missing_catalog_refuse_before_any_write() -> None:
    api = API()
    s = api.snapshot()
    api.policy["enabled"] = False
    with pytest.raises(WriterError, match="policy"):
        apply(api.github(), s["policy"], s, bundle(s))
    assert not api.writes
    api.policy["enabled"] = True
    assert apply(api.github(), api.policy, s, bundle(s))["changed"] == 1


def test_invalid_live_pr_and_incomplete_evidence_never_mutate() -> None:
    api = API()
    s = api.snapshot()
    api.issues[1]["pull_request"] = {"url": "https://api.github.com/pulls/1"}
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s))
    assert not api.writes
    del api.issues[1]["pull_request"]
    assert apply(api.github(), api.policy, s, bundle(s))["changed"] == 1


def test_incomplete_abstention_can_explain_without_removing_triage() -> None:
    api = API()
    api.events[1].append(
        {
            "id": 9,
            "event": "labeled",
            "actor": None,
            "label": {"name": "P1"},
            "created_at": "2026-11-30T00:00:00Z",
        }
    )
    s = api.snapshot()
    proposed = bundle(s)
    proposed["decisions"][0]["classifier"].update(
        {
            "abstain": True,
            "type": None,
            "labels": [],
            "rationale": "Actor history requires an operator decision.",
        }
    )
    proposed["decisions"][0]["organizer"] = None
    result = apply(api.github(), api.policy, s, proposed)
    assert result["abstained"] == 1
    assert result["changed"] == 0
    assert api.issues[1]["type"] is None
    assert "needs-triage" in {x["name"] for x in api.issues[1]["labels"]}
    assert not api.writes and not api.comments[1]


def test_first_pending_receipt_lost_response_is_found_on_retry() -> None:
    api = API()
    api.fail, api.fail_after = ("POST", "/issues/1/comments"), True
    s = api.snapshot()
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s))
    assert len(api.comments[1]) == 1 and api.issues[1]["type"] is None
    fresh = api.snapshot()
    assert (
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
        )["resumed"]
        == 1
    )
    assert len(api.comments[1]) == 1


def test_unknown_create_without_visible_parent_never_blindly_retries() -> None:
    api = API(3)
    api.fail, api.fail_after = ("POST", "/issues"), False
    s = api.snapshot("group", None)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s, groups=[group()]))
    assert len(api.issues) == 3
    fresh = api.snapshot("group", None)
    attempts = sum(
        method == "POST" and path == "/issues" for method, path, _ in api.writes
    )
    with pytest.raises(WriterError, match="creation outcome"):
        apply(api.github(), api.policy, fresh, bundle(fresh))
    assert (
        sum(method == "POST" and path == "/issues" for method, path, _ in api.writes)
        == attempts
    )


def test_group_post_lost_response_recovers_without_reparenting() -> None:
    api = API(4)
    api.fail, api.fail_after = ("POST", "/issues/4/sub_issues"), True
    s = api.snapshot("group", None)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]))
    assert api.parents == {1: 4}
    fresh = api.snapshot("group", None)
    apply(api.github(), api.policy, fresh, bundle(fresh))
    assert api.parents == {1: 4, 2: 4, 3: 4}
    assert (
        sum(
            method == "POST" and path == "/issues/4/sub_issues"
            for method, path, _ in api.writes
        )
        == 3
    )


def test_group_minimum_capacity_and_held_job_control() -> None:
    api = API(3)
    for number in api.issues:
        api.label(number, "queue/hold", actor="maintainer")
    s = api.snapshot("group", None)
    assert needs_apply(s, api.policy) is False
    api.label(1, "queue/hold", actor="maintainer", remove=True)
    assert needs_apply(api.snapshot("group", None), api.policy) is False
    for number in [2, 3]:
        api.label(number, "queue/hold", actor="maintainer", remove=True)
    assert needs_apply(api.snapshot("group", None), api.policy) is True


def test_duplicate_links_use_fixed_template_and_fresh_candidate_evidence() -> None:
    api = API(2)
    s = api.snapshot()
    duplicate = {
        "issue": 2,
        "rationale": "Both describe the same build and behavior.",
        "evidence": ["issue:1", "issue:2"],
    }
    proposed = bundle(s, duplicates=[duplicate])
    api.issues[2]["body"] = "Different affected build."
    with pytest.raises(WriterError, match="stale"):
        apply(api.github(), api.policy, s, proposed)
    assert not api.writes
    fresh = api.snapshot()
    apply(api.github(), api.policy, fresh, bundle(fresh, duplicates=[duplicate]))
    assert "#2" in api.comments[1][0]["body"]
    assert api.issues[1]["state"] == api.issues[2]["state"] == "open"


@pytest.mark.parametrize(
    "broken",
    [
        {"version": 1, "kind": []},
        {"version": 1, "status": "completed"},
        {"version": 1, "kind": "issue", "close": True},
    ],
)
def test_malformed_authenticated_receipt_cannot_be_ignored(
    broken: dict[str, Any],
) -> None:
    api = API()
    api.comments[1].append(
        {
            "id": 55,
            "body": RECEIPT_PREFIX + json.dumps(broken) + "\n-->",
            "user": {"login": api.policy["bot_login"], "type": "Bot"},
            "created_at": "2026-11-30T00:00:00Z",
        }
    )
    s = api.snapshot()
    with pytest.raises(WriterError, match="receipt"):
        eligible_snapshot(s, api.policy)
    assert not api.writes


def test_receipt_comment_capacity_refuses_before_creating_incomplete_intent() -> None:
    api = API()
    for number in range(100):
        api.comments[1].append(
            {
                "id": 1000 + number,
                "body": "More reporter evidence.",
                "user": {"login": "reporter", "type": "User"},
                "created_at": "2026-11-30T00:00:00Z",
            }
        )
    s = api.snapshot()
    with pytest.raises(WriterError, match="receipt budget"):
        apply(api.github(), api.policy, s, bundle(s))
    assert not api.writes
    api.comments[1].pop()
    fresh = api.snapshot()
    assert apply(api.github(), api.policy, fresh, bundle(fresh))["changed"] == 1
    assert len(api.comments[1]) == 100


def test_pending_group_blocks_new_paid_group_analysis_until_reconciled() -> None:
    api = API(3)
    api.fail, api.fail_after = ("POST", "/issues"), True
    s = api.snapshot("group", None)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s, groups=[group()]))
    fresh = api.snapshot("group", None)
    assert eligible_snapshot(fresh, api.policy)["targets"] == []
    assert needs_apply(fresh, api.policy)
    apply(api.github(), api.policy, fresh, bundle(eligible_snapshot(fresh, api.policy)))
    complete = api.snapshot("group", None)
    assert eligible_snapshot(complete, api.policy)["targets"] == []
    assert not needs_apply(complete, api.policy)
    api.issues[2]["body"] = "New reported behavior after grouping."
    assert (
        len(eligible_snapshot(api.snapshot("group", None), api.policy)["targets"]) == 4
    )


def test_hidden_receipt_cannot_be_closed_by_an_unmanaged_label() -> None:
    api = API()
    api.label(1, "edge-->visible", actor="maintainer")
    s = api.snapshot()
    apply(api.github(), api.policy, s, bundle(s))
    body = api.comments[1][0]["body"]
    assert body.count("-->") == 1
    assert "edge-->visible" in receipt(api)["before"]["labels"]
    assert "edge-->visible" in {x["name"] for x in api.issues[1]["labels"]}


def test_ambiguous_and_unparseable_authenticated_receipts_stop_safely() -> None:
    api = API()
    s = api.snapshot()
    apply(api.github(), api.policy, s, bundle(s))
    original = copy.deepcopy(api.comments[1][0])
    api.comments[1].append({**original, "id": original["id"] + 1})
    with pytest.raises(WriterError, match="Ambiguous"):
        eligible_snapshot(api.snapshot(), api.policy)
    api.comments[1].pop()
    api.comments[1][0]["body"] = RECEIPT_PREFIX + "broken json\n-->"
    with pytest.raises(WriterError, match="receipt"):
        eligible_snapshot(api.snapshot(), api.policy)


def test_partial_failure_reports_verified_operations_without_claiming_success() -> None:
    api = API()
    api.fail_completed_receipt = True
    s = api.snapshot()
    with pytest.raises(WriterError) as failure:
        apply(api.github(), api.policy, s, bundle(s))
    summary = failure.value.summary
    assert summary is not None
    assert summary["failed"] == 1 and summary["changed"] == 0
    assert summary["verified_operations"] > 0
    assert summary["uncertain_outcome"] is True
    assert "PRIVATE" not in json.dumps(summary)


def test_untrusted_bundle_authority_fields_cannot_reach_api() -> None:
    from scripts.issue_queue.proposals import ProposalError

    api = API()
    s = api.snapshot()
    bad = bundle(s)
    bad["decisions"][0]["close"] = True
    with pytest.raises(ProposalError):
        apply(api.github(), api.policy, s, bad)
    assert not api.writes
    assert apply(api.github(), api.policy, s, bundle(s))["changed"] == 1


def test_common_existing_parent_is_reused_even_when_new_parent_was_proposed() -> None:
    api = API(4)
    api.parents[1] = 4
    s = api.snapshot("group", None)
    apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=None)]))
    assert len(api.issues) == 4
    assert api.parents == {1: 4, 2: 4, 3: 4}
    assert not any(
        method == "POST" and path == "/issues" for method, path, _ in api.writes
    )


def test_parent_capacity_uses_fresh_children_and_allows_exact_limit() -> None:
    api = API(4)
    s = api.snapshot("group", None)
    for number in range(5, 105):
        api.add_issue(number)
        api.parents[number] = 4
    with pytest.raises(WriterError, match="capacity"):
        apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]))
    assert not api.writes
    for number in [102, 103, 104]:
        del api.parents[number]
    apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]))
    assert sum(parent == 4 for parent in api.parents.values()) == 100


def test_parent_depth_is_checked_before_any_intent_or_relationship_write() -> None:
    api = API(4)
    s = api.snapshot("group", None)
    current = 4
    for number in range(5, 12):
        api.add_issue(number)
        api.parents[current] = number
        current = number
    with pytest.raises(WriterError, match="deep"):
        apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]))
    assert not api.writes
    api.parents.clear()
    assert (
        apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]))[
            "changed"
        ]
        == 1
    )


def test_completed_receipt_requires_full_completion_and_final_fingerprint() -> None:
    api = API()
    s = api.snapshot()
    apply(api.github(), api.policy, s, bundle(s))
    valid = receipt(api)
    body = api.comments[1][0]["body"]
    changes: list[dict[str, Any]] = [{"fingerprint": ""}, {"completed": []}]
    for change in changes:
        invalid = {**valid, **change}
        api.comments[1][0]["body"] = RECEIPT_PREFIX + json.dumps(invalid) + "\n-->"
        with pytest.raises(WriterError, match="receipt"):
            eligible_snapshot(api.snapshot(), api.policy)
    api.comments[1][0]["body"] = body
    assert eligible_snapshot(api.snapshot(), api.policy)["targets"] == []


@pytest.mark.parametrize("changed", [False, True])
def test_pending_group_recovery_is_bound_to_its_original_policy(changed: bool) -> None:
    api = API(4)
    api.fail = ("POST", "/issues/4/sub_issues")
    s = api.snapshot("group", None)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]))
    if changed:
        api.policy["labels"]["area/ui"] = "An intentionally changed policy meaning."
    fresh = api.snapshot("group", None)
    before = len(api.writes)
    if changed:
        with pytest.raises(WriterError, match="policy"):
            apply(
                api.github(),
                api.policy,
                fresh,
                bundle(eligible_snapshot(fresh, api.policy)),
            )
        assert len(api.writes) == before and api.parents == {}
    else:
        assert (
            apply(
                api.github(),
                api.policy,
                fresh,
                bundle(eligible_snapshot(fresh, api.policy)),
            )["resumed"]
            == 1
        )
        assert api.parents == {1: 4, 2: 4, 3: 4}


@pytest.mark.parametrize("changed", [False, True])
def test_pending_duplicate_recovery_rechecks_reserved_comparison(changed: bool) -> None:
    api = API(2)
    duplicate = {
        "issue": 2,
        "rationale": "Both report the same build and missing control.",
        "evidence": ["issue:1", "issue:2"],
    }
    api.fail, api.fail_after = ("POST", "/issues/1/labels"), True
    s = api.snapshot()
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s, duplicates=[duplicate]))
    if changed:
        api.issues[2]["body"] = "Different behavior after a completed fix."
    fresh = api.snapshot()
    before = len(api.writes)
    if changed:
        with pytest.raises(WriterError, match="comparison.*reconciliation"):
            apply(
                api.github(),
                api.policy,
                fresh,
                bundle(eligible_snapshot(fresh, api.policy)),
            )
        assert len(api.writes) == before
        assert receipt(api)["status"] == "pending"
        assert api.comments[1][0]["body"].endswith(
            "Queue maintenance pending verification."
        )
    else:
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
        )
        assert receipt(api)["status"] == "completed"
        assert "#2" in api.comments[1][0]["body"]


@pytest.mark.parametrize("changed", [False, True])
def test_pending_existing_parent_recovery_rechecks_reserved_purpose(
    changed: bool,
) -> None:
    api = API(4)
    api.fail = ("POST", "/issues/4/sub_issues")
    s = api.snapshot("group", None)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s, groups=[group(parent=4)]))
    if changed:
        api.issues[4]["body"] = "Repurposed to track an unrelated maintenance request."
    fresh = api.snapshot("group", None)
    before = len(api.writes)
    if changed:
        with pytest.raises(WriterError, match="parent.*reconciliation"):
            apply(
                api.github(),
                api.policy,
                fresh,
                bundle(eligible_snapshot(fresh, api.policy)),
            )
        assert len(api.writes) == before and api.parents == {}
    else:
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
        )
        assert api.parents == {1: 4, 2: 4, 3: 4}


@pytest.mark.parametrize("kind", ["issue", "group"])
def test_pending_legacy_receipts_without_comparison_baselines_refuse(kind: str) -> None:
    api = API(4)
    if kind == "issue":
        api.fail = ("POST", "/issues/1/labels")
        s = api.snapshot()
        duplicate = {
            "issue": 2,
            "rationale": "Same affected build and control.",
            "evidence": ["issue:1", "issue:2"],
        }
        proposed = bundle(s, duplicates=[duplicate])
        missing = "duplicate_baselines"
    else:
        api.fail = ("POST", "/issues/4/sub_issues")
        s = api.snapshot("group", None)
        proposed = bundle(s, groups=[group(parent=4)])
        missing = "parent_baseline"
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, proposed)
    original = receipt(api, kind=kind)
    original.pop(missing, None)
    api.comments[1][0]["body"] = RECEIPT_PREFIX + json.dumps(original) + "\n-->"
    fresh = api.snapshot(
        "group" if kind == "group" else "event", None if kind == "group" else 1
    )
    before = len(api.writes)
    with pytest.raises(WriterError, match="receipt"):
        eligible_snapshot(fresh, api.policy)
    assert len(api.writes) == before


@pytest.mark.parametrize("kind", ["issue", "group"])
def test_pending_relationship_baselines_include_nonreceipt_conversation(
    kind: str,
) -> None:
    api = API(4)
    if kind == "issue":
        s = api.snapshot()
        api.fail = ("POST", "/issues/1/labels")
        duplicate = {
            "issue": 2,
            "rationale": "Same affected build and control.",
            "evidence": ["issue:1", "issue:2"],
        }
        proposed = bundle(s, duplicates=[duplicate])
        compared = 2
    else:
        s = api.snapshot("group", None)
        api.fail = ("POST", "/issues/4/sub_issues")
        proposed = bundle(s, groups=[group(parent=4)])
        compared = 4
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, proposed)
    api.comments[compared].append(
        {
            "id": 9999,
            "body": "Additional maintainer context changes this comparison.",
            "user": {"login": "maintainer", "type": "User"},
            "created_at": "2026-11-30T13:00:00Z",
        }
    )
    fresh = api.snapshot(
        "group" if kind == "group" else "event", None if kind == "group" else 1
    )
    before = len(api.writes)
    with pytest.raises(WriterError, match="reconciliation"):
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
        )
    assert len(api.writes) == before


def test_lost_parent_creation_cannot_adopt_a_repurposed_marker_match() -> None:
    api = API(3)
    api.fail, api.fail_after = ("POST", "/issues"), True
    s = api.snapshot("group", None)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s, groups=[group()]))
    # Keep the authentic marker, but change the newly created parent's purpose.
    api.issues[4]["body"] += "\nThis now tracks unrelated work."
    fresh = api.snapshot("group", None)
    before = len(api.writes)
    with pytest.raises(WriterError, match="parent changed.*reconciliation"):
        apply(
            api.github(),
            api.policy,
            fresh,
            bundle(eligible_snapshot(fresh, api.policy)),
        )
    assert len(api.writes) == before and api.parents == {} and len(api.issues) == 4


def _alter_new_parent(api: API, number: int, change: str | None) -> None:
    if change == "type":
        # No actor event: this case proves the requested-type guard independently.
        api.issues[number]["type"] = {"name": "Feature"}
    elif change == "label":
        # No actor event: this case proves the exact-label guard independently.
        api.issues[number]["labels"].append({"name": "area/ui"})
    elif change == "conversation":
        api.comments[number].append(
            {
                "id": 9001,
                "body": "Maintainer has additional review context.",
                "user": {"login": "maintainer", "type": "User"},
                "created_at": "2026-11-30T14:00:00Z",
            }
        )
    elif change == "history":
        # Final metadata equals the intended state: history must still be checked.
        api.label(number, "epic", actor="maintainer", remove=True)
        api.label(number, "epic", actor="maintainer")


@pytest.mark.parametrize("change", [None, "type", "label", "conversation", "history"])
def test_lost_creation_adopts_only_unchanged_intended_parent(
    change: str | None,
) -> None:
    api = API(3)
    api.fail, api.fail_after = ("POST", "/issues"), True
    s = api.snapshot("group", None)
    with pytest.raises(WriterError):
        apply(api.github(), api.policy, s, bundle(s, groups=[group()]))
    _alter_new_parent(api, 4, change)
    fresh = api.snapshot("group", None)
    before = len(api.writes)
    if change is not None:
        with pytest.raises(WriterError, match="parent.*reconciliation"):
            apply(
                api.github(),
                api.policy,
                fresh,
                bundle(eligible_snapshot(fresh, api.policy)),
            )
        assert len(api.writes) == before and api.parents == {} and len(api.issues) == 4
    else:
        assert (
            apply(
                api.github(),
                api.policy,
                fresh,
                bundle(eligible_snapshot(fresh, api.policy)),
            )["resumed"]
            == 1
        )
        assert api.parents == {1: 4, 2: 4, 3: 4} and len(api.issues) == 4


@pytest.mark.parametrize("change", [None, "type", "label", "conversation", "history"])
def test_successful_creation_checks_intended_metadata_before_adopting(
    change: str | None,
) -> None:
    class ChangedBeforeReadback(API):
        def __call__(
            self,
            method: str,
            url: str,
            headers: dict[str, str],
            payload: bytes | None,
            timeout: float,
        ) -> tuple[int, dict[str, str], bytes]:
            response = super().__call__(method, url, headers, payload, timeout)
            if (
                method == "POST"
                and urllib.parse.urlsplit(url).path == "/repos/example/project/issues"
            ):
                _alter_new_parent(self, max(self.issues), change)
            return response

    api = ChangedBeforeReadback(3)
    s = api.snapshot("group", None)
    if change is not None:
        with pytest.raises(WriterError, match="parent.*reconciliation"):
            apply(api.github(), api.policy, s, bundle(s, groups=[group()]))
        assert api.parents == {} and len(api.issues) == 4
        assert not any(
            method == "POST" and path.endswith("/sub_issues")
            for method, path, _ in api.writes
        )
    else:
        assert (
            apply(api.github(), api.policy, s, bundle(s, groups=[group()]))["changed"]
            == 1
        )
        assert api.parents == {1: 4, 2: 4, 3: 4} and len(api.issues) == 4
