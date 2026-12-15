"""infer() orchestration: pre-admission errors, retry, budget, records, keys (WP07)."""

from __future__ import annotations

import json
import traceback
from itertools import count

import pytest
from tests.common.inference.seam_support import (
    KEY_BULK, KEY_EMAIL, SCHEMA, Emitter, FakeAdapter, envelope, journal_lines, make_cfg,
    result, seed_spend,
)

from scripts.common.alert_bus.model import AlertResult
from scripts.common.inference import (
    ConfigError, Decided, Failed, InvalidSubjectRefError, PromptTooLargeError, Refused,
    Undecided, UnknownFunctionError, infer,
)
from scripts.common.inference import seam as seam_mod
from scripts.common.inference.adapters.base import AdapterError
from scripts.common.inference.journal import Journal, JournalError, accounting_day_for, utc_now

REF = "gmail:0123456789abcdef"


@pytest.fixture
def env(tmp_path):
    state = tmp_path / "state"
    return {"cfg": make_cfg(tmp_path), "state": state, "emit": Emitter(), "tmp": tmp_path}


def run(env, adapter, function="email.classify", prompt="classify this", schema=SCHEMA,
        subject_ref=REF, **kw):
    return infer(
        function, prompt, schema, subject_ref, config=env["cfg"], adapter_factory=adapter.factory,
        emit=env["emit"], state_dir=env["state"], **kw,
    )


def settles(env):
    return [json.loads(x) for x in journal_lines(env["state"]) if '"kind": "settle"' in x]


def reserves(env):
    return [json.loads(x) for x in journal_lines(env["state"]) if '"kind": "reserve"' in x]


def test_decided_records_reserve_then_settle_and_sends_flat_envelope(env):
    ad = FakeAdapter(result(envelope("decided", {"label": "b"})))
    out = run(env, ad)
    assert out == Decided({"label": "b"})
    assert len(ad.calls) == 1
    wire = ad.calls[0]["json_schema"]
    assert "oneOf" not in wire and set(wire["required"]) == {"outcome", "decision", "reason"}
    assert ad.calls[0]["api_key"] == KEY_EMAIL
    (r,), (s,) = reserves(env), settles(env)
    assert (r["attempt"], r["function"], r["subject_ref"]) == (1, "email.classify", REF)
    assert (s["outcome"], s["input_tokens"], s["output_tokens"]) == ("decided", 100, 20)
    assert s["cost_usd"] == pytest.approx((100 * 1.0 + 20 * 5.0) / 1e6)
    assert env["emit"].alerts == []


def test_extraction_sends_caller_schema_and_never_undecided(env):
    ad = FakeAdapter(result({"label": "a"}))
    out = run(env, ad, "email.extract", subject_ref=None)
    assert out == Decided({"label": "a"})
    assert ad.calls[0]["json_schema"] == SCHEMA
    # an envelope-shaped reply is just a (wrong) extraction here, never Undecided
    ad2 = FakeAdapter(result(envelope("undecided", reason="other")), result(envelope("undecided", reason="other")))
    assert run(env, ad2, "email.extract", subject_ref=None) == Failed("schema_invalid")


@pytest.mark.parametrize("reason", ["ambiguous_intent", "body_truncated", "conflicting_signals",
                                    "unfamiliar_sender_pattern", "other"])
def test_undecided_carries_reason_and_escalate_to_but_never_follows_it(env, reason):
    ad = FakeAdapter(result(envelope("undecided", reason=reason)))
    out = run(env, ad, truncated=True)
    assert out == Undecided(reason, "email.classify_strong")
    assert len(ad.calls) == 1 and ad.calls[0]["model"] == "test-haiku"
    (s,) = settles(env)
    assert (s["outcome"], s["reason"], s["truncated"], s["escalate_to"]) == (
        "undecided", reason, True, "email.classify_strong")


# ---------------------------------------------------------- pre-admission


@pytest.mark.parametrize("kwargs,exc", [
    ({"function": "nope.fn"}, UnknownFunctionError),
    ({"function": None}, UnknownFunctionError),
    ({"subject_ref": "gmail:XYZ"}, InvalidSubjectRefError),
    ({"subject_ref": "gmail:0123456789abcdef\n"}, InvalidSubjectRefError),
    ({"subject_ref": 12345678}, InvalidSubjectRefError),
    ({"subject_ref": None}, InvalidSubjectRefError),  # required for email.* decision
    ({"schema": {"type": "nonsense"}}, ConfigError),
    ({"prompt": "x" * (96 * 1024 + 1)}, PromptTooLargeError),
    ({"prompt": 5}, ConfigError),
])
def test_pre_admission_errors_raise_with_nothing_journaled_or_sent(env, kwargs, exc):
    ad = FakeAdapter()
    with pytest.raises(exc):
        run(env, ad, **kwargs)
    assert ad.calls == []
    assert not (env["state"] / "journal").exists() or journal_lines(env["state"]) == []
    assert env["emit"].alerts == []


def test_prompt_at_limit_is_admitted(env):
    ad = FakeAdapter()
    assert isinstance(run(env, ad, prompt="x" * (96 * 1024)), Decided)


def test_missing_key_is_config_error_before_spend_with_clean_chain(env):
    (env["tmp"] / "key-email").unlink()
    ad = FakeAdapter()
    with pytest.raises(ConfigError) as ei:
        run(env, ad)
    assert str(ei.value) == "key_unavailable"
    assert ei.value.__cause__ is None and ei.value.__context__ is None
    assert ad.calls == [] and not (env["state"] / "journal").exists()


def test_adapter_factory_failure_is_clean_config_error(env):
    marker = "CONTENT-MARKER-seam1"

    def boom(_t, _b):
        raise RuntimeError(marker)

    with pytest.raises(ConfigError) as ei:
        infer("email.classify", "p", SCHEMA, REF, config=env["cfg"], adapter_factory=boom,
              emit=env["emit"], state_dir=env["state"])
    text = "".join(traceback.format_exception(ei.value)) + repr(ei.value)
    assert marker not in text and ei.value.__context__ is None


# --------------------------------------------------------------- retry


def test_invalid_then_valid_retries_once_with_second_reservation(env):
    ad = FakeAdapter(result(envelope("decided", {"label": "zzz"})), result(envelope("decided", {"label": "a"})))
    assert run(env, ad) == Decided({"label": "a"})
    assert [r["attempt"] for r in reserves(env)] == [1, 2]
    assert [(s["attempt"], s["outcome"], s["cause"]) for s in settles(env)] == [
        (1, "failed", "schema_invalid"), (2, "decided", None)]
    assert env["emit"].alerts == []  # a recovered retry is not a failed outcome


def test_not_json_first_attempt_takes_retry_path(env):
    ad = FakeAdapter(AdapterError("not_json"), result(envelope()))
    assert isinstance(run(env, ad), Decided) and len(ad.calls) == 2


def test_two_invalid_replies_fail_schema_invalid_with_one_alert(env):
    ad = FakeAdapter(*[result({"junk": 1})] * 4)
    assert run(env, ad) == Failed("schema_invalid")
    assert len(ad.calls) == 2
    assert run(env, ad) == Failed("schema_invalid")
    assert len(env["emit"].alerts) == 1  # once per function per day
    assert env["emit"].alerts[0].source == "inference-failure"


def test_retry_refused_when_second_reservation_exceeds_cap(env):
    # Tokens unknown -> settle charges the max (~0.00513). Cap fits one attempt, not two (reservation covers the whole request).
    cfg = make_cfg(env["tmp"], budgets={"email": {"daily_cap_usd": 0.015, "key_source": {
        "type": "file", "path": str(env["tmp"] / "key-email")}}})
    env["cfg"] = cfg
    ad = FakeAdapter(result({"junk": 1}, None, None))
    out = run(env, ad)
    assert isinstance(out, Refused) and out.group == "email" and out.cap_usd == 0.015
    assert len(ad.calls) == 1
    assert len(reserves(env)) == 1  # the refused retry wrote a refused entry, not a reserve
    assert [s["outcome"] for s in settles(env)] == ["failed", "refused"]
    assert [a.source for a in env["emit"].alerts] == ["inference-budget"]


def _clock(monkeypatch):
    t = [0.0]
    monkeypatch.setattr(seam_mod.time, "monotonic", lambda: t[0])
    return t


def test_deadline_bounds_retry_and_attempt_timeout(env, monkeypatch):
    t = _clock(monkeypatch)

    def slow_invalid():
        t[0] = 1000.0  # attempt 1 ran past the whole deadline
        return result({"junk": 1})

    ad = FakeAdapter(slow_invalid)
    assert run(env, ad) == Failed("schema_invalid")
    assert len(ad.calls) == 1 and ad.calls[0]["timeout_seconds"] == 60
    assert len(reserves(env)) == 1


def test_attempt_timeout_is_capped_by_remaining_deadline(env, monkeypatch):
    t = _clock(monkeypatch)

    def first():
        t[0] = 2 * 60 + 10 - 5.5  # 5.5s of the deadline left for attempt 2
        return result({"junk": 1})

    ad = FakeAdapter(first, result(envelope()))
    run(env, ad)
    assert [c["timeout_seconds"] for c in ad.calls] == [60, 5]


# ------------------------------------------------------------- failures


@pytest.mark.parametrize("raised,cause", [
    (AdapterError("timeout"), "timeout"),
    (AdapterError("provider_error"), "provider_error"),
    (RuntimeError("CONTENT-MARKER-xx"), "provider_error"),
])
def test_adapter_failures_map_to_fixed_cause_without_retry(env, raised, cause):
    ad = FakeAdapter(raised)
    assert run(env, ad) == Failed(cause)
    assert len(ad.calls) == 1
    (s,) = settles(env)
    assert (s["outcome"], s["cause"]) == ("failed", cause)
    # tokens unknown: the attempt is charged its reserved maximum
    assert s["cost_usd"] == pytest.approx(reserves(env)[0]["max_cost_usd"])
    assert len(env["emit"].alerts) == 1
    assert "CONTENT-MARKER" not in "".join(journal_lines(env["state"]))


def test_alert_failure_never_changes_outcome(env):
    env["emit"] = Emitter(RuntimeError("down"))
    assert run(env, FakeAdapter(AdapterError("timeout"))) == Failed("timeout")


def test_settle_write_failure_returns_record_write_failed_and_reservation_stays_open(env, monkeypatch):
    real = Journal.append

    def flaky(self, entry, *, accounting_day, **kw):
        if entry["kind"] == "settle":
            raise JournalError("write_failed")
        return real(self, entry, accounting_day=accounting_day, **kw)

    monkeypatch.setattr(Journal, "append", flaky)
    ad = FakeAdapter(result(envelope()))
    assert run(env, ad) == Failed("record_write_failed")
    assert len(ad.calls) == 1  # no retry after a record failure
    monkeypatch.setattr(Journal, "append", real)
    (r,) = reserves(env)
    assert settles(env) == []
    day = accounting_day_for(utc_now())
    assert Journal(env["state"]).spent("email", day) == pytest.approx(r["max_cost_usd"])
    assert len(env["emit"].alerts) == 1


def test_reserve_write_failure_means_no_provider_call(env, monkeypatch):
    def broken(self, entry, *, accounting_day, **kw):
        raise JournalError("write_failed")

    monkeypatch.setattr(Journal, "append", broken)
    ad = FakeAdapter()
    assert run(env, ad) == Failed("record_write_failed")
    assert ad.calls == []


# ---------------------------------------------------------------- budget


def test_refusal_makes_no_call_and_alerts_once_across_many_refusals(env):
    seed_spend(env["state"], "email", 3.0)
    ad = FakeAdapter()
    out = run(env, ad)
    assert out == Refused("budget_exhausted", "email", 3.0, 3.0)
    assert ad.calls == []
    for _ in range(5):
        assert isinstance(run(env, ad), Refused)
    assert ad.calls == []
    assert len(env["emit"].alerts) == 1
    refused = [s for s in settles(env) if s["outcome"] == "refused"]
    assert len(refused) == 6 and all(s["attempt"] == 0 for s in refused)


def test_undelivered_budget_alert_retried_at_most_three_times(env):
    seed_spend(env["state"], "email", 3.0)
    env["emit"] = Emitter(*[AlertResult(ok=False)] * 10)
    for _ in range(6):
        run(env, FakeAdapter())
    assert len(env["emit"].alerts) == 3


def test_local_provider_past_cap_succeeds_at_zero_cost_with_no_key(env):
    seed_spend(env["state"], "email", 3.0)
    ad = FakeAdapter(result(envelope()))
    assert isinstance(run(env, ad, "local.classify"), Decided)
    assert ad.calls[0]["api_key"] is None
    assert settles(env)[-1]["cost_usd"] == 0


def test_keys_follow_budget_group(env):
    ad = FakeAdapter(result({"label": "a"}), result(envelope()))
    run(env, ad, "bulk.summarise", subject_ref=None)
    run(env, ad, "email.classify")
    assert [c["api_key"] for c in ad.calls] == [KEY_BULK, KEY_EMAIL]


def test_smoke_function_uses_smoke_group_and_email_key_file(env):
    ad = FakeAdapter(result(envelope("decided", {"echo": "ok"})))
    out = run(env, ad, "smoke.echo", subject_ref=None,
              schema={"type": "object", "required": ["echo"], "properties": {"echo": {"enum": ["ok"]}},
                      "additionalProperties": False})
    assert out == Decided({"echo": "ok"}) and ad.calls[0]["api_key"] == KEY_EMAIL
    assert reserves(env)[0]["budget_group"] == "smoke"


# ---------------------------------------------------------- 20-call mix


def test_twenty_call_mix_and_undecided_view(env):
    n = count(1)

    def ref():
        return f"gmail:{next(n):08x}"

    reasons = ["ambiguous_intent", "body_truncated", "conflicting_signals",
               "unfamiliar_sender_pattern", "other", "other"]
    outcomes: list = []
    undecided_refs: dict[str, str] = {}
    for _ in range(9):
        outcomes.append(run(env, FakeAdapter(result(envelope())), subject_ref=ref()))
    for reason in reasons:
        r = ref()
        undecided_refs[r] = reason
        outcomes.append(run(env, FakeAdapter(result(envelope("undecided", reason=reason))), subject_ref=r))
    outcomes.append(run(env, FakeAdapter(AdapterError("timeout")), subject_ref=ref()))
    outcomes.append(run(env, FakeAdapter(AdapterError("provider_error")), subject_ref=ref()))
    outcomes.append(run(env, FakeAdapter(result({"x": 1}), result({"x": 2})), subject_ref=ref()))
    seed_spend(env["state"], "email", 3.0)
    for _ in range(2):
        outcomes.append(run(env, FakeAdapter(), subject_ref=ref()))
    kinds = [type(o).__name__ for o in outcomes]
    assert kinds == ["Decided"] * 9 + ["Undecided"] * 6 + ["Failed"] * 3 + ["Refused"] * 2
    assert len(kinds) == 20
    today = accounting_day_for(utc_now())
    rows = Journal(env["state"]).undecided(today, today)
    assert len(rows) == 6
    assert {r["subject_ref"]: r["reason"] for r in rows} == undecided_refs
    assert len({r["call_id"] for r in rows}) == 6


# ------------------------------------------- deadline under real lock contention

import subprocess
import sys
import time

_HOLDER = (
    "import fcntl,os,sys,time;"
    "fd=os.open(sys.argv[1],os.O_RDWR|os.O_CREAT,0o640);"
    "fcntl.flock(fd,fcntl.LOCK_EX);print('held',flush=True);time.sleep(float(sys.argv[2]))"
)


def hold_lock(state, seconds):
    """A separate process holding the journal flock; returns once it holds it."""
    (state / "journal").mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([sys.executable, "-c", _HOLDER, str(state / "journal" / ".lock"), str(seconds)],
                            stdout=subprocess.PIPE, text=True)
    assert proc.stdout.readline().strip() == "held"
    return proc


def test_deadline_bounds_admission_and_settle_under_real_lock_contention(env):
    """timeout=1 -> contract 2*1+10 = 12s. Lock held ~6.3s before admission, then again at settle.

    Before the fix each wait passed its own 10s limit and infer() returned after ~12.6s.
    """
    env["cfg"] = make_cfg(env["tmp"], functions={"email.classify": {"timeout_seconds": 1}})
    state = env["state"]
    holders = [hold_lock(state, 6.3)]

    def second_hold():
        holders.append(hold_lock(state, 60))
        return result(envelope())

    ad = FakeAdapter(second_hold)
    start = time.monotonic()
    try:
        out = run(env, ad)
        elapsed = time.monotonic() - start
        assert len(ad.calls) == 1 and len(holders) == 2  # both phases really contended
        assert out == Failed("record_write_failed")  # settle missed the lock
        assert elapsed < 2 * 1 + 10 + 0.5, elapsed
        assert elapsed > 6.0  # positive control: admission really waited
        (r,) = reserves(env)
        assert settles(env) == []
        assert Journal(state).spent("email", accounting_day_for(utc_now())) == pytest.approx(r["max_cost_usd"])
        assert env["emit"].alerts == []  # no time left: alert skipped, outcome unchanged
    finally:
        for h in holders:
            h.kill()
            h.wait()


def test_admission_lock_wait_is_bounded_and_no_provider_call(env):
    env["cfg"] = make_cfg(env["tmp"], functions={"email.classify": {"timeout_seconds": 1}})
    holder = hold_lock(env["state"], 60)
    ad = FakeAdapter()
    start = time.monotonic()
    try:
        out = run(env, ad)
        elapsed = time.monotonic() - start
    finally:
        holder.kill()
        holder.wait()
    assert out == Failed("record_write_failed") and ad.calls == []
    assert 9.5 < elapsed < 12.5


# ---------------------- deadline with the DEFAULT production emitter (alert ledger lock)


@pytest.fixture
def prod_emitter(env, monkeypatch):
    """Default emit path (alert_bus emit -> deliver -> record_alert); only curl is faked."""
    from scripts.common.alert_bus import delivery

    ledger = env["tmp"] / "ledger"
    monkeypatch.setenv("FELIX_ALERT_LEDGER_DIR", str(ledger))
    monkeypatch.setenv("FELIX_ALERT_NTFY_TOPIC", "test-topic-not-real")
    sent: list[list[str]] = []

    def fake_run(argv, **kw):
        sent.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(delivery.subprocess, "run", fake_run)
    env["emit"] = None  # -> alerts._default_emit
    env["ledger"] = ledger
    env["sent"] = sent
    env["cfg"] = make_cfg(env["tmp"], functions={"email.classify": {"timeout_seconds": 1}})
    seed_spend(env["state"], "email", 3.0)
    return env


def _ledger_file(env):
    day = utc_now().strftime("%Y-%m-%d")
    return env["ledger"] / f"{day}.jsonl"


def test_default_emitter_positive_control_delivers_and_records(prod_emitter):
    env = prod_emitter
    assert isinstance(run(env, FakeAdapter()), Refused)
    assert len(env["sent"]) == 1  # the fake transport saw the alert
    assert "inference-budget" in _ledger_file(env).read_text()  # and the real ledger recorded it


def test_default_emitter_blocked_on_alert_ledger_lock_cannot_exceed_deadline(prod_emitter, capsys):
    env = prod_emitter
    ledger_file = _ledger_file(env)
    ledger_file.parent.mkdir(parents=True, exist_ok=True)
    ledger_file.touch()
    holder = subprocess.Popen([sys.executable, "-c", _HOLDER, str(ledger_file), "60"],
                              stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        ad = FakeAdapter()
        start = time.monotonic()
        out = run(env, ad)
        elapsed = time.monotonic() - start
        assert isinstance(out, Refused) and ad.calls == []  # outcome unchanged
        assert 11 < elapsed < 2 * 1 + 10 + 0.5, elapsed  # waited for the alert, then gave up
        assert len(env["sent"]) == 1  # the emitter really ran and really blocked afterwards
    finally:
        holder.kill()
        holder.wait()
    time.sleep(0.3)  # let the abandoned thread finish now the lock is free
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


# ------------------------------------------------- full-request reservation


def _big_schema(target_bytes: int):
    props = {f"field_{i:04d}": {"type": "string", "enum": ["a", "b"]} for i in range(target_bytes // 50)}
    return {"type": "object", "properties": props, "additionalProperties": False}


def test_large_schema_tiny_prompt_with_little_budget_left_is_refused_not_admitted(env):
    schema = _big_schema(13_000)
    assert 12_000 < len(json.dumps(schema)) < 16_000
    seed_spend(env["state"], "email", 3.0 - 0.0006)
    ad = FakeAdapter()
    out = run(env, ad, prompt="x" * 22, schema=schema)
    assert isinstance(out, Refused) and ad.calls == []
    assert len(reserves(env)) == 1  # only the seed reserve; the refused request reserved nothing
    # Attribution survives the refusal.
    refused = [s for s in settles(env) if s["outcome"] == "refused"]
    assert refused[0]["function"] == "email.classify" and refused[0]["budget_group"] == "email"


def test_large_schema_is_admitted_with_room_and_reserve_covers_max_usage(env):
    schema = _big_schema(13_000)  # positive control for the refusal above: same request, enough cap
    ad = FakeAdapter(result({"outcome": "decided", "decision": {}, "reason": None}, 6000, 20))
    out = run(env, ad, prompt="x" * 22, schema=schema)
    assert isinstance(out, Decided) and len(ad.calls) == 1
    reserved = reserves(env)[0]["max_cost_usd"]
    schema_bytes = len(json.dumps(ad.calls[0]["json_schema"]).encode())
    assert reserved >= (22 + 2 * schema_bytes) / 1e6 * 1.0  # >= tokens-as-bytes ceiling for input
    assert settles(env)[0]["cost_usd"] <= reserved


def test_schema_over_32kib_is_refused_before_admission(env):
    ad = FakeAdapter()
    with pytest.raises(ConfigError, match="schema_too_large"):
        run(env, ad, schema=_big_schema(40_000))
    assert ad.calls == [] and not (env["state"] / "journal").exists()
    run(env, FakeAdapter(), schema=_big_schema(30_000))  # positive control: under the limit
