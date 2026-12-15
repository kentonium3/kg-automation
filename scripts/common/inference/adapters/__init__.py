"""Provider adapters for the inference seam (WP05)."""

from scripts.common.inference.adapters.base import (
    Adapter,
    AdapterError,
    AdapterResult,
    get_adapter,
)

__all__ = ["Adapter", "AdapterError", "AdapterResult", "get_adapter"]
