import pytest

from scripts.common.inference.config import (
    DEFAULT_CONFIG_PATH,
    SHARED_KEY_PATH,
    load_config,
)
from scripts.common.inference.outcomes import ConfigError, UnknownFunctionError
from tests.common.inference.conftest import tmp_config


def fn(**kw):
    return {"functions": {"email.classify": kw}}


def test_repo_default_loads():
    cfg = load_config(DEFAULT_CONFIG_PATH)
    assert cfg.get_function("email.classify").escalate_to == "email.classify_strong"
    assert cfg.get_function("smoke.echo").budget_group == "smoke"
    assert cfg.functions["email.classify"].timeout_seconds == 60
    for f in cfg.functions.values():
        assert f.model in cfg.prices


def test_env_override_wins(tmp_path, monkeypatch):
    path = tmp_config(tmp_path)
    monkeypatch.setenv("FELIX_INFERENCE_CONFIG", str(path))
    cfg = load_config()
    assert set(cfg.functions) == {"email.classify", "email.extract"}


def test_explicit_path_beats_env(tmp_path, monkeypatch):
    monkeypatch.setenv("FELIX_INFERENCE_CONFIG", str(tmp_path / "missing.yaml"))
    assert "smoke.echo" in load_config(DEFAULT_CONFIG_PATH).functions


def test_valid_minimal_loads_with_default_timeout(tmp_path):
    cfg = load_config(tmp_config(tmp_path))
    assert cfg.functions["email.extract"].timeout_seconds == 60
    assert cfg.prices["test-haiku"].effective_date == "2026-12-15"


def test_unknown_function_error(tmp_path):
    cfg = load_config(tmp_config(tmp_path))
    with pytest.raises(UnknownFunctionError):
        cfg.get_function("nope.nothing")


def test_missing_file_is_config_error(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "absent.yaml")


@pytest.mark.parametrize(
    "overrides, fragment",
    [
        (fn(provider="ghost"), "unknown provider"),
        (fn(model=None), "schema violation (required)"),
        (fn(max_tokens=0), "max_tokens"),
        (fn(max_tokens=9000), "max_tokens"),
        (fn(temperature=1.5), "temperature"),
        (fn(budget_group="ghost"), "unknown budget_group"),
        (fn(escalate_to="email.classify"), "names itself"),
        (fn(escalate_to="ghost.fn"), "unknown function"),
        (fn(model="no-price-model"), "no prices entry"),
        (fn(budget_group="smoke"), "must use budget_group email"),
        (fn(max_tokens=4096), "max_tokens must be <= 2048"),
        ({"providers": {"anthropic": {"local": True}}}, "cannot be local"),
        ({"functions": {"smoke.echo": {
            "kind": "decision", "provider": "anthropic", "model": "test-haiku",
            "max_tokens": 64, "temperature": 0, "budget_group": "email"}}},
         "must use budget_group smoke"),
    ],
)
def test_rejections(tmp_path, overrides, fragment):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, **overrides))
    assert fragment in str(exc.value)


def test_escalate_cycle(tmp_path):
    over = {"functions": {
        "email.classify": {"escalate_to": "email.extract"},
        "email.extract": {"escalate_to": "email.classify"},
    }}
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, **over))
    assert "cycle" in str(exc.value)


def test_escalate_chain_without_cycle_loads(tmp_path):
    cfg = load_config(tmp_config(tmp_path, functions={"email.classify": {"escalate_to": "email.extract"}}))
    assert cfg.get_function("email.classify").escalate_to == "email.extract"


@pytest.mark.parametrize("group", ["email", "smoke"])
def test_group_pointing_at_shared_key(tmp_path, group):
    over = {"budgets": {group: {"key_source": {"path": SHARED_KEY_PATH}}}}
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, **over))
    assert "shared key" in str(exc.value)


def test_multiple_errors_reported_together(tmp_path):
    over = fn(provider="ghost", max_tokens=0, budget_group="ghost")
    over["budgets"] = {"email": {"key_source": {"path": SHARED_KEY_PATH}}}
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, **over))
    text = str(exc.value)
    assert "max_tokens" in text
    assert "unknown provider" in text and "unknown budget_group" in text and "shared key" in text


def test_multiple_schema_errors_reported_together(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, **fn(max_tokens=0, temperature=1.5)))
    text = str(exc.value)
    assert "max_tokens" in text and "temperature" in text


def test_local_provider_model_needs_no_price(tmp_path):
    over = {"functions": {"email.classify": {"provider": "local", "model": "whatever-local"}}}
    cfg = load_config(tmp_config(tmp_path, **over))
    assert cfg.get_function("email.classify").model == "whatever-local"


def test_error_message_does_not_quote_values(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, **fn(temperature="SECRET-VALUE-77")))
    assert "SECRET-VALUE-77" not in str(exc.value)


@pytest.mark.parametrize(
    "path",
    [
        SHARED_KEY_PATH + "/",
        "/" + SHARED_KEY_PATH,
        "//" + SHARED_KEY_PATH,
        "/data/services/openclaw/secrets/./anthropic",
        "/data/services/openclaw//secrets/anthropic",
        "/data/services/openclaw/secrets/../secrets/anthropic",
        "/data/services/openclaw/x/../secrets/anthropic",
    ],
)
@pytest.mark.parametrize("group", ["email", "smoke"])
def test_equivalent_shared_key_paths_rejected(tmp_path, group, path):
    over = {"budgets": {group: {"key_source": {"path": path}}}}
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, **over))
    assert "shared key" in str(exc.value)


def test_dotdot_segments_rejected_even_if_not_shared(tmp_path):
    over = {"budgets": {"email": {"key_source": {"path": "/data/x/../y"}}}}
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, **over))
    assert "canonical absolute" in str(exc.value)


@pytest.mark.parametrize("bad", [float("inf"), float("nan"), float("-inf")])
def test_nonfinite_cap_rejected(tmp_path, bad):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, budgets={"email": {"daily_cap_usd": bad}}))
    assert "daily_cap_usd" in str(exc.value)


@pytest.mark.parametrize("field", ["input_per_mtok", "output_per_mtok", "cache_read_per_mtok", "cache_write_per_mtok"])
@pytest.mark.parametrize("bad", [float("inf"), float("nan")])
def test_nonfinite_price_rejected(tmp_path, field, bad):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, prices={"test-haiku": {field: bad}}))
    assert field in str(exc.value)


def test_nonfinite_temperature_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_config(tmp_path, **fn(temperature=float("nan"))))


def test_nonfinite_from_yaml_literals(tmp_path):
    path = tmp_config(tmp_path)
    text = path.read_text().replace("daily_cap_usd: 3.0", "daily_cap_usd: .inf")
    path.write_text(text)
    with pytest.raises(ConfigError):
        load_config(path)


def test_bad_effective_date_rejected(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, prices={"test-haiku": {"effective_date": "not-a-date"}}))
    assert "effective_date" in str(exc.value) and "format" in str(exc.value)


def test_impossible_calendar_date_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_config(tmp_path, prices={"test-haiku": {"effective_date": "2026-13-45"}}))


def test_policy_errors_survive_malformed_sections(tmp_path):
    # A non-mapping function entry and a non-string escalate_to must not crash the collector.
    over = {"functions": {"email.classify": {"escalate_to": ["x"]}, "email.extract": "oops"}}
    with pytest.raises(ConfigError):
        load_config(tmp_config(tmp_path, **over))


@pytest.mark.parametrize("prefix", ["/", "//", "///"])
@pytest.mark.parametrize("group", ["email", "smoke"])
def test_extra_leading_slashes_on_shared_key_rejected(tmp_path, group, prefix):
    path = prefix + SHARED_KEY_PATH.lstrip("/")
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, budgets={group: {"key_source": {"path": path}}}))
    assert "shared key" in str(exc.value)


@pytest.mark.parametrize("path", ["//data/x/key", "/data//x", "/data/./x", "/data/x/", "/"])
def test_noncanonical_key_paths_rejected_for_any_group(tmp_path, path):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_config(tmp_path, budgets={"email": {"key_source": {"path": path}}}))
    assert "canonical absolute" in str(exc.value)


def test_canonical_nonshared_key_path_loads(tmp_path):
    load_config(tmp_config(tmp_path, budgets={"email": {"key_source": {"path": "/data/x/anthropic-email"}}}))


def test_get_function_unknown_has_no_exception_chain(tmp_path):
    cfg = load_config(tmp_config(tmp_path))
    marker = "caller-supplied-name-MARKER"
    with pytest.raises(UnknownFunctionError) as info:
        cfg.get_function(marker)
    err = info.value
    assert err.__cause__ is None and err.__context__ is None and err.__suppress_context__ is False
    assert marker not in str(err)
    assert cfg.get_function("email.classify").name == "email.classify"  # positive control
