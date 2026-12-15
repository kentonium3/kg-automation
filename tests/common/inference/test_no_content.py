"""NFR-001 / SC-006: no prompt, reply, provider error or exception text leaves the seam."""

from __future__ import annotations

import json
import logging
import traceback
from pathlib import Path

import anthropic
import httpx
import pytest

from tests.common.inference.seam_support import SCHEMA, Emitter, FakeAdapter, envelope, make_cfg, result, seed_spend
from tests.common.inference.stub_openai_server import MARKER as STUB_MARKER
from tests.common.inference.stub_openai_server import StubServer

from scripts.common.inference import ConfigError, Decided, infer
from scripts.common.inference.adapters.base import AdapterError

MARK = "CONTENT-MARKER-e6f1"
WORDS = "Please " + "classify"  # joined at runtime so traceback source lines never contain it
REF = "gmail:0123456789abcdef"
NOTE_SCHEMA = {
    "type": "object", "required": ["note"], "properties": {"note": {"type": "string", "enum": ["fine"]}},
    "additionalProperties": False,
}
FREE_SCHEMA = {
    "type": "object", "required": ["note"], "properties": {"note": {"type": "string"}},
    "additionalProperties": False,
}


def alert_text(alert) -> str:
    return " ".join([alert.source, alert.title, alert.description, alert.action or "",
                     json.dumps(alert.details), repr(alert)])


def occurrences(needle: str, state_dir: Path, *texts: str) -> int:
    n = sum(t.count(needle) for t in texts)
    for f in state_dir.rglob("*"):
        if f.is_file():
            n += f.read_bytes().decode("utf-8", "replace").count(needle)
    return n


def test_scanner_positive_controls(tmp_path):
    state = tmp_path / "state"
    (state / "journal").mkdir(parents=True)
    assert occurrences(MARK, state) == 0
    (state / "journal" / "planted.jsonl").write_text(f"x {MARK} y")
    assert occurrences(MARK, state) == 1
    assert occurrences(MARK, state, f"log {MARK}") == 2
    stub = StubServer().start()
    try:
        cfg = make_cfg(tmp_path, providers={"stub": {"type": "openai_compatible", "base_url": stub.base_url, "local": False}},
                       functions={"email.extract": {"provider": "stub"}})
        stub.state.mode = "scalar"
        stub.state.scalar_text = json.dumps({"note": "fine"})
        out = infer("email.extract", f"body {MARK}", NOTE_SCHEMA, None, config=cfg,
                    state_dir=state, emit=Emitter())
        assert out == Decided({"note": "fine"})
        # the probe can see the marker where it legitimately goes: the provider request
        assert MARK in json.dumps(stub.state.requests[0]["body"])
    finally:
        stub.stop()
    assert occurrences(MARK, state) == 1  # only the planted file


def test_marker_never_reaches_journal_logs_stderr_alerts_or_exceptions(tmp_path, caplog, capsys, monkeypatch):
    state = tmp_path / "state"
    emit = Emitter()
    cfg = make_cfg(tmp_path)
    caplog.set_level(logging.DEBUG)
    logging.getLogger("anthropic").setLevel(logging.DEBUG)
    logging.getLogger("httpx").setLevel(logging.DEBUG)
    traces: list[str] = []
    outcomes: list = []

    def call(adapter, function="email.classify", schema=SCHEMA, subject_ref=REF, **kw):
        return infer(function, f"{WORDS} {MARK}", schema, subject_ref, config=cfg,
                     adapter_factory=adapter.factory, emit=emit, state_dir=state, **kw)

    # decided value is caller data: returned, but must not be journaled
    out = call(FakeAdapter(result({"note": MARK})), "email.extract", FREE_SCHEMA, None)
    assert out == Decided({"note": MARK})  # positive control: it really carried the marker
    # fake adapters raising marker-bearing exceptions, errors, invalid replies, undecided
    outcomes.append(call(FakeAdapter(RuntimeError(MARK))))
    outcomes.append(call(FakeAdapter(AdapterError("provider_error"))))
    outcomes.append(call(FakeAdapter(AdapterError("timeout"))))
    outcomes.append(call(FakeAdapter(AdapterError("not_json"), result({"note": MARK}))))
    outcomes.append(call(FakeAdapter(result(envelope("decided", {"label": MARK})), result(MARK))))
    outcomes.append(call(FakeAdapter(result(envelope("undecided", reason="other"))), truncated=True))
    seed_spend(state, "email", 3.0)
    outcomes.append(call(FakeAdapter()))

    # real Anthropic SDK over a mock transport: error body and non-JSON text carry the marker
    real = anthropic.Anthropic
    sdk_calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sdk_calls.append(1)
        if len(sdk_calls) == 1:
            return httpx.Response(500, json={"error": {"message": MARK}})
        return httpx.Response(200, json={
            "id": "m", "type": "message", "role": "assistant", "model": "m",
            "stop_reason": "end_turn", "stop_sequence": None,
            "content": [{"type": "text", "text": f"sorry {MARK}"}],
            "usage": {"input_tokens": 3, "output_tokens": 2}})

    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: real(
        http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw))
    for _ in range(2):
        outcomes.append(infer("bulk.summarise", f"summarise {MARK}", FREE_SCHEMA, None, config=cfg,
                              emit=emit, state_dir=state))
    assert len(sdk_calls) >= 2  # the SDK path really ran

    # real OpenAI-compatible stub: provider error body and non-JSON reply carry its marker
    stub = StubServer().start()
    try:
        cfg3 = make_cfg(tmp_path, providers={"stub": {"type": "openai_compatible", "base_url": stub.base_url, "local": False}},
                        functions={"bulk.summarise": {"provider": "stub"}})
        for mode in ("error500", "non_json"):
            stub.state.mode = mode
            outcomes.append(infer("bulk.summarise", f"summarise {MARK}", FREE_SCHEMA, None, config=cfg3,
                                  emit=emit, state_dir=state))
        assert MARK in json.dumps(stub.state.requests)  # positive control: probe sees the request
    finally:
        stub.stop()

    # pre-admission errors, with their full chains
    for kwargs in ({"function": "nope.x"}, {"subject_ref": f"gmail:{MARK}"}, {"prompt": MARK * 40000}):
        base = {"function": "email.classify", "prompt": MARK, "schema": SCHEMA, "subject_ref": REF}
        base.update(kwargs)
        with pytest.raises(Exception) as ei:
            infer(**base, config=cfg, adapter_factory=FakeAdapter().factory, emit=emit, state_dir=state)
        traces.append("".join(traceback.format_exception(ei.value)) + repr(ei.value) + str(ei.value))
        assert ei.value.__cause__ is None and ei.value.__context__ is None
    (tmp_path / "key-email").unlink()
    with pytest.raises(ConfigError) as ei:
        call(FakeAdapter())
    traces.append("".join(traceback.format_exception(ei.value)))

    kinds = {type(o).__name__ for o in outcomes}
    assert {"Failed", "Undecided", "Refused"} <= kinds  # the mix really ran
    captured = capsys.readouterr()
    texts = [caplog.text, captured.out, captured.err, *traces,
             *[alert_text(a) for a in emit.alerts], *[repr(o) for o in outcomes]]
    assert emit.alerts  # alerts were produced and scanned
    for needle in (MARK, STUB_MARKER, WORDS):
        assert occurrences(needle, state, *texts) == 0, needle
    assert any((state / "journal").glob("*.jsonl"))  # something was recorded
