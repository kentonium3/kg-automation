import multiprocessing
from datetime import datetime, timezone

import pytest

from scripts.common.inference.budget import (
    MAX_PROMPT_BYTES,
    Admitted,
    PromptTooLargeError,
    RefusedInfo,
    admit,
    max_cost_usd,
    settle,
)
from scripts.common.inference.config import load_config
from scripts.common.inference.journal import Journal, JournalError, new_call_id
from tests.common.inference.conftest import tmp_config

NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
DAY = "2026-12-15"


@pytest.fixture
def cfg(tmp_path):
    return load_config(tmp_config(tmp_path))


def test_max_cost_formula(cfg):
    fn, price = cfg.functions["email.classify"], cfg.prices["test-haiku"]
    got = max_cost_usd(fn, price, 3000, False)
    assert got == pytest.approx(1000 / 1e6 * 1.0 + 1024 / 1e6 * 5.0)
    assert max_cost_usd(fn, price, 3000, True) == 0.0


def test_prompt_limit(cfg):
    fn, price = cfg.functions["email.classify"], cfg.prices["test-haiku"]
    assert max_cost_usd(fn, price, MAX_PROMPT_BYTES, False) > 0  # boundary admitted
    with pytest.raises(PromptTooLargeError):
        max_cost_usd(fn, price, MAX_PROMPT_BYTES + 1, False)
    with pytest.raises(ValueError):
        max_cost_usd(fn, price, -1, False)


def _admit(j, cfg, cost, fn="email.classify", attempt=1):
    return admit(j, cfg, cfg.functions[fn], attempt, new_call_id(NOW), cost, "gmail:abcdef0123", NOW)


def test_admit_under_cap_and_boundary(tmp_path, cfg):
    j = Journal(tmp_path)
    for _ in range(5):
        assert isinstance(_admit(j, cfg, 0.5), Admitted)
    r = _admit(j, cfg, 0.5)  # 2.5 + 0.5 == 3.0 exactly -> admitted
    assert isinstance(r, Admitted) and r.accounting_day == DAY
    refused = _admit(j, cfg, 0.01)  # positive control: over the cap is refused
    assert isinstance(refused, RefusedInfo)
    assert refused.group == "email" and refused.cap_usd == 3.0 and refused.spent_usd == pytest.approx(3.0)
    kinds = [e["outcome"] for e in j.read_day(DAY).entries if e["kind"] == "settle"]
    assert kinds == ["refused"]
    assert j.spent("email", DAY) == pytest.approx(3.0)  # refusal charges nothing


def test_float_accumulation_not_spuriously_refused(tmp_path, cfg):
    j = Journal(tmp_path)
    assert all(isinstance(_admit(j, cfg, 0.1), Admitted) for _ in range(30))
    assert isinstance(_admit(j, cfg, 0.1), RefusedInfo)


def test_local_provider_exempt_cost_zero(tmp_path):
    cfg = load_config(tmp_config(tmp_path, functions={"email.local": {
        "kind": "decision", "provider": "local", "model": "gemma", "max_tokens": 512,
        "temperature": 0, "budget_group": "email"}}))
    j = Journal(tmp_path)
    assert isinstance(_admit(j, cfg, 2.9), Admitted)
    assert isinstance(_admit(j, cfg, 0.2), RefusedInfo)  # paid is over; positive control
    r = _admit(j, cfg, 5.0, fn="email.local")  # huge claimed cost is forced to 0
    assert isinstance(r, Admitted) and r.max_cost_usd == 0.0
    reserved = [e for e in j.read_day(DAY).entries if e["kind"] == "reserve"]
    assert reserved[-1]["max_cost_usd"] == 0.0 and reserved[-1]["provider"] == "local"


def test_orphan_reservation_keeps_charging(tmp_path, cfg):
    j = Journal(tmp_path)
    assert isinstance(_admit(j, cfg, 2.9), Admitted)  # never settled
    assert isinstance(_admit(j, cfg, 0.2), RefusedInfo)


def test_settle_releases_unused_reservation(tmp_path, cfg):
    j = Journal(tmp_path)
    cid = new_call_id(NOW)
    a = admit(j, cfg, cfg.functions["email.classify"], 1, cid, 2.9, None, NOW)
    cost = settle(j, cid, 1, a.accounting_day, {"input_tokens": 1000, "output_tokens": 100,
                  "cache_read_tokens": None, "cache_write_tokens": None},
                  cfg.prices["test-haiku"], "decided", None, None, False, None, max_cost_usd=2.9)
    assert cost == pytest.approx(1000 / 1e6 + 100 * 5 / 1e6)
    assert isinstance(_admit(j, cfg, 0.5), Admitted)


def test_settle_unknown_tokens_charges_max(tmp_path, cfg):
    j = Journal(tmp_path)
    cid = new_call_id(NOW)
    a = admit(j, cfg, cfg.functions["email.classify"], 1, cid, 0.4, None, NOW)
    cost = settle(j, cid, 1, a.accounting_day, None, cfg.prices["test-haiku"], "failed",
                  "timeout", None, False, None, max_cost_usd=0.4)
    assert cost == 0.4 and j.spent("email", DAY) == pytest.approx(0.4)


def test_corrupt_journal_fails_closed_for_paid_not_for_refusal_path(tmp_path, cfg):
    j = Journal(tmp_path)
    assert isinstance(_admit(j, cfg, 0.5), Admitted)  # positive control
    p = tmp_path / "journal" / f"{DAY}.jsonl"
    p.write_text(p.read_text() + "garbage\n")
    with pytest.raises(JournalError) as exc:
        _admit(j, cfg, 0.5)
    assert exc.value.code == "journal_corrupt"
    assert len(j.read_day(DAY).entries) == 1  # nothing was reserved


def test_nonfinite_cost_rejected(tmp_path, cfg):
    j = Journal(tmp_path)
    for bad in (float("nan"), float("inf"), -1.0):
        with pytest.raises(JournalError):
            _admit(j, cfg, bad)


def _worker(state, cfg_path, q):
    cfg = load_config(cfg_path)
    j = Journal(state)
    r = admit(j, cfg, cfg.functions["email.classify"], 1, new_call_id(NOW), 0.5, None, NOW)
    q.put(isinstance(r, Admitted))


def test_concurrent_admission_never_overshoots(tmp_path):
    cfg_path = tmp_config(tmp_path)
    ctx = multiprocessing.get_context("fork")
    q = ctx.Queue()
    procs = [ctx.Process(target=_worker, args=(tmp_path, cfg_path, q)) for _ in range(8)]
    for p in procs:
        p.start()
    results = [q.get(timeout=30) for _ in procs]
    for p in procs:
        p.join(10)
    assert sum(results) == 6 and len(results) == 8
    assert Journal(tmp_path).spent("email", DAY) == pytest.approx(3.0)


def test_overflow_line_fails_closed_at_admission(tmp_path, cfg):
    j = Journal(tmp_path)
    assert isinstance(_admit(j, cfg, 0.5), Admitted)  # positive control
    p = tmp_path / "journal" / f"{DAY}.jsonl"
    line = p.read_text().splitlines()[0].replace('"max_cost_usd": 0.5', '"max_cost_usd": 1' + "0" * 400)
    assert "0" * 400 in line
    p.write_text(p.read_text() + line + "\n")
    with pytest.raises(JournalError) as exc:
        _admit(j, cfg, 0.5)
    assert exc.value.code == "journal_corrupt"
