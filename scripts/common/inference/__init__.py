"""Felix inference seam: public API.

C-007: callers must take NO mail action on anything but `Decided`.
`Undecided`, `Failed` and `Refused` all mean "leave the message alone".
"""

from scripts.common.inference.budget import PromptTooLargeError
from scripts.common.inference.config import InferenceConfig, load_config
from scripts.common.inference.outcomes import (
    UNDECIDED_REASONS,
    ConfigError,
    Decided,
    Failed,
    InvalidSubjectRefError,
    Outcome,
    Refused,
    Undecided,
    UnknownFunctionError,
)
from scripts.common.inference.seam import infer

__all__ = [
    "UNDECIDED_REASONS",
    "ConfigError",
    "Decided",
    "Failed",
    "InferenceConfig",
    "InvalidSubjectRefError",
    "Outcome",
    "PromptTooLargeError",
    "Refused",
    "Undecided",
    "UnknownFunctionError",
    "infer",
    "load_config",
]
