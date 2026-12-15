import json
import multiprocessing
import os
import stat
import time
import traceback
from datetime import datetime, timedelta, timezone

import pytest

from scripts.common.inference.journal import (
    Journal,
    JournalError,
    new_call_id,
    refused_entry,
    reserve_entry,
    validate_entry,
    settle_entry,
)

NOW = datetime(2026, 12, 15, 23, 59, 0, tzinfo=timezone.utc)
DAY = "2026-12-15"
MARK = "SECRET-BODY-MARKER"


def reserve(call_id=None, attempt=1, group="email", cost=0.5, fn="email.classify", ref="gmail:abcdef0123"):
    return reserve_entry(call_id or new_call_id(NOW), attempt, DAY, fn, "anthropic", "test-haiku", group, cost, ref, now=NOW)


def settle(call_id, attempt=1, cost=0.1, outcome="decided", reason=None, cause=None):
    return settle_entry(
        call_id, attempt, {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": None, "cache_write_tokens": 0},
        cost, outcome, cause, reason, False, None, now=NOW,
    )


def test_call_id_is_sortable_ulid():
    a = new_call_id(NOW)
    b = new_call_id(NOW + timedelta(milliseconds=5))
    assert len(a) == 26 and a < b


def test_entry_shapes_exact():
    r = reserve("0" * 26)
    assert set(r) == {"kind", "ts", "call_id", "attempt", "accounting_day", "function", "provider",
                      "model", "budget_group", "max_cost_usd", "subject_ref"}
    s = settle("0" * 26)
    assert set(s) == {"kind", "ts", "call_id", "attempt", "input_tokens", "output_tokens",
                      "cache_read_tokens", "cache_write_tokens", "cost_usd", "outcome", "cause",
                      "reason", "truncated", "escalate_to"}
    f = refused_entry("0" * 26, "email.classify", "anthropic", "test-haiku", "email", now=NOW)
    assert (f["attempt"], f["outcome"], f["cause"], f["cost_usd"]) == (0, "refused", "budget_exhausted", 0.0)


@pytest.mark.parametrize("mutate", [
    lambda e: e.update(extra="x"),
    lambda e: e.update(function=MARK),
    lambda e: e.update(model="has space " + MARK),
    lambda e: e.update(subject_ref="gmail:XYZ"),
    lambda e: e.update(subject_ref="gmail:abcdef01\n"),
    lambda e: e.update(max_cost_usd=float("nan")),
    lambda e: e.update(max_cost_usd=float("inf")),
    lambda e: e.update(max_cost_usd=-1),
    lambda e: e.update(attempt=3),
    lambda e: e.update(attempt=True),
    lambda e: e.update(call_id="not-a-ulid"),
    lambda e: e.pop("model"),
])
def test_reserve_rejects_bad_entries(tmp_path, mutate):
    j = Journal(tmp_path)
    e = reserve()
    j.append(e, accounting_day=DAY)  # positive control: unmutated is valid
    mutate(e)
    with pytest.raises(JournalError) as exc:
        j.append(e, accounting_day=DAY)
    assert exc.value.code == "invalid_entry"
    assert exc.value.__cause__ is None and exc.value.__context__ is None
    assert MARK not in "".join(traceback.format_exception(exc.value)) + repr(exc.value)


@pytest.mark.parametrize("mutate", [
    lambda e: e.update(reason=MARK),
    lambda e: e.update(cause=MARK),
    lambda e: e.update(outcome="refused"),
    lambda e: e.update(cost_usd=float("nan")),
    lambda e: e.update(input_tokens=-1),
    lambda e: e.update(truncated="yes"),
    lambda e: e.update(escalate_to=MARK),
    lambda e: e.update(attempt=0),
])
def test_settle_rejects_bad_entries(tmp_path, mutate):
    j = Journal(tmp_path)
    cid = new_call_id(NOW)
    e = settle(cid)
    j.append(e, accounting_day=DAY)
    mutate(e)
    with pytest.raises(JournalError):
        j.append(e, accounting_day=DAY)


def _disk_text(tmp_path):
    files = list((tmp_path / "journal").glob("*.jsonl"))
    return files, "".join(p.read_text() for p in files)


def test_free_text_never_reaches_disk(tmp_path):
    j = Journal(tmp_path)
    j.append(reserve(), accounting_day=DAY)  # journal exists and holds a valid line
    files, text = _disk_text(tmp_path)
    assert files and text
    bad = reserve()
    bad["function"] = MARK
    with pytest.raises(JournalError):
        j.append(bad, accounting_day=DAY)
    assert MARK not in _disk_text(tmp_path)[1]
    # positive control: the scanner does see a planted marker
    files[0].write_text(text + MARK + "\n")
    assert MARK in _disk_text(tmp_path)[1]


def test_overflow_numbers_are_invalid_data_not_crashes(tmp_path):
    j = Journal(tmp_path)
    cid = new_call_id(NOW)
    j.append(reserve(cid), accounting_day=DAY)
    big = reserve(new_call_id(NOW))
    big["max_cost_usd"] = 10**400
    with pytest.raises(JournalError) as exc:
        j.append(big, accounting_day=DAY)
    assert exc.value.code == "invalid_entry"
    p = tmp_path / "journal" / f"{DAY}.jsonl"
    line = json.loads(p.read_text().splitlines()[0])
    line["max_cost_usd"] = 10**400
    p.write_text(p.read_text() + json.dumps(line) + "\n")
    assert j.usage(DAY).corrupt_lines == 1  # skipped and counted, no OverflowError
    assert j.undecided(DAY, DAY).corrupt_lines == 1
    assert j.spent("email", DAY) == pytest.approx(0.5)
    with pytest.raises(JournalError) as exc:
        j.spent_checked("email", DAY)
    assert exc.value.code == "journal_corrupt"


def test_reserve_day_must_match_file_day(tmp_path):
    with pytest.raises(JournalError):
        Journal(tmp_path).append(reserve(), accounting_day="2026-12-16")


def test_file_mode_0640_and_sorted_line(tmp_path):
    old = os.umask(0o022)
    try:
        j = Journal(tmp_path)
        j.append(reserve(), accounting_day=DAY)
    finally:
        os.umask(old)
    p = tmp_path / "journal" / f"{DAY}.jsonl"
    assert stat.S_IMODE(p.stat().st_mode) == 0o640
    line = p.read_text().splitlines()[0]
    assert list(json.loads(line)) == sorted(json.loads(line))


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores dir modes")
def test_write_failed_when_dir_read_only(tmp_path):
    j = Journal(tmp_path)
    j.append(reserve(), accounting_day="2026-12-15")
    d = tmp_path / "journal"
    (d / "2026-12-15.jsonl").rename(d / "x.tmp")
    os.chmod(d, 0o500)
    try:
        with pytest.raises(JournalError) as exc:
            j.append(reserve(), accounting_day=DAY)  # new day file cannot be created

        assert exc.value.code == "write_failed"
    finally:
        os.chmod(d, 0o750)
    # positive control: writable again
    j.append(reserve(), accounting_day=DAY)


def _hold(state, ready, release):
    j = Journal(state)
    with j.locked():
        ready.set()
        release.wait(20)


def test_lock_timeout_with_real_process(tmp_path):
    ready, release = multiprocessing.Event(), multiprocessing.Event()
    p = multiprocessing.Process(target=_hold, args=(tmp_path, ready, release))
    p.start()
    try:
        assert ready.wait(10)
        j = Journal(tmp_path)
        t0 = time.monotonic()
        with pytest.raises(JournalError) as exc:
            with j.locked(timeout=0.3):
                pass
        assert exc.value.code == "lock_timeout" and time.monotonic() - t0 < 5
        with pytest.raises(JournalError):
            j.append(reserve(), accounting_day=DAY)  # would take default 10s otherwise
    finally:
        release.set()
        p.join(10)
    with Journal(tmp_path).locked(timeout=1):  # positive control: free after release
        pass


def test_locked_is_reentrant_and_releases(tmp_path):
    j = Journal(tmp_path)
    with j.locked():
        with j.locked():
            j.append(reserve(), accounting_day=DAY)
    with Journal(tmp_path).locked(timeout=0.5):
        pass


def test_retention(tmp_path):
    j = Journal(tmp_path)
    (tmp_path / "journal").mkdir()
    (tmp_path / "alerts").mkdir()
    today = NOW.date()
    names = {
        "journal/%s.jsonl" % (today - timedelta(days=366)): False,
        "journal/%s.jsonl" % (today - timedelta(days=365)): True,
        "alerts/%s.json" % (today - timedelta(days=31)): False,
        "alerts/%s.json" % (today - timedelta(days=30)): True,
        "journal/notes.jsonl": True,
    }
    for n in names:
        (tmp_path / n).write_text("")
    j.prune(NOW)
    for n, kept in names.items():
        assert (tmp_path / n).exists() is kept, n


def test_append_triggers_prune_once(tmp_path):
    (tmp_path / "journal").mkdir()
    old = tmp_path / "journal" / "2020-01-01.jsonl"
    old.write_text("")
    j = Journal(tmp_path)
    j.append(reserve(), accounting_day=DAY)
    assert not old.exists()


def test_settle_after_midnight_goes_to_reservation_day(tmp_path):
    j = Journal(tmp_path)
    cid = new_call_id(NOW)
    j.append(reserve(cid), accounting_day=DAY)
    j.append(settle(cid), accounting_day=DAY)
    assert not (tmp_path / "journal" / "2026-12-16.jsonl").exists()
    assert len((tmp_path / "journal" / f"{DAY}.jsonl").read_text().splitlines()) == 2
    assert j.spent("email", DAY) == pytest.approx(0.1)


def test_spent_orphan_counts_max_and_group_scoped(tmp_path):
    j = Journal(tmp_path)
    a, b, c = (new_call_id(NOW) for _ in range(3))
    j.append(reserve(a, cost=0.5), accounting_day=DAY)          # orphan -> 0.5
    j.append(reserve(b, cost=0.5), accounting_day=DAY)
    j.append(settle(b, cost=0.2), accounting_day=DAY)           # settled -> 0.2
    j.append(reserve(c, group="smoke", cost=0.04), accounting_day=DAY)
    j.append(refused_entry(new_call_id(NOW), "email.classify", "anthropic", "test-haiku", "email", now=NOW), accounting_day=DAY)
    assert j.spent("email", DAY) == pytest.approx(0.7)
    assert j.spent("smoke", DAY) == pytest.approx(0.04)
    assert j.spent("email", "2026-12-14") == 0.0


def test_usage_and_undecided_views(tmp_path):
    j = Journal(tmp_path)
    ids = [new_call_id(NOW) for _ in range(3)]
    j.append(reserve(ids[0], fn="email.classify"), accounting_day=DAY)
    j.append(settle(ids[0], outcome="undecided", reason="ambiguous_intent"), accounting_day=DAY)
    j.append(reserve(ids[1], fn="email.extract"), accounting_day=DAY)
    j.append(settle(ids[1], outcome="undecided", reason="other"), accounting_day=DAY)
    j.append(reserve(ids[2], fn="email.classify"), accounting_day=DAY)
    j.append(settle(ids[2], outcome="decided"), accounting_day=DAY)
    assert len(j.usage(DAY)) == 3
    assert len(j.usage(DAY, group="smoke")) == 0
    u = j.undecided(DAY, DAY)
    assert len(u) == 2 and u[0]["subject_ref"] == "gmail:abcdef0123" and u[0]["function"]
    assert [r["call_id"] for r in j.undecided(DAY, DAY, function="email.extract")] == [ids[1]]
    assert [r["call_id"] for r in j.undecided(DAY, DAY, reason="ambiguous_intent")] == [ids[0]]
    assert len(j.undecided(DAY, DAY, model="test-haiku")) == 2
    assert j.undecided(DAY, DAY, model="other-model") == []
    assert j.undecided("2026-12-16", "2026-12-17") == []
    assert len(j.undecided("2026-12-14", "2026-12-16")) == 2


def test_corrupt_lines_skipped_counted_and_strict_fails(tmp_path):
    j = Journal(tmp_path)
    cid = new_call_id(NOW)
    j.append(reserve(cid, cost=0.5), accounting_day=DAY)
    j.append(settle(cid, outcome="undecided", reason="other"), accounting_day=DAY)
    p = tmp_path / "journal" / f"{DAY}.jsonl"
    good = p.read_text()
    assert j.undecided(DAY, DAY).corrupt_lines == 0 and j.spent_checked("email", DAY) > 0
    p.write_text(good + "{not json\n" + '{"kind":"reserve","max_cost_usd":NaN}\n' + '{"kind":"settle"}\n')
    res = j.undecided(DAY, DAY)
    assert len(res) == 1 and res.corrupt_lines == 3
    assert j.usage(DAY).corrupt_lines == 3
    assert j.spent("email", DAY) == pytest.approx(0.1)
    with pytest.raises(JournalError) as exc:
        j.spent_checked("email", DAY)
    assert exc.value.code == "journal_corrupt"


def test_torn_tail_is_corrupt_and_not_glued(tmp_path):
    j = Journal(tmp_path)
    j.append(reserve(), accounting_day=DAY)
    p = tmp_path / "journal" / f"{DAY}.jsonl"
    p.write_text(p.read_text() + '{"kind": "res')
    assert j.read_day(DAY).corrupt_lines == 1
    j.append(reserve(), accounting_day=DAY)
    r = j.read_day(DAY)
    assert len(r.entries) == 2 and r.corrupt_lines == 1


def test_orphan_settle_counts_as_corrupt(tmp_path):
    j = Journal(tmp_path)
    j.append(settle(new_call_id(NOW)), accounting_day=DAY)
    assert j.read_day(DAY).corrupt_lines == 1


def test_refused_entry_carries_closed_attribution_and_costs_nothing(tmp_path):
    f = refused_entry("0" * 26, "email.classify", "anthropic", "test-haiku", "email", now=NOW)
    assert (f["function"], f["provider"], f["model"], f["budget_group"]) == (
        "email.classify", "anthropic", "test-haiku", "email")
    assert validate_entry(f) == "settle" and f["cost_usd"] == 0.0
    j = Journal(tmp_path)
    j.append(f, accounting_day=DAY)
    assert j.spent("email", DAY) == 0.0  # refusal is never spend
    assert [r["function"] for r in j.refusals(DAY)] == ["email.classify"]
    assert len(j.refusals(DAY, group="smoke")) == 0  # positive control: group filter works
    assert len(j.usage(DAY)) == 0


@pytest.mark.parametrize("field", ["function", "provider", "model", "budget_group"])
def test_refused_attribution_rejects_free_text(field):
    f = refused_entry("0" * 26, "email.classify", "anthropic", "test-haiku", "email", now=NOW)
    f[field] = "has space " + MARK
    with pytest.raises(JournalError):
        validate_entry(f)


def test_attribution_only_on_refused_and_all_four_or_none():
    f = refused_entry("0" * 26, "email.classify", "anthropic", "test-haiku", "email", now=NOW)
    partial = {k: v for k, v in f.items() if k != "model"}
    with pytest.raises(JournalError):
        validate_entry(partial)
    s = settle("0" * 26)
    s.update(function="email.classify", provider="p", model="m", budget_group="email")
    with pytest.raises(JournalError):
        validate_entry(s)


def test_old_shape_refused_entry_still_parses_and_is_unattributed(tmp_path):
    from scripts.common.inference.journal import settle_entry
    old = settle_entry("0" * 26, 0, None, 0.0, "refused", "budget_exhausted", None, False, None, now=NOW)
    assert validate_entry(old) == "settle"
    j = Journal(tmp_path)
    j.append(old, accounting_day=DAY)
    read = j.read_day(DAY)
    assert read.corrupt_lines == 0 and len(read.entries) == 1
    assert len(j.refusals(DAY)) == 0
