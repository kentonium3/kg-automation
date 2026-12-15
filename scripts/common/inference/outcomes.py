"""Outcome types, fixed code sets and pre-admission errors for the inference seam.

Everything here is an identifier or an enum member. No type in this module has
a field that can hold message content (NFR-001).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

UNDECIDED_REASONS: tuple[str, ...] = (
    "ambiguous_intent",
    "body_truncated",
    "conflicting_signals",
    "unfamiliar_sender_pattern",
    "other",
)
FAILED_CAUSES: tuple[str, ...] = (
    "schema_invalid",
    "timeout",
    "provider_error",
    "record_write_failed",
    "config_error",
)
REFUSED_CAUSES: tuple[str, ...] = ("budget_exhausted",)

# \Z not $: "$" would also accept a trailing newline.
SUBJECT_REF_RE = re.compile(r"^gmail:[0-9a-f]{8,32}\Z")


class InferenceError(Exception):
    """Base for errors raised before admission. Messages carry identifiers only."""


class UnknownFunctionError(InferenceError):
    """The caller named a function that is not in the config."""


class ConfigError(InferenceError):
    """The config is invalid, or a caller schema is invalid."""


class InvalidSubjectRefError(InferenceError):
    """`subject_ref` is neither None nor a `gmail:<hex>` reference."""


def _require_member(field: str, value: str, allowed: tuple[str, ...]) -> None:
    if value not in allowed:
        raise ValueError(f"{field} must be one of {allowed}")


@dataclass(frozen=True)
class Decided:
    value: Any


@dataclass(frozen=True)
class Undecided:
    reason: str
    escalate_to: str | None = None

    def __post_init__(self) -> None:
        _require_member("reason", self.reason, UNDECIDED_REASONS)


@dataclass(frozen=True)
class Failed:
    cause: str

    def __post_init__(self) -> None:
        _require_member("cause", self.cause, FAILED_CAUSES)


@dataclass(frozen=True)
class Refused:
    cause: str
    group: str
    spent_usd: float
    cap_usd: float

    def __post_init__(self) -> None:
        _require_member("cause", self.cause, REFUSED_CAUSES)


Outcome = Decided | Undecided | Failed | Refused
