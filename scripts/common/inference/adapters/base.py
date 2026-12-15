"""Adapter protocol, result type, error type and factory.

Deviation from contracts/inference-seam-api.md: the contract lists a ``text``
field on ``AdapterResult``. This module carries ``parsed`` (the decoded JSON)
instead, so raw reply text never leaves the adapter and cannot reach a log or
journal by accident. Adapters never validate ``parsed`` against the caller's
schema (the seam does that) and never retry for schema reasons.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypeVar, get_args

T = TypeVar("T")

Cause = Literal["timeout", "provider_error", "not_json"]
_CAUSES: frozenset[str] = frozenset(get_args(Cause))


@dataclass(frozen=True)
class AdapterResult:
    parsed: Any
    input_tokens: int | None
    output_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None


class AdapterError(Exception):
    """A provider call failed. ``str(err)`` is a fixed code and nothing else.

    Raise outside any except block (``from None`` alone leaves ``__context__`` set) so the provider exception (which may carry
    prompt or reply text) is not attached as ``__cause__``/``__context__``.
    """

    def __init__(self, cause: Cause) -> None:
        if cause not in _CAUSES:
            raise ValueError("unknown adapter error cause")
        super().__init__(f"adapter_error:{cause}")
        self.cause: Cause = cause


def run_bounded(fn: Callable[[], T], seconds: float) -> tuple[bool, T | None]:
    """Run ``fn`` on a daemon thread and wait at most ``seconds`` of wall clock.

    Returns ``(True, value)`` or ``(False, None)`` on overrun. ``fn`` must
    classify its own failures and return plain values (never raise provider
    exceptions across the thread boundary). An overrun worker is abandoned; its
    own transport timeouts end it shortly after. This gives the adapters a hard
    elapsed-time bound that per-operation httpx timeouts do not.
    """
    box: list[T] = []

    def _target() -> None:
        box.append(fn())

    t = threading.Thread(target=_target, daemon=True)
    t.start()
    t.join(max(seconds, 0.001))
    if t.is_alive() or not box:
        return False, None
    return True, box[0]


def remaining(deadline: float) -> float:
    """Seconds left before a ``time.monotonic()`` deadline (may be <= 0)."""
    return deadline - time.monotonic()


class Adapter(Protocol):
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
    ) -> AdapterResult: ...


def get_adapter(provider_type: str, base_url: str | None) -> Adapter:
    """Return the adapter for ``provider_type`` ("anthropic" or "openai_compatible")."""
    if provider_type == "anthropic":
        from scripts.common.inference.adapters.anthropic_adapter import AnthropicAdapter

        return AnthropicAdapter()
    if provider_type == "openai_compatible":
        if not base_url:
            raise ValueError("openai_compatible provider requires base_url")
        from scripts.common.inference.adapters.openai_compat_adapter import (
            OpenAICompatAdapter,
        )

        return OpenAICompatAdapter(base_url)
    raise ValueError(f"unknown provider type: {provider_type!r}")
