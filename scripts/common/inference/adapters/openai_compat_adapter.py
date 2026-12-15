"""OpenAI-compatible adapter (llama.cpp, vLLM, Ollama, ...) over httpx.

Capability negotiation: a server that does not support ``response_format``
answers HTTP 400 naming it. The adapter then re-sends once, in the same
attempt, with the schema as instructions only. This is not a schema retry;
output validity is still judged by the seam, which owns retries.

Time bound: one monotonic deadline of ``timeout_seconds`` per ``complete()``
call covers both requests and the body read (hard-bounded by ``run_bounded``);
overrun is ``timeout``. Any successfully decoded JSON value (scalars, null)
is returned as ``parsed``; the seam validates it.

Error bodies are never read into exceptions. The only body inspected is the
400 response, and only for the literal token ``response_format``.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from scripts.common.inference.adapters.base import (
    AdapterError,
    AdapterResult,
    remaining,
    run_bounded,
)

_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def _instruction(json_schema: dict) -> str:
    return "Reply with only a JSON object matching this schema: " + json.dumps(json_schema)


def _opt_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class OpenAICompatAdapter:
    def __init__(self, base_url: str) -> None:
        self._url = base_url.rstrip("/") + "/v1/chat/completions"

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
        import httpx

        headers = {"Content-Type": "application/json"}
        if api_key is not None:
            headers["Authorization"] = f"Bearer {api_key}"
        content = prompt + "\n\n" + _instruction(json_schema)
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": content}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "reply", "schema": json_schema, "strict": True},
            },
        }
        deadline = time.monotonic() + float(timeout_seconds)

        def _exchange() -> tuple[str | None, Any]:
            # One monotonic deadline covers the fallback request and the body
            # read; each request gets only the time that remains.
            try:
                with httpx.Client() as client:
                    resp = None
                    for attempt in (0, 1):
                        left = remaining(deadline)
                        if left <= 0:
                            return "timeout", None
                        resp = client.post(
                            self._url, headers=headers, json=body,
                            timeout=httpx.Timeout(left),
                        )
                        if attempt == 0 and resp.status_code == 400 and "response_format" in resp.text:
                            body.pop("response_format")
                            continue
                        break
                    assert resp is not None
                    if 200 <= resp.status_code < 300:
                        if remaining(deadline) <= 0:
                            return "timeout", None
                        return None, resp.json()
                    return "provider_error", None
            except httpx.TimeoutException:
                return "timeout", None
            except Exception:
                return "provider_error", None

        finished, outcome = run_bounded(_exchange, remaining(deadline))
        # Raise outside any except block so ``__context__`` stays empty.
        if not finished or outcome is None:
            raise AdapterError("timeout")
        failure, data = outcome
        if failure is not None:
            raise AdapterError(failure)  # type: ignore[arg-type]

        text: Any = None
        try:
            text = data["choices"][0]["message"]["content"]
        except Exception:
            text = None
        if not isinstance(text, str):
            raise AdapterError("provider_error")
        m = _FENCE.match(text)
        if m:
            text = m.group(1)
        parsed: Any = None
        decoded = False
        try:
            parsed = json.loads(text)
            decoded = True
        except ValueError:
            decoded = False
        if not decoded:
            raise AdapterError("not_json")

        usage = data.get("usage") if isinstance(data, dict) else None
        usage = usage if isinstance(usage, dict) else {}
        return AdapterResult(
            parsed=parsed,
            input_tokens=_opt_int(usage.get("prompt_tokens")),
            output_tokens=_opt_int(usage.get("completion_tokens")),
            cache_read_tokens=None,
            cache_write_tokens=None,
        )
