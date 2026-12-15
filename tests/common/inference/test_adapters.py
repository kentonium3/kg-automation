"""Tests for the inference seam provider adapters (WP05)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from stub_openai_server import MARKER, StubServer  # noqa: E402

from scripts.common.inference.adapters import (  # noqa: E402
    AdapterError,
    AdapterResult,
    get_adapter,
)
from scripts.common.inference.adapters import anthropic_adapter  # noqa: E402

SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}}}


def _kwargs(**over):
    base = dict(
        model="m", prompt="hello " + MARKER, json_schema=SCHEMA, max_tokens=100,
        temperature=0.0, timeout_seconds=5, api_key=None,
    )
    base.update(over)
    return base


@pytest.fixture
def stub():
    s = StubServer().start()
    yield s
    s.stop()


def _assert_clean(err: AdapterError, caplog) -> None:
    assert MARKER not in str(err)
    assert MARKER not in repr(err)
    assert err.__cause__ is None
    assert err.__context__ is None
    assert MARKER not in caplog.text


# ---------------- base ----------------

def test_adapter_error_string_is_fixed():
    assert str(AdapterError("timeout")) == "adapter_error:timeout"
    with pytest.raises(ValueError):
        AdapterError("bogus")  # type: ignore[arg-type]


def test_get_adapter_factory():
    assert get_adapter("anthropic", None).__class__.__name__ == "AnthropicAdapter"
    assert get_adapter("openai_compatible", "http://x").__class__.__name__ == "OpenAICompatAdapter"
    with pytest.raises(ValueError):
        get_adapter("openai_compatible", None)
    with pytest.raises(ValueError):
        get_adapter("nope", None)


# ---------------- anthropic ----------------

class FakeMessages:
    def __init__(self, outcome):
        self.outcome = outcome
        self.kwargs = None

    def create(self, **kw):
        self.kwargs = kw
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@pytest.fixture
def fake_anthropic(monkeypatch):
    holder = SimpleNamespace(init=None, messages=None)

    def install(outcome):
        holder.messages = FakeMessages(outcome)

        def factory(**kw):
            holder.init = kw
            return SimpleNamespace(messages=holder.messages)

        monkeypatch.setattr(anthropic, "Anthropic", factory)
        return holder

    return install


def _tool_response(input_=None, usage=None):
    block = SimpleNamespace(type="tool_use", name="reply", input=input_ if input_ is not None else {"answer": "yes"})
    usage = usage or SimpleNamespace(
        input_tokens=10, output_tokens=5, cache_read_input_tokens=3, cache_creation_input_tokens=2
    )
    return SimpleNamespace(content=[SimpleNamespace(type="text", text="hi"), block], usage=usage)


def test_anthropic_success_and_client_settings(fake_anthropic):
    h = fake_anthropic(_tool_response())
    res = get_adapter("anthropic", None).complete(**_kwargs(api_key="k", timeout_seconds=7))
    assert res == AdapterResult({"answer": "yes"}, 10, 5, 3, 2)
    assert h.init["max_retries"] == 0
    assert h.init["timeout"] == 7
    assert h.init["api_key"] == "k"
    assert h.messages.kwargs["tools"][0]["input_schema"] == SCHEMA
    assert "tool_choice" not in h.messages.kwargs


def test_anthropic_usage_absent_is_none(fake_anthropic):
    fake_anthropic(_tool_response(usage=SimpleNamespace(input_tokens=1, output_tokens=2)))
    res = get_adapter("anthropic", None).complete(**_kwargs(api_key="k"))
    assert (res.cache_read_tokens, res.cache_write_tokens) == (None, None)


def test_anthropic_missing_tool_block_is_not_json(fake_anthropic):
    fake_anthropic(SimpleNamespace(content=[SimpleNamespace(type="text", text="x")], usage=None))
    with pytest.raises(AdapterError) as ei:
        get_adapter("anthropic", None).complete(**_kwargs(api_key="k"))
    assert ei.value.cause == "not_json"


def test_anthropic_no_key_is_provider_error():
    with pytest.raises(AdapterError) as ei:
        get_adapter("anthropic", None).complete(**_kwargs(api_key=None))
    assert ei.value.cause == "provider_error"


def _req():
    return httpx.Request("POST", "http://x")


@pytest.mark.parametrize(
    "exc,cause",
    [
        (anthropic.APITimeoutError(request=_req()), "timeout"),
        (anthropic.APIConnectionError(message=MARKER, request=_req()), "provider_error"),
        (
            anthropic.APIStatusError(
                MARKER, response=httpx.Response(500, request=_req(), json={"e": MARKER}), body={"e": MARKER}
            ),
            "provider_error",
        ),
        (RuntimeError(MARKER), "provider_error"),
    ],
)
def test_anthropic_errors_mapped_and_clean(fake_anthropic, caplog, exc, cause):
    fake_anthropic(exc)
    caplog.set_level(logging.DEBUG)
    with pytest.raises(AdapterError) as ei:
        get_adapter("anthropic", None).complete(**_kwargs(api_key="k"))
    assert ei.value.cause == cause
    _assert_clean(ei.value, caplog)


def test_anthropic_prompt_reaches_sdk(fake_anthropic):
    h = fake_anthropic(_tool_response())
    get_adapter("anthropic", None).complete(**_kwargs(api_key="k"))
    assert MARKER in h.messages.kwargs["messages"][0]["content"]


def test_anthropic_logging_pinned_and_redacted_at_source(monkeypatch, caplog):
    """Real SDK client over MockTransport with a child logger at DEBUG."""
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.content.decode())
        return httpx.Response(
            200,
            json={
                "id": "msg_1", "type": "message", "role": "assistant", "model": "m",
                "stop_reason": "tool_use", "stop_sequence": None,
                "content": [{"type": "tool_use", "id": "t1", "name": "reply", "input": {"answer": "yes"}}],
                "usage": {"input_tokens": 4, "output_tokens": 2},
            },
        )

    real = anthropic.Anthropic

    def factory(**kw):
        return real(http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw)

    monkeypatch.setattr(anthropic, "Anthropic", factory)
    child = logging.getLogger("anthropic._base_client")
    child.setLevel(logging.DEBUG)  # simulate ANTHROPIC_LOG=debug on the emitter
    caplog.set_level(logging.DEBUG)
    try:
        res = get_adapter("anthropic", None).complete(**_kwargs(api_key="k"))
    finally:
        child.setLevel(logging.NOTSET)
    assert res.parsed == {"answer": "yes"}
    assert any(MARKER in body for body in seen)  # positive control: transport got it
    assert any(r.name.startswith("anthropic") for r in caplog.records)  # SDK did log
    assert MARKER not in caplog.text
    assert all(MARKER not in r.getMessage() for r in caplog.records)


def test_anthropic_elapsed_bound(fake_anthropic):
    import time

    class Slow(FakeMessages):
        def create(self, **kw):
            time.sleep(1.5)
            return _tool_response()

    h = fake_anthropic(_tool_response())
    h.messages = Slow(None)
    t0 = time.monotonic()
    with pytest.raises(AdapterError) as ei:
        get_adapter("anthropic", None).complete(**_kwargs(api_key="k", timeout_seconds=1))
    assert ei.value.cause == "timeout"
    assert time.monotonic() - t0 < 1.4


# ---------------- openai-compatible (real loopback server) ----------------

def _openai(stub):
    return get_adapter("openai_compatible", stub.base_url)


def test_openai_ok_usage_and_request_shape(stub):
    res = _openai(stub).complete(**_kwargs())
    assert res == AdapterResult({"answer": "yes"}, 11, 7, None, None)
    req = stub.state.requests[0]
    assert req["path"] == "/v1/chat/completions"
    assert req["body"]["response_format"]["type"] == "json_schema"
    assert req["body"]["response_format"]["json_schema"]["schema"] == SCHEMA
    assert MARKER in req["body"]["messages"][0]["content"]  # positive control


def test_openai_fenced_json(stub):
    stub.state.mode = "fenced"
    assert _openai(stub).complete(**_kwargs()).parsed == {"answer": "yes"}


def test_openai_auth_header(stub):
    _openai(stub).complete(**_kwargs(api_key=None))
    _openai(stub).complete(**_kwargs(api_key="sekret"))
    assert "authorization" not in stub.state.requests[0]["headers"]
    assert stub.state.requests[1]["headers"]["authorization"] == "Bearer sekret"


def test_openai_response_format_fallback(stub):
    stub.state.mode = "reject_rf"
    res = _openai(stub).complete(**_kwargs())
    assert res.parsed == {"answer": "yes"}
    assert len(stub.state.requests) == 2
    assert "response_format" in stub.state.requests[0]["body"]
    assert "response_format" not in stub.state.requests[1]["body"]
    assert "Reply with only a JSON object" in stub.state.requests[1]["body"]["messages"][0]["content"]


@pytest.mark.parametrize(
    "mode,cause",
    [("non_json", "not_json"), ("error500", "provider_error"), ("no_choices", "provider_error")],
)
def test_openai_failures_mapped_and_clean(stub, caplog, mode, cause):
    stub.state.mode = mode
    caplog.set_level(logging.DEBUG)
    with pytest.raises(AdapterError) as ei:
        _openai(stub).complete(**_kwargs())
    assert ei.value.cause == cause
    _assert_clean(ei.value, caplog)
    assert MARKER in stub.state.requests[0]["body"]["messages"][0]["content"]  # positive control


def test_openai_timeout(stub, caplog):
    stub.state.mode = "slow"
    stub.state.sleep_seconds = 1.5
    caplog.set_level(logging.DEBUG)
    with pytest.raises(AdapterError) as ei:
        _openai(stub).complete(**_kwargs(timeout_seconds=1))
    assert ei.value.cause == "timeout"
    _assert_clean(ei.value, caplog)


def test_openai_connection_refused_is_provider_error(stub):
    base = stub.base_url
    stub.stop()
    with pytest.raises(AdapterError) as ei:
        get_adapter("openai_compatible", base).complete(**_kwargs())
    assert ei.value.cause == "provider_error"
    assert ei.value.__context__ is None


def test_openai_single_deadline_across_fallback(stub):
    import time

    stub.state.mode = "slow_reject_rf"
    stub.state.sleep_seconds = 0.65  # two requests: 1.3s total > 1s deadline
    t0 = time.monotonic()
    with pytest.raises(AdapterError) as ei:
        _openai(stub).complete(**_kwargs(timeout_seconds=1))
    assert ei.value.cause == "timeout"
    assert time.monotonic() - t0 < 1.25
    assert ei.value.__context__ is None


@pytest.mark.parametrize("text,expected", [("true", True), ("42", 42), ('"valid"', "valid"), ("null", None)])
def test_openai_returns_any_decoded_json(stub, text, expected):
    stub.state.mode = "scalar"
    stub.state.scalar_text = text
    res = _openai(stub).complete(**_kwargs())
    assert res.parsed == expected


# ---------------- anthropic native structured output ----------------

STRICT_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}


def _mock_sdk(monkeypatch, content):
    """Real SDK over MockTransport; returns the list of request bodies."""
    import json as _json

    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(_json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "msg_1", "type": "message", "role": "assistant", "model": "m",
                "stop_reason": "end_turn", "stop_sequence": None, "content": content,
                "usage": {"input_tokens": 4, "output_tokens": 2},
            },
        )

    real = anthropic.Anthropic
    monkeypatch.setattr(
        anthropic, "Anthropic",
        lambda **kw: real(http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw),
    )
    return bodies


@pytest.mark.parametrize("model", ["claude-haiku-5-5", "claude-sonnet-5-5"])
def test_anthropic_native_structured_output_request_and_parse(monkeypatch, model):
    bodies = _mock_sdk(monkeypatch, [{"type": "text", "text": '{"answer": "yes"}'}])
    res = get_adapter("anthropic", None).complete(**_kwargs(api_key="k", model=model, json_schema=STRICT_SCHEMA))
    assert res.parsed == {"answer": "yes"}
    body = bodies[0]
    assert body["model"] == model
    assert body["output_config"]["format"] == {"type": "json_schema", "schema": STRICT_SCHEMA}
    assert "tools" not in body and "tool_choice" not in body


def test_anthropic_native_non_json_text_is_not_json(monkeypatch):
    _mock_sdk(monkeypatch, [{"type": "text", "text": "sorry " + MARKER}])
    with pytest.raises(AdapterError) as ei:
        get_adapter("anthropic", None).complete(**_kwargs(api_key="k", json_schema=STRICT_SCHEMA))
    assert ei.value.cause == "not_json"
    assert MARKER not in repr(ei.value)


def test_anthropic_native_scalar_json_returned(monkeypatch):
    _mock_sdk(monkeypatch, [{"type": "text", "text": "true"}])
    res = get_adapter("anthropic", None).complete(**_kwargs(api_key="k", json_schema=STRICT_SCHEMA))
    assert res.parsed is True


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "object", "properties": {"n": {"type": "integer", "minimum": 1}}, "additionalProperties": False},
        {"type": "object", "properties": {"s": {"type": "string", "maxLength": 5}}, "additionalProperties": False},
        {"type": "object", "properties": {"a": {"type": "array", "items": {"type": "string"}, "maxItems": 2}}, "additionalProperties": False},
        {"type": "object", "properties": {"x": {"type": "string"}}},  # additionalProperties not False
        {"$defs": {"n": {"type": "object", "properties": {"c": {"$ref": "#"}}, "additionalProperties": False}}, "$ref": "#"},
    ],
)
def test_anthropic_unsupported_schema_uses_tool_fallback_without_dropping(monkeypatch, schema):
    bodies = _mock_sdk(
        monkeypatch,
        [{"type": "tool_use", "id": "t1", "name": "reply", "input": {"answer": "yes"}}],
    )
    res = get_adapter("anthropic", None).complete(**_kwargs(api_key="k", json_schema=schema))
    assert res.parsed == {"answer": "yes"}
    body = bodies[0]
    assert "output_config" not in body
    assert body["tools"][0]["input_schema"] == schema  # constraints untouched
    assert "reply" in body["system"]


def test_native_compatible_accepts_nested_supported_schema():
    schema = {
        "type": "object",
        "properties": {
            "tags": {"type": "array", "items": {"type": "string", "enum": ["a", "b"]}},
            "inner": {"type": "object", "properties": {"d": {"type": "string", "format": "date"}}, "required": ["d"], "additionalProperties": False},
        },
        "required": ["tags"],
        "additionalProperties": False,
    }
    assert anthropic_adapter.native_compatible(schema)
