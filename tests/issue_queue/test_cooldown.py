"""Finite rejection suppression is not a successful issue-review receipt."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

from scripts.issue_queue.cooldown import (
    empty_state,
    sanitize_state,
    suppressed_targets,
    update_state,
)

NOW = datetime(2026, 12, 10, 18, tzinfo=timezone.utc)
REPO = "example/project"
POLICY = "a" * 64
FINGERPRINT = "b" * 64


def snapshot(*, when=NOW, policy=POLICY, fingerprint=FINGERPRINT, mode="catchup"):
    return {
        "repository": REPO,
        "policy_hash": policy,
        "generated_at": when.isoformat(),
        "mode": mode,
        "targets": [{"number": 1, "fingerprint": fingerprint}],
    }


def failure():
    return {"issue": 1, "error_code": "proposal_evidence_invalid", "stage": "classify"}


def state():
    return update_state(empty_state(REPO), snapshot(), [failure()], [])


def test_exhausted_rejection_is_finite_and_does_not_mutate_inputs():
    original = state()
    before = copy.deepcopy(original)
    assert suppressed_targets(original, snapshot()) == {1}
    assert suppressed_targets(original, snapshot(when=NOW + timedelta(hours=71, minutes=59))) == {1}
    assert suppressed_targets(original, snapshot(when=NOW + timedelta(hours=72))) == set()
    assert suppressed_targets(original, snapshot(when=NOW - timedelta(seconds=1))) == set()
    assert original == before
    record = original["records"][0]
    assert set(record) == {"issue", "policy_hash", "fingerprint", "checked_at", "error_code", "stage", "context_hash"}
    assert record["context_hash"] is None
    assert "status" not in record and "rationale" not in record and "receipt" not in record


def test_changed_evidence_policy_repository_and_group_are_not_suppressed():
    cached = state()
    assert suppressed_targets(cached, snapshot(fingerprint="c" * 64)) == set()
    assert suppressed_targets(cached, snapshot(policy="d" * 64)) == set()
    other_repo = snapshot() | {"repository": "other/project"}
    assert suppressed_targets(cached, other_repo) == set()
    assert suppressed_targets(cached, snapshot(mode="group")) == set()


def test_sanitizer_ignores_malformed_future_and_expired_entries():
    base = state()
    invalid_values = [None, [], {"version": True}, base | {"repository": "other/project"}, base | {"unknown": "private"}]
    for value in invalid_values:
        assert sanitize_state(value, REPO, NOW) == empty_state(REPO)
    for change in (
        {"issue": True}, {"issue": -1}, {"policy_hash": "bad"},
        {"fingerprint": "bad"}, {"checked_at": "not a timestamp"},
        {"checked_at": NOW.replace(tzinfo=None).isoformat()},
        {"checked_at": (NOW + timedelta(seconds=1)).isoformat()},
        {"checked_at": (NOW - timedelta(hours=72)).isoformat()},
        {"error_code": "provider_token_private"}, {"stage": "group"},
        {"rationale": "private model output"}, {"context_hash": "a" * 64},
    ):
        bad = copy.deepcopy(base)
        bad["records"][0].update(change)
        assert sanitize_state(bad, REPO, NOW) == empty_state(REPO)


def test_success_clears_rejection_and_expired_state_is_pruned():
    assert update_state(state(), snapshot(), [], [1]) == empty_state(REPO)
    later = snapshot(when=NOW + timedelta(hours=72))
    assert update_state(state(), later, [], []) == empty_state(REPO)
    changed = snapshot(fingerprint="c" * 64)
    updated = update_state(state(), changed, [failure()], [])
    assert updated["records"][0]["fingerprint"] == "c" * 64
    assert suppressed_targets(updated, changed) == {1}


def test_only_collected_targets_and_safe_exhausted_errors_create_records():
    for rejected in (
        failure() | {"issue": 2}, failure() | {"error_code": "auth_failed"},
        failure() | {"stage": "group"}, failure() | {"extra": "private"},
    ):
        assert update_state(empty_state(REPO), snapshot(), [rejected], []) == empty_state(REPO)
    assert update_state(empty_state(REPO), snapshot(), [failure()], [1]) == empty_state(REPO)


def test_checkpoint_bound_and_duplicate_entries_cannot_extend_suppression():
    cached = state()
    duplicate = copy.deepcopy(cached)
    duplicate["records"].append(copy.deepcopy(duplicate["records"][0]))
    assert suppressed_targets(duplicate, snapshot()) == set()
    too_many = copy.deepcopy(cached)
    too_many["records"] *= 501
    assert sanitize_state(too_many, REPO, NOW) == empty_state(REPO)


def test_organizer_comparison_changes_invalidate_only_organizer_rejection():
    original = snapshot() | {"candidates": [{"number": 2, "title": "Original"}], "completeness": {"open": True}}
    organized = update_state(empty_state(REPO), original, [failure() | {"stage": "organize"}], [])
    classified = update_state(empty_state(REPO), original, [failure()], [])
    assert suppressed_targets(organized, original) == {1}
    for changed in (
        original | {"candidates": [{"number": 2, "title": "Updated"}]},
        original | {"completeness": {"open": False}},
    ):
        assert suppressed_targets(organized, changed) == set()
        assert suppressed_targets(classified, changed) == {1}
