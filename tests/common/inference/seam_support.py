"""Shared fakes for the WP07 tests: config, scripted adapter, alert recorder."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from tests.common.inference.conftest import tmp_config  # noqa: E402

from scripts.common.alert_bus.model import AlertResult  # noqa: E402
from scripts.common.inference.adapters.base import AdapterError, AdapterResult  # noqa: E402
from scripts.common.inference.config import load_config  # noqa: E402
from scripts.common.inference.journal import (  # noqa: E402
    Journal,
    accounting_day_for,
    new_call_id,
    reserve_entry,
    settle_entry,
    utc_now,
)

KEY_EMAIL = "test-key-email-0001"
KEY_BULK = "test-key-bulk-0002"
SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["label"],
    "properties": {"label": {"type": "string", "enum": ["a", "b"]}},
    "additionalProperties": False,
}


def make_cfg(tmp_path: Path, **over: Any):
    """A loaded config plus fake key files under tmp_path (never real keys)."""
    (tmp_path / "key-email").write_text(KEY_EMAIL, encoding="utf-8")
    (tmp_path / "key-bulk").write_text(KEY_BULK, encoding="utf-8")
    sections: dict[str, Any] = {
        "budgets": {"bulk": {"daily_cap_usd": 1.0, "key_source": {"type": "file", "path": str(tmp_path / "key-bulk")}}},
        "prices": {
            "local-model": None,
        },
        "functions": {
            "email.classify": {"escalate_to": "email.classify_strong"},
            "email.classify_strong": {
                "kind": "decision", "provider": "anthropic", "model": "test-sonnet",
                "max_tokens": 1024, "temperature": 0, "budget_group": "email",
            },
            "smoke.echo": {
                "kind": "decision", "provider": "anthropic", "model": "test-haiku",
                "max_tokens": 64, "temperature": 0, "budget_group": "smoke",
            },
            "local.classify": {
                "kind": "decision", "provider": "local", "model": "local-model",
                "max_tokens": 256, "temperature": 0, "budget_group": "email",
            },
            "bulk.summarise": {
                "kind": "extraction", "provider": "anthropic", "model": "test-haiku",
                "max_tokens": 256, "temperature": 0, "budget_group": "bulk",
            },
        },
    }
    for key, val in over.items():
        if isinstance(val, dict) and isinstance(sections.get(key), dict):
            for name, sub in val.items():
                cur = sections[key].get(name)
                if isinstance(sub, dict) and isinstance(cur, dict):
                    cur.update(sub)
                else:
                    sections[key][name] = sub
        else:
            sections[key] = val
    sections["prices"].pop("local-model", None)
    return load_config(tmp_config(tmp_path, **sections))


def envelope(kind: str = "decided", value: Any = None, reason: str | None = None) -> dict[str, Any]:
    if kind == "decided":
        return {"outcome": "decided", "decision": value if value is not None else {"label": "a"}, "reason": None}
    return {"outcome": "undecided", "decision": None, "reason": reason}


def result(parsed: Any, inp: int | None = 100, out: int | None = 20) -> AdapterResult:
    return AdapterResult(parsed, inp, out, None, None)


class FakeAdapter:
    """Scripted adapter: each item is an AdapterResult, an Exception to raise, or a callable."""

    def __init__(self, *script: Any) -> None:
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []

    def complete(self, **kw: Any) -> AdapterResult:
        self.calls.append(kw)
        item = self.script.pop(0) if self.script else result(envelope())
        if callable(item):
            item = item()
        if isinstance(item, BaseException):
            raise item
        return item  # type: ignore[no-any-return]

    def factory(self, _type: str, _base: str | None) -> "FakeAdapter":
        return self


class Emitter:
    def __init__(self, *results: Any) -> None:
        self.results = list(results)
        self.alerts: list[Any] = []

    def __call__(self, alert: Any) -> Any:
        self.alerts.append(alert)
        r = self.results.pop(0) if self.results else AlertResult(ok=True)
        if isinstance(r, BaseException):
            raise r
        return r


def seed_spend(state_dir: Path, group: str, amount: float) -> None:
    """Journal a settled call costing `amount` today (reserve + settle)."""
    j = Journal(state_dir)
    now = utc_now()
    day = accounting_day_for(now)
    cid = new_call_id(now)
    j.append(reserve_entry(cid, 1, day, "email.classify", "anthropic", "test-haiku", group, amount, None, now=now), accounting_day=day)
    j.append(settle_entry(cid, 1, None, amount, "decided", None, None, False, None, now=now), accounting_day=day)


def journal_lines(state_dir: Path) -> list[str]:
    out: list[str] = []
    for f in sorted((state_dir / "journal").glob("*.jsonl")):
        out.extend(f.read_text(encoding="utf-8").splitlines())
    return out


def timeout_error() -> AdapterError:
    return AdapterError("timeout")
