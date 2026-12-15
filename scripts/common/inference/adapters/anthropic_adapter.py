"""Anthropic adapter: structured output through a single tool.

Design notes
- ``max_retries=0`` and an explicit ``timeout``: the seam owns retry policy and
  the time bound (NFR-005); SDK retries would multiply spend.
- Structured output, native mode (preferred): ``output_config={"format":
  {"type": "json_schema", "schema": <schema>}}`` on ``messages.create``; the
  reply's first text block is guaranteed JSON. Source: claude-api skill,
  python/claude-api/tool-use.md "Structured Outputs > Raw Schema" and
  shared/tool-use-concepts.md "JSON Schema Limitations" (SDK 0.125.0 has
  ``OutputConfigParam.format``). Forced ``tool_choice`` is not an option: it
  returns HTTP 400 on claude-sonnet-5-5 and other newest families.
- Fallback (documented): native mode supports only a JSON Schema subset
  (no numeric/string/array-size constraints, no recursion, every object needs
  ``additionalProperties: false``). The adapter never drops or rewrites
  caller constraints; a schema using anything outside the subset is sent
  unchanged as a tool ``input_schema`` with ``tool_choice`` at ``auto`` and a
  system instruction naming the tool. No tool call -> ``not_json``. The seam
  validates ``parsed`` in both modes.
- ``temperature`` is accepted for protocol parity but not sent: newer Claude
  models reject non-default sampling parameters.
- Time bound: the whole SDK call runs under ``run_bounded`` (one wall-clock
  deadline of ``timeout_seconds``); overrun is ``timeout``.
- Logging: a log-record factory redacts every record from the ``anthropic``,
  ``httpx`` and ``httpcore`` logger families and their children to fixed text
  at creation, and levels are pinned to WARNING. ``ANTHROPIC_LOG`` is read by
  the SDK at import; the adapter re-pins the levels on every call.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import anthropic

from scripts.common.inference.adapters.base import AdapterError, AdapterResult, run_bounded

TOOL_NAME = "reply"
_SYSTEM = (
    f"Respond by calling the `{TOOL_NAME}` tool exactly once, with arguments that "
    "match its input schema. Do not reply with plain text."
)
_LOGGER_NAMES = ("anthropic", "httpx", "httpcore")
_MAX_LOG_RECORD_CHARS = 200


_FAMILIES = ("anthropic", "httpx", "httpcore")
_REDACTED = "[sdk log suppressed]"
_FACTORY_MARK = "_inference_adapter_redacting"


def _install_record_redaction() -> None:
    """Redact SDK log records at the source, for the whole logger families.

    Logger-level filters do not see records propagated from child loggers (for
    example ``anthropic._base_client`` at DEBUG logs request options, which
    include the prompt). A record factory runs for every record at creation, so
    every logger in the families and every handler sees only the fixed text.
    """
    current = logging.getLogRecordFactory()
    if getattr(current, _FACTORY_MARK, False):
        return

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = current(*args, **kwargs)
        name = record.name
        if any(name == f or name.startswith(f + ".") for f in _FAMILIES):
            record.msg = _REDACTED
            record.args = None
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
        return record

    setattr(factory, _FACTORY_MARK, True)
    logging.setLogRecordFactory(factory)


def _pin_logging() -> None:
    _install_record_redaction()
    for name in _FAMILIES:
        logging.getLogger(name).setLevel(logging.WARNING)


_pin_logging()


# Keywords native structured output cannot enforce (skill: JSON Schema
# Limitations), plus constructs it cannot compile.
_UNSUPPORTED_KEYS = frozenset({
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
    "minLength", "maxLength", "pattern", "minItems", "maxItems", "uniqueItems",
    "minProperties", "maxProperties", "patternProperties", "propertyNames",
    "if", "then", "else", "not", "oneOf", "contains", "dependentSchemas",
    "dependentRequired", "unevaluatedProperties", "unevaluatedItems",
})


def native_compatible(schema: Any) -> bool:
    """True when ``schema`` fits native structured output with nothing dropped."""
    seen_defs: set[str] = set()

    def walk(node: Any) -> bool:
        if isinstance(node, list):
            return all(walk(n) for n in node)
        if not isinstance(node, dict):
            return True
        if node.get("type") == "object" or "properties" in node:
            if node.get("additionalProperties") is not False:
                return False
        ap = node.get("additionalProperties")
        if ap is not None and ap is not False:
            return False
        ref = node.get("$ref")
        if ref is not None:
            if not isinstance(ref, str) or ref in seen_defs or ref == "#":
                return False  # recursive or non-local reference
            seen_defs.add(ref)
        for key, value in node.items():
            if key in _UNSUPPORTED_KEYS:
                return False
            if key in ("enum", "const", "required", "examples", "default"):
                continue
            if not walk(value):
                return False
        return True

    return walk(schema)


def _opt_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class AnthropicAdapter:
    def complete(
        self,
        *,
        model: str,
        prompt: str,
        json_schema: dict,
        max_tokens: int,
        temperature: float,
        timeout_seconds: int,
        api_key: str | None,
    ) -> AdapterResult:
        _pin_logging()
        if not api_key:
            raise AdapterError("provider_error")
        native = native_compatible(json_schema)

        def _call() -> tuple[str | None, Any]:
            try:
                client = anthropic.Anthropic(
                    api_key=api_key, max_retries=0, timeout=float(timeout_seconds)
                )
                if native:
                    resp = client.messages.create(
                        model=model,
                        max_tokens=max_tokens,
                        output_config={
                            "format": {"type": "json_schema", "schema": json_schema}
                        },
                        messages=[{"role": "user", "content": prompt}],
                    )
                else:
                    resp = client.messages.create(
                        model=model,
                        max_tokens=max_tokens,
                        system=_SYSTEM,
                        tools=[
                            {
                                "name": TOOL_NAME,
                                "description": "Return the structured reply.",
                                "input_schema": json_schema,
                            }
                        ],
                        messages=[{"role": "user", "content": prompt}],
                    )
                return None, resp
            except anthropic.APITimeoutError:
                return "timeout", None
            except Exception:
                return "provider_error", None

        # Hard elapsed-time bound; httpx timeouts only bound single operations.
        finished, outcome = run_bounded(_call, float(timeout_seconds))
        # Raise outside any except block so ``__context__`` stays empty.
        if not finished or outcome is None:
            raise AdapterError("timeout")
        failure, response = outcome
        if failure == "timeout":
            raise AdapterError("timeout")
        if failure is not None:
            raise AdapterError("provider_error")

        if getattr(response, "stop_reason", None) == "refusal":
            raise AdapterError("provider_error")
        parsed: Any = None
        found = False
        blocks = getattr(response, "content", None) or []
        if native:
            for block in blocks:
                if getattr(block, "type", None) == "text":
                    text = getattr(block, "text", None)
                    if isinstance(text, str):
                        try:
                            parsed = json.loads(text)
                            found = True
                        except ValueError:
                            found = False
                    break
        else:
            for block in blocks:
                if getattr(block, "type", None) == "tool_use" and getattr(block, "name", None) == TOOL_NAME:
                    parsed = getattr(block, "input", None)
                    found = True
                    break
        if not found:
            raise AdapterError("not_json")

        usage = getattr(response, "usage", None)
        return AdapterResult(
            parsed=parsed,
            input_tokens=_opt_int(getattr(usage, "input_tokens", None)),
            output_tokens=_opt_int(getattr(usage, "output_tokens", None)),
            cache_read_tokens=_opt_int(getattr(usage, "cache_read_input_tokens", None)),
            cache_write_tokens=_opt_int(getattr(usage, "cache_creation_input_tokens", None)),
        )
