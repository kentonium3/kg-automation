"""Load and validate the inference functions config (`functions.yaml`).

Order: JSON Schema (all errors), then cross-references and cross-field policy,
then one ConfigError listing every problem (FR-011). Messages name config
paths and keywords only, never values quoted by the validator.
"""

from __future__ import annotations

import json
import math
import os
import posixpath
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from scripts.common.inference.outcomes import ConfigError, UnknownFunctionError

CONFIG_ENV = "FELIX_INFERENCE_CONFIG"
_PKG_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = _PKG_DIR / "functions.yaml"
SCHEMA_PATH = _PKG_DIR / "functions-config.schema.json"

SHARED_KEY_PATH = "/data/services/openclaw/secrets/anthropic"
DEFAULT_TIMEOUT_SECONDS = 60
EMAIL_MAX_TOKENS = 2048


@dataclass(frozen=True)
class KeySource:
    type: str
    path: str


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    type: str
    local: bool
    base_url: str | None = None


@dataclass(frozen=True)
class BudgetGroup:
    name: str
    daily_cap_usd: float
    key_source: KeySource


@dataclass(frozen=True)
class Price:
    model: str
    input_per_mtok: float
    output_per_mtok: float
    cache_read_per_mtok: float | None
    cache_write_per_mtok: float | None
    effective_date: str


@dataclass(frozen=True)
class FunctionConfig:
    name: str
    kind: str
    provider: str
    model: str
    max_tokens: int
    temperature: float
    budget_group: str
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    escalate_to: str | None = None


@dataclass(frozen=True)
class InferenceConfig:
    providers: dict[str, ProviderConfig]
    budgets: dict[str, BudgetGroup]
    prices: dict[str, Price]
    functions: dict[str, FunctionConfig]

    def get_function(self, name: str) -> FunctionConfig:
        # Raised outside any handler so no KeyError(<name>) lands in __context__.
        fn = self.functions.get(name) if isinstance(name, str) else None
        if fn is None:
            raise UnknownFunctionError("unknown function")
        return fn


def _path(error: Any) -> str:
    return "/".join(str(p) for p in error.absolute_path) or "<root>"


def _schema_errors(data: Any) -> list[str]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return sorted(f"{_path(e)}: schema violation ({e.validator})" for e in validator.iter_errors(data))


def _escalation_errors(functions: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for name, fn in functions.items():
        target = fn.get("escalate_to")
        if not isinstance(target, str):
            continue
        if target == name:
            errors.append(f"functions/{name}: escalate_to names itself")
            continue
        if target not in functions:
            errors.append(f"functions/{name}: escalate_to names unknown function {target}")
            continue
        seen = {name}
        cur: str | None = target
        while cur is not None:
            if cur in seen:
                errors.append(f"functions/{name}: escalate_to forms a cycle")
                break
            seen.add(cur)
            nxt = (functions.get(cur) or {}).get("escalate_to")
            cur = nxt if isinstance(nxt, str) and nxt in functions else None
    return errors


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _nonfinite_errors(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for gname, group in _items(data.get("budgets")):
        cap = group.get("daily_cap_usd")
        if _is_num(cap) and not math.isfinite(cap):
            errors.append(f"budgets/{gname}: daily_cap_usd must be finite")
    for model, price in _items(data.get("prices")):
        for field in ("input_per_mtok", "output_per_mtok", "cache_read_per_mtok", "cache_write_per_mtok"):
            val = price.get(field)
            if _is_num(val) and not math.isfinite(val):
                errors.append(f"prices/{model}: {field} must be finite")
    for fname, fn in _items(data.get("functions")):
        temp = fn.get("temperature")
        if _is_num(temp) and not math.isfinite(temp):
            errors.append(f"functions/{fname}: temperature must be finite")
    return errors


def _items(section: Any) -> list[tuple[str, dict[str, Any]]]:
    """(name, mapping) pairs for entries whose shape is usable; others are skipped."""
    if not isinstance(section, dict):
        return []
    return [(str(k), v) for k, v in section.items() if isinstance(v, dict)]


def _is_canonical_abs(path: str) -> bool:
    """Exactly one leading slash; no empty, `.` or `..` segments; no trailing slash."""
    if not path.startswith("/") or path.startswith("//"):
        return False
    return all(seg not in ("", ".", "..") for seg in path[1:].split("/"))


def _names_shared_key(path: str) -> bool:
    # Linux resolves any run of leading slashes to the same root, so collapse them.
    return posixpath.normpath("/" + path.lstrip("/")) == SHARED_KEY_PATH


def _policy_errors(data: dict[str, Any]) -> list[str]:
    """Cross-reference and policy checks that tolerate fields the schema rejected."""
    errors: list[str] = _nonfinite_errors(data)
    providers = dict(_items(data.get("providers")))
    budgets = dict(_items(data.get("budgets")))
    prices = data.get("prices") if isinstance(data.get("prices"), dict) else {}
    functions = dict(_items(data.get("functions")))

    for pname, prov in providers.items():
        if prov.get("type") == "anthropic" and prov.get("local") is True:
            errors.append(f"providers/{pname}: an anthropic provider cannot be local")

    for fname, fn in functions.items():
        where = f"functions/{fname}"
        pname, model, group = fn.get("provider"), fn.get("model"), fn.get("budget_group")
        if isinstance(pname, str):
            prov = providers.get(pname)
            if prov is None:
                errors.append(f"{where}: unknown provider {pname}")
            elif prov.get("local") is False and isinstance(model, str) and model not in prices:
                errors.append(f"{where}: model {model} has no prices entry")
        if isinstance(group, str) and group not in budgets:
            errors.append(f"{where}: unknown budget_group {group}")
        family = fname.split(".", 1)[0]
        max_tokens = fn.get("max_tokens")
        if family == "email":
            if isinstance(group, str) and group != "email":
                errors.append(f"{where}: email.* functions must use budget_group email")
            if _is_num(max_tokens) and max_tokens > EMAIL_MAX_TOKENS:
                errors.append(f"{where}: email.* max_tokens must be <= {EMAIL_MAX_TOKENS}")
        elif family == "smoke" and isinstance(group, str) and group != "smoke":
            errors.append(f"{where}: smoke.* functions must use budget_group smoke")

    for gname, bgroup in budgets.items():
        key_source = bgroup.get("key_source")
        path = key_source.get("path") if isinstance(key_source, dict) else None
        if not isinstance(path, str):
            continue
        if not _is_canonical_abs(path):
            errors.append(
                f"budgets/{gname}: key_source path must be canonical absolute "
                "(one leading slash; no empty, . or .. segments; no trailing slash)"
            )
        if gname in ("email", "smoke") and _names_shared_key(path):
            errors.append(f"budgets/{gname}: key_source must not be the shared key file")

    errors.extend(_escalation_errors(functions))
    return errors


def _build(data: dict[str, Any]) -> InferenceConfig:
    providers = {
        n: ProviderConfig(n, p["type"], p["local"], p.get("base_url"))
        for n, p in data["providers"].items()
    }
    budgets = {
        n: BudgetGroup(n, float(b["daily_cap_usd"]), KeySource(**b["key_source"]))
        for n, b in data["budgets"].items()
    }
    prices = {
        m: Price(
            m,
            float(p["input_per_mtok"]),
            float(p["output_per_mtok"]),
            p.get("cache_read_per_mtok"),
            p.get("cache_write_per_mtok"),
            str(p["effective_date"]),
        )
        for m, p in data["prices"].items()
    }
    functions = {
        n: FunctionConfig(
            name=n,
            kind=f["kind"],
            provider=f["provider"],
            model=f["model"],
            max_tokens=f["max_tokens"],
            temperature=float(f["temperature"]),
            budget_group=f["budget_group"],
            timeout_seconds=f.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS),
            escalate_to=f.get("escalate_to"),
        )
        for n, f in data["functions"].items()
    }
    return InferenceConfig(providers, budgets, prices, functions)


def _resolve(path: str | Path | None) -> Path:
    if path is not None:
        return Path(path)
    env = os.environ.get(CONFIG_ENV)
    return Path(env) if env else DEFAULT_CONFIG_PATH


def load_config(path: str | Path | None = None) -> InferenceConfig:
    """Load config from `path`, else $FELIX_INFERENCE_CONFIG, else the repo default."""
    cfg_path = _resolve(path)
    try:
        text = cfg_path.read_text(encoding="utf-8")
        data = yaml.load(text, Loader=_StrLoader)  # noqa: S506  (SafeLoader subclass)
    except OSError:
        raise ConfigError(f"config file unreadable: {cfg_path}") from None
    except yaml.YAMLError:
        raise ConfigError(f"config file is not valid YAML: {cfg_path}") from None
    errors = _schema_errors(data)
    if isinstance(data, dict):
        errors = errors + _policy_errors(data)
    if errors:
        raise ConfigError("invalid config:\n" + "\n".join(f"- {e}" for e in errors))
    return _build(data)


class _StrLoader(yaml.SafeLoader):
    """SafeLoader that keeps timestamps as strings so `effective_date` stays a string."""


_StrLoader.yaml_implicit_resolvers = {
    k: [(tag, rx) for tag, rx in v if tag != "tag:yaml.org,2002:timestamp"]
    for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
