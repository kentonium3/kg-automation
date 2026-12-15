"""Budget admission by reservation (R12 #3, #4, #15; FR-019).

Admission reads the journal, decides and appends inside ONE lock hold, so
concurrent processes cannot overshoot the cap.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from scripts.common.inference.config import FunctionConfig, InferenceConfig, Price
from scripts.common.inference.journal import (
    LOCK_TIMEOUT_SECONDS,
    Journal,
    JournalError,
    accounting_day_for,
    refused_entry,
    reserve_entry,
    settle_entry,
    utc_now,
)
from scripts.common.inference.outcomes import ConfigError, InferenceError

MAX_PROMPT_BYTES = 96 * 1024
# Byte-level BPE never yields more tokens than UTF-8 bytes, so the byte count of
# the whole request is a hard ceiling on its input tokens (finite because the
# prompt and the caller schema are both size-limited before admission).
# Fixed allowance for the adapters' own text: system/tool instruction, tool
# name and description, message framing.
REQUEST_OVERHEAD_BYTES = 4096
# The Anthropic tool path carries the schema as tool input_schema and the
# OpenAI-compatible path repeats it in the instruction text: count it twice.
SCHEMA_COPIES = 2
# Float-sum tolerance: one nano-dollar. "Exactly at the cap" is admitted.
_EPS = 1e-9


class PromptTooLargeError(InferenceError):
    """Prompt exceeds the 96 KB admission limit (pre-admission error)."""


@dataclass(frozen=True)
class Admitted:
    accounting_day: str
    max_cost_usd: float


@dataclass(frozen=True)
class RefusedInfo:
    group: str
    spent_usd: float
    cap_usd: float


def request_bytes_bound(prompt_bytes: int, schema_json_bytes: int) -> int:
    """Model-input allowance in bytes, used as the input-token ceiling for reservations.

    Counts the UTF-8 bytes of the text the model reads (prompt, caller schema
    twice because the OpenAI-compatible adapter repeats it in its instruction,
    plus a fixed allowance for adapter system/tool text). Byte-level BPE never
    yields more tokens than bytes, so this bounds input tokens. It is NOT a
    ceiling on serialized HTTP body size: JSON transport escaping (backslashes,
    control characters) can make the wire body larger, but escaping is removed
    before tokenization and does not add billed tokens.
    """
    return prompt_bytes + SCHEMA_COPIES * schema_json_bytes + REQUEST_OVERHEAD_BYTES


def max_cost_usd(
    fn: FunctionConfig,
    price: Price | None,
    prompt_bytes: int,
    local: bool,
    *,
    schema_json_bytes: int = 0,
) -> float:
    """Worst-case cost of one attempt: every request byte billed as an input token."""
    for value in (prompt_bytes, schema_json_bytes):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("byte counts must be non-negative ints")
    if prompt_bytes > MAX_PROMPT_BYTES:
        raise PromptTooLargeError("prompt_too_large")
    if local:
        return 0.0
    if price is None:
        raise ConfigError("missing_price")
    input_tokens = request_bytes_bound(prompt_bytes, schema_json_bytes)
    cost = input_tokens / 1e6 * price.input_per_mtok + (
        fn.max_tokens / 1e6 * price.output_per_mtok
    )
    if not math.isfinite(cost) or cost < 0:
        raise ConfigError("invalid_price")
    return cost


def admit(
    journal: Journal,
    cfg: InferenceConfig,
    fn: FunctionConfig,
    attempt: int,
    call_id: str,
    max_cost: float,
    subject_ref: str | None,
    now: datetime | None = None,
    lock_timeout: float = LOCK_TIMEOUT_SECONDS,
) -> Admitted | RefusedInfo:
    now = now or utc_now()
    day = accounting_day_for(now)
    provider = cfg.providers[fn.provider]
    group = cfg.budgets[fn.budget_group]
    cost = 0.0 if provider.local else max_cost
    if not math.isfinite(cost) or cost < 0:
        raise JournalError("invalid_entry")
    with journal.locked(lock_timeout):
        refused: RefusedInfo | None = None
        if not provider.local:
            # Corrupt journal -> fail closed (JournalError('journal_corrupt')).
            spent = journal.spent_checked(group.name, day)
            if spent + cost > group.daily_cap_usd + _EPS:
                refused = RefusedInfo(group.name, spent, group.daily_cap_usd)
        if refused is not None:
            journal.append(
                refused_entry(call_id, fn.name, fn.provider, fn.model, fn.budget_group, now=now),
                accounting_day=day,
            )
            return refused
        entry = reserve_entry(
            call_id, attempt, day, fn.name, fn.provider, fn.model, fn.budget_group,
            cost, subject_ref, now=now,
        )
        journal.append(entry, accounting_day=day)
    return Admitted(day, cost)


def actual_cost(price: Price | None, usage: dict[str, int | None], max_cost: float) -> float:
    """Cost from tokens; the reservation's max when tokens are unknown."""
    inp, out = usage.get("input_tokens"), usage.get("output_tokens")
    if price is None or inp is None or out is None:
        return max_cost
    cr = usage.get("cache_read_tokens") or 0
    cw = usage.get("cache_write_tokens") or 0
    cr_price = price.cache_read_per_mtok if price.cache_read_per_mtok is not None else price.input_per_mtok
    cw_price = price.cache_write_per_mtok if price.cache_write_per_mtok is not None else price.input_per_mtok
    return (
        inp * price.input_per_mtok + out * price.output_per_mtok + cr * cr_price + cw * cw_price
    ) / 1e6


def settle(
    journal: Journal,
    call_id: str,
    attempt: int,
    accounting_day: str,
    usage: dict[str, int | None] | None,
    price: Price | None,
    outcome: str,
    cause: str | None,
    reason: str | None,
    truncated: bool,
    escalate_to: str | None,
    *,
    max_cost_usd: float,
    now: datetime | None = None,
    lock_timeout: float = LOCK_TIMEOUT_SECONDS,
) -> float:
    """Append the settle for a reserved attempt; return the cost charged."""
    usage = usage or {}
    cost = actual_cost(price, usage, max_cost_usd)
    entry = settle_entry(
        call_id, attempt, usage, cost, outcome, cause, reason, truncated, escalate_to, now=now
    )
    journal.append(entry, accounting_day=accounting_day, lock_timeout=lock_timeout)
    return cost
