"""`infer()`: the single entry point of the inference seam (FR-010 to FR-020).

Flow of one call: validate the request (pre-admission errors raise and journal
nothing), then up to two attempts. Each attempt reserves its maximum cost under
the journal lock, dispatches to the adapter, validates the reply in the seam,
and settles. The seam never follows `escalate_to` (FR-015).

C-007: callers must take NO mail action on anything but `Decided`. `Undecided`,
`Failed` and `Refused` all mean "leave the message alone".

Security (NFR-001): prompt and reply text are held only in local variables of
this module. Nothing here interpolates an exception, a prompt or a reply into a
message, a log line, an alert or the journal. Exceptions from adapters and the
validator are converted to flags inside their handlers and acted on outside
them, so no returned or raised object has a `__cause__` or `__context__`.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from scripts.common.alert_bus.model import Alert
from scripts.common.inference.adapters.base import Adapter, AdapterError, get_adapter, run_bounded
from scripts.common.inference.alerts import (
    AlertMarkers,
    budget_alert,
    budget_key,
    failure_alert,
    failure_key,
)
from scripts.common.inference.budget import RefusedInfo, admit, max_cost_usd, settle
from scripts.common.inference.config import FunctionConfig, InferenceConfig, load_config
from scripts.common.inference.envelope import ReplyInvalid, check_caller_schema, provider_schema, schema_json_bytes, validate_reply
from scripts.common.inference.journal import LOCK_TIMEOUT_SECONDS, Journal, JournalError, new_call_id, utc_now
from scripts.common.inference.keys import KeyError_, load_key
from scripts.common.inference.outcomes import (
    SUBJECT_REF_RE,
    ConfigError,
    Decided,
    Failed,
    InvalidSubjectRefError,
    Outcome,
    Refused,
    Undecided,
    UnknownFunctionError,
)

AdapterFactory = Callable[[str, "str | None"], Adapter]
Emit = Callable[[Alert], Any]
Clock = Callable[[], datetime]

_TOKEN_NAMES = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")


def _usage(result: Any) -> dict[str, int | None]:
    """Token counts from an adapter result; anything not a non-negative int is unknown."""
    usage: dict[str, int | None] = {}
    for name in _TOKEN_NAMES:
        value = getattr(result, name, None)
        ok = isinstance(value, int) and not isinstance(value, bool) and value >= 0
        usage[name] = value if ok else None
    return usage


def _bounded(call: Callable[[], Any], left: float) -> None:
    """Run one whole alert step on a daemon thread for at most `left` seconds.

    Production `emit()` ends in alert_bus `record_alert()`, which takes a
    blocking flock with no timeout, so only a wall-clock bound can honour the
    overall deadline. On overrun the thread is abandoned and the outcome is
    unchanged. The worker swallows every exception and returns None, so
    nothing escapes into the thread excepthook (which would print).
    """
    if left <= 0:
        return  # no time left: alerts are best effort

    def work() -> None:
        try:
            call()
        except Exception:  # noqa: BLE001 - an alert problem never changes the outcome
            return None
        return None

    run_bounded(work, left)


def _alert_failure(
    markers: AlertMarkers, fn: FunctionConfig, cause: str, emit: Emit | None, now: datetime,
    lock_timeout: float, left: float,
) -> None:
    _bounded(
        lambda: markers.maybe_alert(
            failure_key(fn.name), lambda: failure_alert(fn.name, cause), emit, now,
            lock_timeout=lock_timeout,
        ),
        left,
    )


def _alert_budget(
    markers: AlertMarkers, refused: RefusedInfo, emit: Emit | None, now: datetime,
    lock_timeout: float, left: float,
) -> None:
    _bounded(
        lambda: markers.maybe_alert(
            budget_key(refused.group),
            lambda: budget_alert(refused.group, refused.spent_usd, refused.cap_usd),
            emit,
            now,
            lock_timeout=lock_timeout,
        ),
        left,
    )


def _preflight(
    function: str,
    prompt: str,
    schema: dict[str, Any],
    subject_ref: str | None,
    cfg: InferenceConfig,
) -> tuple[FunctionConfig, float, dict[str, Any]]:
    """Pre-admission checks. Raises; nothing has been journaled or sent."""
    # Membership test, not get_function(): its `from None` inside an except
    # block still leaves __context__ = KeyError(<caller-supplied name>).
    if not isinstance(function, str) or function not in cfg.functions:
        raise UnknownFunctionError("unknown function")
    fn = cfg.functions[function]
    if subject_ref is not None and (
        not isinstance(subject_ref, str) or SUBJECT_REF_RE.match(subject_ref) is None
    ):
        raise InvalidSubjectRefError("invalid subject_ref")
    if subject_ref is None and fn.kind == "decision" and function.startswith("email."):
        raise InvalidSubjectRefError("subject_ref required for email decision functions")
    check_caller_schema(schema)
    if not isinstance(prompt, str):
        raise ConfigError("prompt must be text")
    prompt_bytes = len(prompt.encode("utf-8", errors="replace"))
    provider = cfg.providers[fn.provider]
    # The reservation covers the COMPLETE provider request: prompt plus the
    # schema the adapters send, not the prompt alone.
    wire_schema = provider_schema(fn.kind, schema)
    # Raises PromptTooLargeError / ConfigError before any spend.
    max_cost = max_cost_usd(
        fn, cfg.prices.get(fn.model), prompt_bytes, provider.local,
        schema_json_bytes=schema_json_bytes(wire_schema),
    )
    return fn, max_cost, wire_schema


def _load_key(cfg: InferenceConfig, fn: FunctionConfig) -> str | None:
    code = ""
    try:
        return load_key(cfg, fn.budget_group, local=cfg.providers[fn.provider].local)
    except KeyError_ as err:
        code = err.code
    # Raised outside the handler: no __context__ chain.
    raise ConfigError(code)


def _build_adapter(cfg: InferenceConfig, fn: FunctionConfig, factory: AdapterFactory) -> Adapter:
    provider = cfg.providers[fn.provider]
    failed = False
    try:
        return factory(provider.type, provider.base_url)
    except Exception:  # noqa: BLE001 - mapped to a fixed pre-admission error
        failed = True
    assert failed
    raise ConfigError("adapter_unavailable")


def infer(
    function: str,
    prompt: str,
    schema: dict[str, Any],
    subject_ref: str | None = None,
    truncated: bool = False,
    config: InferenceConfig | None = None,
    *,
    adapter_factory: AdapterFactory | None = None,
    emit: Emit | None = None,
    state_dir: Any = None,
    clock: Clock | None = None,
) -> Outcome:
    cfg = config if config is not None else load_config()
    fn, max_cost, wire_schema = _preflight(function, prompt, schema, subject_ref, cfg)
    api_key = _load_key(cfg, fn)
    adapter = _build_adapter(cfg, fn, adapter_factory or get_adapter)

    now_fn = clock or utc_now
    journal = Journal(state_dir)
    markers = AlertMarkers(state_dir)
    call_id = new_call_id(now_fn())
    deadline = time.monotonic() + 2 * fn.timeout_seconds + 10
    price = cfg.prices.get(fn.model)
    local = cfg.providers[fn.provider].local
    is_truncated = truncated is True

    def budget_left() -> float:
        """Seconds of the overall deadline left, read fresh before each blocking step."""
        return deadline - time.monotonic()

    def lock_wait() -> float:
        return min(LOCK_TIMEOUT_SECONDS, max(0.0, budget_left()))

    def fail(cause: str) -> Failed:
        _alert_failure(markers, fn, cause, emit, now_fn(), lock_wait(), budget_left())
        return Failed(cause)

    def close(
        attempt: int,
        day: str,
        usage: dict[str, int | None] | None,
        outcome: str,
        cause: str | None,
        reason: str | None,
        escalate_to: str | None,
    ) -> bool:
        """Settle one attempt. False when the journal write failed (NFR-006)."""
        try:
            settle(
                journal, call_id, attempt, day, usage, None if local else price,
                outcome, cause, reason, is_truncated, escalate_to,
                max_cost_usd=0.0 if local else max_cost, now=now_fn(),
                lock_timeout=lock_wait(),
            )
        except JournalError:
            return False
        return True

    for attempt in (1, 2):
        if attempt == 2 and budget_left() < 1:
            return fail("schema_invalid")
        admitted: Any = None
        admit_failed = False
        try:
            admitted = admit(
                journal, cfg, fn, attempt, call_id, max_cost, subject_ref, now=now_fn(),
                lock_timeout=lock_wait(),
            )
        except JournalError:
            admit_failed = True
        if admit_failed:
            return fail("record_write_failed")
        if isinstance(admitted, RefusedInfo):
            _alert_budget(markers, admitted, emit, now_fn(), lock_wait(), budget_left())
            return Refused("budget_exhausted", admitted.group, admitted.spent_usd, admitted.cap_usd)

        left = budget_left()  # fresh: admission may have waited on the lock
        if left < 1:
            # No time to call the provider; close the reservation at its maximum.
            if not close(attempt, admitted.accounting_day, None, "failed", "timeout", None, None):
                return fail("record_write_failed")
            return fail("timeout")

        # Dispatch. Provider exceptions become a fixed cause inside the handler
        # and are acted on after it.
        result: Any = None
        error_cause: str | None = None
        try:
            result = adapter.complete(
                model=fn.model,
                prompt=prompt,
                json_schema=wire_schema,
                max_tokens=fn.max_tokens,
                temperature=fn.temperature,
                timeout_seconds=max(1, min(fn.timeout_seconds, int(left))),
                api_key=api_key,
            )
        except AdapterError as err:
            error_cause = err.cause
        except Exception:  # noqa: BLE001 - unknown adapter bug: treat as provider error
            error_cause = "provider_error"

        if error_cause in ("timeout", "provider_error"):
            # Tokens unknown: settle charges the attempt's maximum.
            if not close(attempt, admitted.accounting_day, None, "failed", error_cause, None, None):
                return fail("record_write_failed")
            return fail(error_cause)

        invalid = error_cause == "not_json"
        decision: Decided | Undecided | None = None
        if not invalid:
            try:
                decision = validate_reply(fn.kind, schema, result.parsed)
            except Exception:  # noqa: BLE001 - ReplyInvalid, or a validator limit: invalid either way
                invalid = True
        usage = None if error_cause else _usage(result)

        if invalid or decision is None:
            if not close(attempt, admitted.accounting_day, usage, "failed", "schema_invalid", None, None):
                return fail("record_write_failed")
            if attempt == 1:
                continue
            return fail("schema_invalid")

        if isinstance(decision, Undecided):
            if not close(
                attempt, admitted.accounting_day, usage, "undecided", None,
                decision.reason, fn.escalate_to,
            ):
                return fail("record_write_failed")
            return Undecided(decision.reason, fn.escalate_to)
        if not close(attempt, admitted.accounting_day, usage, "decided", None, None, None):
            return fail("record_write_failed")
        return decision

    return fail("schema_invalid")  # unreachable: attempt 2 always returns


__all__ = ["infer", "ReplyInvalid"]
