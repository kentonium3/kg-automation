"""CLI (`python -m scripts.common.inference`): exit codes and output shape, via main()."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.common.inference.conftest import tmp_config
from tests.common.inference.seam_support import (
    KEY_EMAIL, Emitter, FakeAdapter, envelope, make_cfg, result, seed_spend,
)

from scripts.common.inference.__main__ import SMOKE_PROMPT, main
from scripts.common.inference.adapters.base import AdapterError
from scripts.common.inference.journal import Journal, accounting_day_for, utc_now
from scripts.common.inference import infer
from tests.common.inference.seam_support import SCHEMA

REPO = Path(__file__).resolve().parents[3]
REF = "gmail:0123456789abcdef"


@pytest.fixture
def env(tmp_path):
    cfg = make_cfg(tmp_path)
    path = tmp_path / "functions.yaml"  # written by make_cfg -> tmp_config
    assert path.exists()
    return {"cfg": cfg, "path": str(path), "state": tmp_path / "state", "tmp": tmp_path}


def cli(env, *args, **kw):
    return main(["--config", env["path"], *args], state_dir=env["state"], **kw)


def test_validate_config_ok(env, capsys):
    assert cli(env, "validate-config") == 0
    assert capsys.readouterr().out.strip() == f"SUMMARY: functions={len(env['cfg'].functions)} providers=2"


def test_validate_config_lists_every_error_exit_2(env, capsys):
    (env["tmp"] / "bad").mkdir()
    bad = tmp_config(env["tmp"] / "bad",
                     functions={"email.classify": {"max_tokens": 0, "budget_group": "nope"},
                                "email.extract": {"provider": "ghost"}})
    assert main(["validate-config", "--config", str(bad)], state_dir=env["state"]) == 2
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) >= 3 and all(ln.startswith("ERROR: ") for ln in lines)
    assert any("functions/email.classify" in ln for ln in lines) and any("ghost" in ln for ln in lines)


def test_validate_config_unreadable_file(env, capsys):
    assert main(["validate-config", "--config", str(env["tmp"] / "missing.yaml")], state_dir=env["state"]) == 2
    assert capsys.readouterr().out.startswith("ERROR: ")


def test_validate_config_via_real_entry_point_with_default_discovery(env):
    """`python -m scripts.common.inference` really dispatches here (env-selected config)."""
    proc = subprocess.run(
        [sys.executable, "-m", "scripts.common.inference", "validate-config"],
        cwd=REPO, capture_output=True, text=True, timeout=60,
        env={**os.environ, "FELIX_INFERENCE_CONFIG": env["path"], "FELIX_INFERENCE_STATE_DIR": str(env["state"])},
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip().startswith("SUMMARY: functions=")
    bad = subprocess.run(
        [sys.executable, "-m", "scripts.common.inference", "validate-config", "--config", str(env["tmp"] / "nope")],
        cwd=REPO, capture_output=True, text=True, timeout=60)
    assert bad.returncode == 2


def _calls(env):
    for _ in range(2):
        infer("email.classify", "p", SCHEMA, REF, config=env["cfg"], adapter_factory=FakeAdapter(result(envelope())).factory,
              emit=Emitter(), state_dir=env["state"])
    infer("bulk.summarise", "p", {"type": "object"}, None, config=env["cfg"],
          adapter_factory=FakeAdapter(result({"a": 1}, 1000, 10)).factory, emit=Emitter(), state_dir=env["state"])


def test_spend_text_and_json_per_function_and_group_with_open_reservation(env, capsys):
    _calls(env)
    # an open (unsettled) reservation counts toward the group total
    from scripts.common.inference.journal import new_call_id, reserve_entry
    now = utc_now()
    day = accounting_day_for(now)
    Journal(env["state"]).append(
        reserve_entry(new_call_id(now), 1, day, "email.classify", "anthropic", "test-haiku", "email", 0.5, None, now=now),
        accounting_day=day)
    assert cli(env, "spend", "--json") == 0
    data = json.loads(capsys.readouterr().out)
    assert data["day"] == day
    ec = data["functions"]["email.classify"]
    assert ec["calls"] == 2 and ec["input_tokens"] == 200 and ec["output_tokens"] == 40
    assert ec["cost_usd"] == pytest.approx(2 * (100 * 1.0 + 20 * 5.0) / 1e6)
    assert data["functions"]["bulk.summarise"]["calls"] == 1
    email = data["groups"]["email"]
    assert email["cap_usd"] == 3.0 and email["spent_usd"] == pytest.approx(ec["cost_usd"] + 0.5)
    assert email["remaining_usd"] == pytest.approx(3.0 - email["spent_usd"])
    assert cli(env, "spend", "--group", "bulk") == 0
    out = capsys.readouterr().out
    assert "GROUP bulk " in out and "GROUP email" not in out and "SUMMARY: op=spend" in out


def test_spend_bad_arguments_exit_2(env, capsys):
    assert cli(env, "spend", "--date", "2026-13-99") == 2
    assert cli(env, "spend", "--group", "nope") == 2
    assert all(ln.startswith("ERROR: ") for ln in capsys.readouterr().out.strip().splitlines())


def test_undecided_listing_counts_filters_and_json(env, capsys):
    for reason, fn in [("other", "email.classify"), ("other", "email.classify"), ("body_truncated", "email.classify")]:
        infer(fn, "p", SCHEMA, REF, config=env["cfg"], truncated=reason == "body_truncated",
              adapter_factory=FakeAdapter(result(envelope("undecided", reason=reason))).factory,
              emit=Emitter(), state_dir=env["state"])
    infer("email.classify", "p", SCHEMA, REF, config=env["cfg"],
          adapter_factory=FakeAdapter(result(envelope())).factory, emit=Emitter(), state_dir=env["state"])
    assert cli(env, "undecided", "--json") == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["records"]) == 3  # the decided call is not listed
    assert data["counts"] == {"by_reason": {"body_truncated": 1, "other": 2},
                              "by_function": {"email.classify": 3}}
    assert {r["subject_ref"] for r in data["records"]} == {REF}
    assert cli(env, "undecided", "--reason", "body_truncated", "--model", "test-haiku") == 0
    out = capsys.readouterr().out
    assert out.count("RECORD ") == 1 and "SUMMARY: op=undecided records=1" in out
    assert cli(env, "undecided", "--function", "email.other") == 0
    assert "records=0" in capsys.readouterr().out
    today = accounting_day_for(utc_now())
    assert cli(env, "undecided", "--from", today, "--to", today) == 0
    assert "records=3" in capsys.readouterr().out


def test_undecided_rejects_bad_dates_ranges_and_reasons(env, capsys):
    assert cli(env, "undecided", "--from", "yesterday") == 2
    assert cli(env, "undecided", "--from", "2026-12-15", "--to", "2026-12-01") == 2
    assert cli(env, "undecided", "--from", "2020-01-01", "--to", "2026-12-15") == 2
    with pytest.raises(SystemExit) as ei:
        cli(env, "undecided", "--reason", "bogus")
    assert ei.value.code == 2


def test_smoke_runs_the_live_path_and_prints_kind_only(env, capsys):
    ad = FakeAdapter(result(envelope("decided", {"echo": "ok"})))
    assert cli(env, "smoke", adapter_factory=ad.factory, emit=Emitter()) == 0
    assert capsys.readouterr().out.strip() == "SUMMARY: op=smoke outcome=decided"
    call = ad.calls[0]
    assert "SMOKE-MARKER-0000" in call["prompt"] and call["prompt"] == SMOKE_PROMPT  # positive control
    assert call["api_key"] == KEY_EMAIL and call["model"] == "test-haiku"
    # recorded without content, under the smoke group
    lines = "".join((p.read_text() for p in (env["state"] / "journal").glob("*.jsonl")))
    assert "smoke.echo" in lines and "SMOKE-MARKER-0000" not in lines


@pytest.mark.parametrize("script,kind,code", [
    (result(envelope("undecided", reason="other")), "undecided", 0),
    (AdapterError("timeout"), "failed", 1),
    (result({"bad": 1}), "failed", 1),
])
def test_smoke_exit_codes(env, capsys, script, kind, code):
    ad = FakeAdapter(script, result({"bad": 1}))
    assert cli(env, "smoke", adapter_factory=ad.factory, emit=Emitter()) == code
    assert capsys.readouterr().out.strip() == f"SUMMARY: op=smoke outcome={kind}"


def test_smoke_refused_and_error_exit_1(env, capsys):
    seed_spend(env["state"], "smoke", 0.05)
    ad = FakeAdapter()
    assert cli(env, "smoke", adapter_factory=ad.factory, emit=Emitter()) == 1
    assert capsys.readouterr().out.strip() == "SUMMARY: op=smoke outcome=refused" and ad.calls == []
    (env["tmp"] / "key-email").unlink()
    assert cli(env, "smoke", adapter_factory=ad.factory, emit=Emitter()) == 1
    assert capsys.readouterr().out.strip() == "SUMMARY: op=smoke outcome=error"


def test_every_command_prunes_first(env, monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(Journal, "prune", lambda self, now=None: seen.append("prune"))
    for args in (["validate-config"], ["spend"], ["undecided"]):
        assert cli(env, *args) == 0
    assert seen == ["prune"] * 3
    key_path = env["tmp"] / "key-email"
    assert KEY_EMAIL not in "".join(seen) and key_path.exists()


def test_spend_shows_refusals_per_function_without_charging(env, capsys):
    seed_spend(env["state"], "email", 3.0)
    ad = FakeAdapter()
    for _ in range(2):
        assert isinstance(infer("email.classify", "p", SCHEMA, REF, config=env["cfg"],
                                adapter_factory=ad.factory, emit=Emitter(), state_dir=env["state"]),
                          __import__("scripts.common.inference.outcomes", fromlist=["Refused"]).Refused)
    capsys.readouterr()
    assert cli(env, "spend") == 0
    out = capsys.readouterr().out
    assert "REFUSED function=email.classify n=2" in out
    assert "GROUP email spent_usd=3.000000" in out  # refusals add no spend
    assert cli(env, "spend", "--json") == 0
    data = json.loads(capsys.readouterr().out)
    assert data["refusals"] == {"email.classify": 2}
    assert cli(env, "spend", "--group", "smoke", "--json") == 0  # positive control: group filter
    assert json.loads(capsys.readouterr().out)["refusals"] == {}
