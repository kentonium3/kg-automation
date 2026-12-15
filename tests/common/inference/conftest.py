"""Shared fixtures for inference tests. `tmp_config` keeps a stable signature."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml


def base_config(tmp_path: Path) -> dict[str, Any]:
    return {
        "version": 1,
        "providers": {
            "anthropic": {"type": "anthropic", "local": False},
            "local": {"type": "openai_compatible", "base_url": "http://127.0.0.1:1", "local": True},
        },
        "budgets": {
            "email": {
                "daily_cap_usd": 3.0,
                "key_source": {"type": "file", "path": str(tmp_path / "key-email")},
            },
            "smoke": {
                "daily_cap_usd": 0.05,
                "key_source": {"type": "file", "path": str(tmp_path / "key-email")},
            },
        },
        "prices": {
            "test-haiku": {
                "input_per_mtok": 1.0,
                "output_per_mtok": 5.0,
                "cache_read_per_mtok": 0.1,
                "cache_write_per_mtok": 1.25,
                "effective_date": "2026-12-15",
            },
            "test-sonnet": {
                "input_per_mtok": 3.0,
                "output_per_mtok": 15.0,
                "cache_read_per_mtok": 0.3,
                "cache_write_per_mtok": 3.75,
                "effective_date": "2026-12-15",
            },
        },
        "functions": {
            "email.classify": {
                "kind": "decision",
                "provider": "anthropic",
                "model": "test-haiku",
                "max_tokens": 1024,
                "temperature": 0,
                "budget_group": "email",
            },
            "email.extract": {
                "kind": "extraction",
                "provider": "anthropic",
                "model": "test-haiku",
                "max_tokens": 1024,
                "temperature": 0,
                "budget_group": "email",
            },
        },
    }


def _merge(base: dict[str, Any], over: dict[str, Any]) -> None:
    for key, val in over.items():
        if val is None:
            base.pop(key, None)
        elif isinstance(val, dict) and isinstance(base.get(key), dict):
            _merge(base[key], val)
        else:
            base[key] = copy.deepcopy(val)


def tmp_config(tmp_path: Path, **overrides: Any) -> Path:
    """Write a valid minimal config under tmp_path and return its path.

    Overrides deep-merge into the base by top-level section; a value of None
    deletes that key. Example: ``tmp_config(p, functions={"email.classify": {"max_tokens": 0}})``.
    """
    data = base_config(tmp_path)
    _merge(data, overrides)
    path = tmp_path / "functions.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path
