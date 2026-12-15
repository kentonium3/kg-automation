import json
import traceback

import pytest

from scripts.common.inference.envelope import (
    ReplyInvalid,
    check_caller_schema,
    provider_schema,
    validate_reply,
)
from scripts.common.inference.outcomes import (
    UNDECIDED_REASONS,
    ConfigError,
    Decided,
    Undecided,
)

SCHEMA = {
    "type": "object",
    "required": ["label"],
    "additionalProperties": False,
    "properties": {"label": {"enum": ["keep", "archive"]}},
}


def code_of(kind, schema, reply):
    with pytest.raises(ReplyInvalid) as exc:
        validate_reply(kind, schema, reply)
    return exc.value.code


def test_decided_valid():
    out = validate_reply("decision", SCHEMA, {"outcome": "decided", "decision": {"label": "keep"}})
    assert out == Decided({"label": "keep"})


def test_decided_with_invalid_decision():
    reply = {"outcome": "decided", "decision": {"label": "shred"}}
    assert code_of("decision", SCHEMA, reply) == "decision_invalid"


@pytest.mark.parametrize("reason", UNDECIDED_REASONS)
def test_undecided_each_reason(reason):
    out = validate_reply("decision", SCHEMA, {"outcome": "undecided", "reason": reason})
    assert out == Undecided(reason)


def test_undecided_free_text_reason_rejected():
    reply = {"outcome": "undecided", "reason": "I think it's spam"}
    assert code_of("decision", SCHEMA, reply) == "envelope_invalid"


def test_both_decision_and_reason_rejected():
    reply = {"outcome": "decided", "decision": {"label": "keep"}, "reason": "other"}
    assert code_of("decision", SCHEMA, reply) == "envelope_invalid"


def test_json_string_reply_parsed_and_garbage_is_not_json():
    text = json.dumps({"outcome": "decided", "decision": {"label": "archive"}})
    assert validate_reply("decision", SCHEMA, text) == Decided({"label": "archive"})
    assert code_of("decision", SCHEMA, "not json {") == "not_json"


def test_extraction_valid_and_invalid():
    assert validate_reply("extraction", SCHEMA, {"label": "keep"}) == Decided({"label": "keep"})
    assert code_of("extraction", SCHEMA, {"label": "zzz"}) == "extraction_invalid"


def test_extraction_never_returns_undecided():
    # An undecided-shaped reply is just an invalid extraction against this schema.
    assert code_of("extraction", SCHEMA, {"outcome": "undecided", "reason": "other"}) == "extraction_invalid"


REF_SCHEMA = {
    "$defs": {"lbl": {"enum": ["keep", "archive"]}},
    "type": "object",
    "required": ["label"],
    "properties": {"label": {"$ref": "#/$defs/lbl"}},
}


def test_caller_defs_and_refs_resolve_against_caller_root():
    ok = {"outcome": "decided", "decision": {"label": "keep"}}
    assert validate_reply("decision", REF_SCHEMA, ok) == Decided({"label": "keep"})
    bad = {"outcome": "decided", "decision": {"label": "nope"}}
    assert code_of("decision", REF_SCHEMA, bad) == "decision_invalid"


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def test_provider_schema_decision_is_flat_structured_output_shape():
    from jsonschema import Draft202012Validator

    ps = provider_schema("decision", REF_SCHEMA)
    assert not any("oneOf" in n for n in _walk(ps))
    assert ps["type"] == "object" and ps["additionalProperties"] is False
    assert ps["required"] == ["outcome", "decision", "reason"]
    assert set(ps["properties"]) == {"outcome", "decision", "reason"}
    assert "$defs" in ps and "$defs" not in ps["properties"]["decision"]["anyOf"][0]
    v = Draft202012Validator(ps)
    assert v.is_valid({"outcome": "decided", "decision": {"label": "keep"}, "reason": None})
    assert not v.is_valid({"outcome": "decided", "decision": {"label": "nope"}, "reason": None})
    assert v.is_valid({"outcome": "undecided", "decision": None, "reason": "other"})
    assert not v.is_valid({"outcome": "undecided", "decision": None, "reason": "free text"})
    assert not v.is_valid({"outcome": "decided", "decision": {"label": "keep"}})
    assert "$defs" in REF_SCHEMA  # caller schema not mutated


def test_flat_provider_replies_validate_strictly():
    ok = {"outcome": "decided", "decision": {"label": "keep"}, "reason": None}
    assert validate_reply("decision", SCHEMA, ok) == Decided({"label": "keep"})
    und = {"outcome": "undecided", "decision": None, "reason": "other"}
    assert validate_reply("decision", SCHEMA, und) == Undecided("other")
    # Only the inapplicable null is dropped; real contradictions still fail.
    both = {"outcome": "decided", "decision": {"label": "keep"}, "reason": "other"}
    assert code_of("decision", SCHEMA, both) == "envelope_invalid"
    both2 = {"outcome": "undecided", "decision": {"label": "keep"}, "reason": "other"}
    assert code_of("decision", SCHEMA, both2) == "envelope_invalid"
    assert code_of("decision", SCHEMA, {"outcome": "decided", "decision": None, "reason": None}) == "decision_invalid"
    assert code_of("decision", SCHEMA, {"outcome": "undecided", "decision": None, "reason": None}) == "envelope_invalid"


def test_provider_schema_extraction_unchanged():
    assert provider_schema("extraction", SCHEMA) is SCHEMA


def test_bad_caller_schema_is_config_error():
    with pytest.raises(ConfigError):
        check_caller_schema({"type": "not-a-type"})
    with pytest.raises(ConfigError):
        validate_reply("decision", {"type": 5}, {"outcome": "undecided", "reason": "other"})
    with pytest.raises(ConfigError):
        provider_schema("decision", {"type": 5})


def test_reply_invalid_leaks_no_content():
    marker = "CONTENT-MARKER-a41b"
    replies = [
        {"outcome": "decided", "decision": {"label": marker}},
        {"outcome": "undecided", "reason": marker},
        {"outcome": marker, "decision": {}},
        marker,
    ]
    for reply in replies:
        with pytest.raises(ReplyInvalid) as exc:
            validate_reply("decision", SCHEMA, reply)
        assert marker not in str(exc.value) and marker not in repr(exc.value)
        assert exc.value.code in ReplyInvalid.CODES
    # positive control: the marker really is in the reply being validated
    assert marker in json.dumps(replies[0])


MARKER = "CONTENT-MARKER-a41b"


def _chain(exc):
    seen = []
    while exc is not None and exc not in seen:
        seen.append(exc)
        exc = exc.__cause__ or exc.__context__
    return seen


def _assert_clean(exc):
    for e in _chain(exc):
        assert MARKER not in repr(e) and MARKER not in str(e)
        assert MARKER not in repr(getattr(e, "__dict__", {}))
        assert getattr(e, "doc", None) is None
    assert exc.__cause__ is None and exc.__context__ is None
    assert MARKER not in "".join(traceback.format_exception(exc))


@pytest.mark.parametrize(
    "reply",
    [
        MARKER + " {not json",
        b"\xff\xfe" + MARKER.encode(),
        bytearray(b"\xff" + MARKER.encode()),
    ],
)
def test_not_json_chain_carries_no_content(reply):
    with pytest.raises(ReplyInvalid) as exc:
        validate_reply("decision", SCHEMA, reply)
    assert exc.value.code == "not_json"
    _assert_clean(exc.value)


def test_other_reply_invalid_chains_clean():
    for reply in (
        {"outcome": "decided", "decision": {"label": MARKER}},
        {"outcome": MARKER},
    ):
        with pytest.raises(ReplyInvalid) as exc:
            validate_reply("decision", SCHEMA, reply)
        _assert_clean(exc.value)


def test_check_caller_schema_chain_clean():
    bad = {"type": "object", "properties": {MARKER: {"type": 5}}}
    with pytest.raises(ConfigError) as exc:
        check_caller_schema(bad)
    _assert_clean(exc.value)
    assert str(exc.value) == "caller schema is not a valid JSON Schema"


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "object", "properties": {"a": {"type": "string"}, "b": {"$ref": "#/properties/a"}}},
        {"$id": "https://example.invalid/s", "$defs": {"item": {"type": "string"}},
         "type": "array", "items": {"$ref": "#/$defs/item"}},
        {"$anchor": "x", "type": "string"},
        {"type": "object", "properties": {"a": {"$dynamicRef": "#node"}}},
        {"type": "object", "properties": {"a": {"$ref": "other.json"}}},
        {"type": "object", "properties": {"a": {"$ref": "#/$defs/missing"}}},
        {"$defs": {"x": {"type": "string"}}, "properties": {"a": {"$ref": "#/$defs/x/type"}}},
    ],
)
def test_unsupported_references_rejected_before_admission(schema):
    with pytest.raises(ConfigError) as exc:
        check_caller_schema(schema)
    assert str(exc.value) == "unsupported_schema_reference"
    with pytest.raises(ConfigError):
        provider_schema("decision", schema)
    with pytest.raises(ConfigError):
        validate_reply("decision", schema, {"outcome": "undecided", "reason": "other"})


def test_supported_defs_schema_wraps_and_validates():
    from jsonschema import Draft202012Validator

    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$defs": {"item": {"type": "string"}, "rec": {"type": "array", "items": {"$ref": "#/$defs/item"}}},
        "type": "object",
        "properties": {"xs": {"$ref": "#/$defs/rec"}},
    }
    check_caller_schema(schema)
    ps = provider_schema("decision", schema)
    v = Draft202012Validator(ps)
    assert not v.is_valid({"outcome": "decided", "decision": {"xs": [1]}, "reason": None})
    assert validate_reply("decision", schema, {"outcome": "decided", "decision": {"xs": ["a"]}}) == Decided({"xs": ["a"]})
    flat = {"outcome": "decided", "decision": {"xs": ["a"]}, "reason": None}
    assert v.is_valid(flat)
    assert code_of("decision", schema, {"outcome": "decided", "decision": {"xs": [1]}}) == "decision_invalid"


NUM_SCHEMA = {
    "type": "object",
    "required": ["score"],
    "additionalProperties": False,
    "properties": {"score": {"type": "number", "minimum": 0, "maximum": 1}},
}


def _decided(score_text):
    return '{"outcome":"decided","decision":{"score":%s}}' % score_text


def test_score_controls():
    assert validate_reply("decision", NUM_SCHEMA, _decided("0.5")) == Decided({"score": 0.5})
    assert code_of("decision", NUM_SCHEMA, _decided("2")) == "decision_invalid"


@pytest.mark.parametrize("const", ["NaN", "Infinity", "-Infinity", "1e999", "-1e999"])
def test_non_finite_numbers_in_json_text_rejected(const):
    for kind, schema, text in (
        ("decision", NUM_SCHEMA, _decided(const)),
        ("extraction", NUM_SCHEMA, '{"score": %s}' % const),
    ):
        with pytest.raises(ReplyInvalid) as exc:
            validate_reply(kind, schema, text)
        assert exc.value.code == "non_finite_number"
        assert exc.value.__cause__ is None and exc.value.__context__ is None


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_numbers_in_parsed_replies_rejected(bad):
    for reply in (
        {"outcome": "decided", "decision": {"score": bad}},
        {"outcome": "decided", "decision": {"score": [bad]}},
        [{"x": bad}],
    ):
        assert code_of("decision", NUM_SCHEMA, reply) == "non_finite_number"
    assert code_of("extraction", NUM_SCHEMA, {"score": bad}) == "non_finite_number"


def test_non_finite_error_carries_no_content():
    text = '{"outcome":"decided","decision":{"score":NaN,"note":"%s"}}' % MARKER
    with pytest.raises(ReplyInvalid) as exc:
        validate_reply("decision", NUM_SCHEMA, text)
    _assert_clean(exc.value)


def test_deeply_nested_reply_is_sanitized_not_crashing():
    text = "[" * 100000
    with pytest.raises(ReplyInvalid) as exc:
        validate_reply("decision", SCHEMA, text)
    assert exc.value.code == "not_json"


def test_caller_schema_size_limit():
    from scripts.common.inference.envelope import MAX_SCHEMA_BYTES
    from scripts.common.inference.outcomes import ConfigError

    def sized(n):
        return {"type": "object", "properties": {f"f{i:05d}": {"type": "string"} for i in range(n)}}

    ok = sized(1000)
    assert len(json.dumps(ok)) < MAX_SCHEMA_BYTES
    check_caller_schema(ok)  # positive control
    with pytest.raises(ConfigError, match="schema_too_large"):
        check_caller_schema(sized(2000))
