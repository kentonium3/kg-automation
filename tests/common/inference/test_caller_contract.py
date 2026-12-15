"""SC-002: one caller, two providers, switched only by the `provider:` line in the config file."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import anthropic
import httpx
import pytest
import yaml

from tests.common.inference.conftest import tmp_config
from tests.common.inference.seam_support import KEY_EMAIL, SCHEMA, Emitter, envelope
from tests.common.inference.stub_openai_server import StubServer

from scripts.common.inference import Decided, Undecided, infer, load_config

REF = "gmail:0123456789abcdef"


def classify(cfg, state_dir: Path, emit: Emitter) -> tuple[str, Any]:
    """The sample caller: branches on the outcome and takes no action but on Decided."""
    out = infer("email.classify", "Classify this synthetic message.", SCHEMA, REF,
                config=cfg, state_dir=state_dir, emit=emit)
    match out:
        case Decided(value=v):
            return "label", v["label"]
        case Undecided(reason=r):
            return "hold", r
        case _:
            return "hold", type(out).__name__


class Replies:
    """Provider-agnostic reply script; each backend serves the next item."""

    def __init__(self, *items: Any) -> None:
        self.items = [json.dumps(i) for i in items]
        self.served = 0

    def next(self) -> str:
        self.served += 1
        return self.items.pop(0)


class _Scripted:
    """Property swapped onto StubState so each request reads the next scripted reply."""

    @property
    def scalar_text(self) -> str:
        return self.replies.next()

    @scalar_text.setter
    def scalar_text(self, _v: str) -> None:  # StubState.__init__ assigns once
        pass


@pytest.fixture
def stub():
    s = StubServer().start()
    s.state.__class__ = type("Scripted", (type(s.state), _Scripted), {})
    s.state.mode = "scalar"
    yield s
    s.stop()


def _write_config(tmp_path: Path, stub_url: str, provider: str) -> Any:
    path = tmp_config(
        tmp_path,
        providers={"stub": {"type": "openai_compatible", "base_url": stub_url, "local": False}},
        functions={"email.classify": {"provider": provider}},
    )
    return load_config(path)


@pytest.fixture
def backend(request, tmp_path, stub, monkeypatch):
    """Returns (cfg, set_replies). Only the config's provider line differs."""
    (tmp_path / "key-email").write_text(KEY_EMAIL, encoding="utf-8")
    provider = request.param
    cfg = _write_config(tmp_path, stub.base_url, provider)
    assert cfg.functions["email.classify"].provider == provider

    def set_replies(*items: Any) -> Replies:
        replies = Replies(*items)
        if provider == "stub":
            stub.state.replies = replies
        else:
            def handler(request: httpx.Request) -> httpx.Response:
                text = replies.next()
                return httpx.Response(200, json={
                    "id": "m", "type": "message", "role": "assistant", "model": "m",
                    "stop_reason": "end_turn", "stop_sequence": None,
                    "content": [{"type": "text", "text": text}],
                    "usage": {"input_tokens": 12, "output_tokens": 6}})

            real = anthropic.Anthropic
            monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: real(
                http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw))
        return replies

    return cfg, set_replies


both = pytest.mark.parametrize("backend", ["anthropic", "stub"], indirect=True)


@both
def test_decided(backend, tmp_path):
    cfg, set_replies = backend
    replies = set_replies(envelope("decided", {"label": "b"}))
    assert classify(cfg, tmp_path / "s", Emitter()) == ("label", "b")
    assert replies.served == 1


@both
@pytest.mark.parametrize("reason", ["ambiguous_intent", "other"])
def test_undecided(backend, tmp_path, reason):
    cfg, set_replies = backend
    set_replies(envelope("undecided", reason=reason))
    assert classify(cfg, tmp_path / "s", Emitter()) == ("hold", reason)


@both
def test_schema_invalid_then_valid(backend, tmp_path):
    cfg, set_replies = backend
    replies = set_replies(envelope("decided", {"label": "not-allowed"}), envelope("decided", {"label": "a"}))
    assert classify(cfg, tmp_path / "s", Emitter()) == ("label", "a")
    assert replies.served == 2


@both
def test_schema_invalid_twice_holds(backend, tmp_path):
    cfg, set_replies = backend
    set_replies({"nope": 1}, {"nope": 2})
    assert classify(cfg, tmp_path / "s", Emitter()) == ("hold", "Failed")


def test_config_files_differ_only_in_the_provider_line(tmp_path, stub):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    pa = tmp_config(a, providers={"stub": {"type": "openai_compatible", "base_url": stub.base_url, "local": False}},
                    functions={"email.classify": {"provider": "anthropic"}})
    pb = tmp_config(b, providers={"stub": {"type": "openai_compatible", "base_url": stub.base_url, "local": False}},
                    functions={"email.classify": {"provider": "stub"}})
    da, db = yaml.safe_load(pa.read_text()), yaml.safe_load(pb.read_text())
    diff = [k for k in da["functions"]["email.classify"] if da["functions"]["email.classify"][k] != db["functions"]["email.classify"][k]]
    assert diff == ["provider"]
    # key paths differ only by tmp dir; everything else is identical
    for d in (da, db):
        d["budgets"] = {}
        d["functions"]["email.classify"].pop("provider")
    assert da == db
