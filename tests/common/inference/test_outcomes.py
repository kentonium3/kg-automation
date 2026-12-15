import dataclasses

import pytest

from scripts.common.inference.outcomes import (
    FAILED_CAUSES,
    SUBJECT_REF_RE,
    UNDECIDED_REASONS,
    Decided,
    Failed,
    Refused,
    Undecided,
)


@pytest.mark.parametrize("reason", UNDECIDED_REASONS)
def test_undecided_accepts_each_reason(reason):
    assert Undecided(reason=reason).escalate_to is None


def test_undecided_rejects_unknown_reason():
    with pytest.raises(ValueError):
        Undecided(reason="I think it's spam")


@pytest.mark.parametrize("cause", FAILED_CAUSES)
def test_failed_accepts_each_cause(cause):
    assert Failed(cause=cause).cause == cause


def test_failed_rejects_unknown_cause():
    with pytest.raises(ValueError):
        Failed(cause="boom")


def test_refused_only_budget_exhausted():
    assert Refused("budget_exhausted", "email", 2.9, 3.0).group == "email"
    with pytest.raises(ValueError):
        Refused("other", "email", 2.9, 3.0)


@pytest.mark.parametrize(
    "obj",
    [Decided(1), Undecided("other"), Failed("timeout"), Refused("budget_exhausted", "g", 0.0, 1.0)],
)
def test_outcomes_are_frozen(obj):
    field = dataclasses.fields(obj)[0].name
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(obj, field, "x")


@pytest.mark.parametrize("ref", ["gmail:18c2f0a1b2", "gmail:" + "a" * 8, "gmail:" + "0" * 32])
def test_subject_ref_accepts(ref):
    assert SUBJECT_REF_RE.match(ref)


@pytest.mark.parametrize(
    "ref",
    ["gmail:18C2F0A1B2", "gmail:", "gmail:" + "a" * 33, "gmail:abc", "imap:18c2f0a1b2", "gmail:18c2f0a1b2\n"],
)
def test_subject_ref_rejects(ref):
    assert not SUBJECT_REF_RE.match(ref)
