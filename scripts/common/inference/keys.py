"""API key selection by budget group (FR-021). Keys never appear in errors or logs."""

from __future__ import annotations

import os
import posixpath
from pathlib import Path

from scripts.common.inference.config import SHARED_KEY_PATH, InferenceConfig
from scripts.common.inference.outcomes import InferenceError

KEY_CODES = ("key_unavailable", "key_shared_forbidden")
_ISOLATED_GROUPS = ("email", "smoke")


class KeyError_(InferenceError):  # noqa: N801 - name fixed by the WP
    """Fixed-code key failure; `str(error)` is the code only."""

    def __init__(self, code: str) -> None:
        if code not in KEY_CODES:
            raise ValueError("unknown key error code")
        super().__init__(code)
        self.code = code


def _is_shared(path: str) -> bool:
    norm = posixpath.normpath("/" + path.lstrip("/"))
    return norm == SHARED_KEY_PATH or os.path.realpath(path) == SHARED_KEY_PATH


def load_key(cfg: InferenceConfig, group: str, *, local: bool = False) -> str | None:
    """Return the group's key, or None for a local provider."""
    if local:
        return None
    budget = cfg.budgets.get(group)
    if budget is None:
        raise KeyError_("key_unavailable")
    path = budget.key_source.path
    if group in _ISOLATED_GROUPS and _is_shared(path):
        raise KeyError_("key_shared_forbidden")
    key = ""
    try:
        key = Path(path).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        key = ""
    if not key:
        raise KeyError_("key_unavailable")
    return key
