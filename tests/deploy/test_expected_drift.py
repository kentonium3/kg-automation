"""Unit tests for scripts/deploy/felix-deployer/expected_drift.py (#862).

The helper answers "which baselines have fresh, expected in-flight drift?" for the
security-monitor audit's push filter. It must be fail-safe (empty set on any error /
absent / stale token) and honor the dedicated short suppression window — NOT
felix-deployer's 24 h stale threshold.
"""
from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import pathlib
import subprocess
import sys

import pytest

# ---------------------------------------------------------------------------
# Module loader — same importlib pattern as test_rebaseline.py
# ---------------------------------------------------------------------------

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
FELIX_DEPLOYER_DIR = REPO_ROOT / "scripts" / "deploy" / "felix-deployer"
HELPER_PATH = FELIX_DEPLOYER_DIR / "expected_drift.py"


def _load_expected_drift():
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    if str(FELIX_DEPLOYER_DIR) not in sys.path:
        sys.path.insert(0, str(FELIX_DEPLOYER_DIR))
    spec = importlib.util.spec_from_file_location(
        "felix_deployer_expected_drift_under_test", HELPER_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["felix_deployer_expected_drift_under_test"] = module
    spec.loader.exec_module(module)
    return module


ed = _load_expected_drift()

_NOW = _dt.datetime(2026, 7, 23, 12, 0, 0, tzinfo=_dt.UTC)


def _iso(dt: _dt.datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_token(tmp_path: pathlib.Path, monkeypatch, payload) -> pathlib.Path:
    token = tmp_path / "rebaseline-pending.json"
    if payload is not None:
        token.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("EXPECTED_DRIFT_TOKEN_PATH", str(token))
    return token


def _fresh_payload(**over):
    payload = {
        "schema_version": 1,
        "pending_since_utc": _iso(_NOW - _dt.timedelta(seconds=60)),
        "expected_baselines": ["systemd-user-unit-contents.txt", "openclaw-cron.txt"],
    }
    payload.update(over)
    return payload


def test_fresh_member_baselines_returned(tmp_path, monkeypatch):
    _write_token(tmp_path, monkeypatch, _fresh_payload())
    assert ed.fresh_expected_baselines(now=_NOW) == {
        "systemd-user-unit-contents.txt",
        "openclaw-cron.txt",
    }


def test_stale_token_returns_empty(tmp_path, monkeypatch):
    # 20 min old > 900 s window -> stale -> empty (still detected/paged by audit).
    payload = _fresh_payload(pending_since_utc=_iso(_NOW - _dt.timedelta(minutes=20)))
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == set()


def test_future_dated_token_returns_empty(tmp_path, monkeypatch):
    payload = _fresh_payload(pending_since_utc=_iso(_NOW + _dt.timedelta(minutes=1)))
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == set()


def test_absent_token_returns_empty(tmp_path, monkeypatch):
    _write_token(tmp_path, monkeypatch, None)  # no file written
    assert ed.fresh_expected_baselines(now=_NOW) == set()


def test_malformed_token_returns_empty(tmp_path, monkeypatch):
    token = tmp_path / "rebaseline-pending.json"
    token.write_text("{not valid json", encoding="utf-8")
    monkeypatch.setenv("EXPECTED_DRIFT_TOKEN_PATH", str(token))
    assert ed.fresh_expected_baselines(now=_NOW) == set()


def test_unparseable_timestamp_returns_empty(tmp_path, monkeypatch):
    payload = _fresh_payload(pending_since_utc="not-a-date")
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == set()


def test_empty_expected_list_returns_empty(tmp_path, monkeypatch):
    payload = _fresh_payload(expected_baselines=[])
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == set()


def test_missing_pending_since_returns_empty(tmp_path, monkeypatch):
    payload = _fresh_payload()
    del payload["pending_since_utc"]
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == set()


def test_at_window_boundary_is_fresh(tmp_path, monkeypatch):
    # Exactly at the window edge (age == 900) is still honored (<=).
    payload = _fresh_payload(
        pending_since_utc=_iso(_NOW - _dt.timedelta(seconds=ed.AUDIT_SUPPRESS_WINDOW_SECONDS))
    )
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == {
        "systemd-user-unit-contents.txt",
        "openclaw-cron.txt",
    }


# ---------------------------------------------------------------------------
# Record-aware push filter (Codex F: multi-line diff bodies must be dropped whole)
# ---------------------------------------------------------------------------

# A realistic expected-drift record: header + multi-line diff body.
_EXPECTED_RECORD = [
    "[ALERT] systemd-user-unit-contents.txt changed since baseline: 5c5",
    "< ExecStart=/old/path",
    "---",
    "> ExecStart=/new/path",
]
_UNEXPECTED_RECORD = [
    "[ALERT] openclaw-cron.txt changed since baseline: 1c1",
    "< jobs-before",
    "> jobs-after",
]
_IOC_RECORD = ["[ALERT] IOC: /tmp/pglog exists (litellm indicator)"]


def test_filter_drops_expected_record_including_diff_body():
    lines = _EXPECTED_RECORD + _UNEXPECTED_RECORD + _IOC_RECORD
    kept = ed.filter_alert_lines(lines, {"systemd-user-unit-contents.txt"})
    # The expected record's header AND its 3 diff-body lines are gone.
    assert kept == _UNEXPECTED_RECORD + _IOC_RECORD
    # No orphaned diff-body line leaked through.
    assert "< ExecStart=/old/path" not in kept
    assert "> ExecStart=/new/path" not in kept


def test_filter_keeps_ioc_and_unexpected_records():
    lines = _EXPECTED_RECORD + _IOC_RECORD + _UNEXPECTED_RECORD
    kept = ed.filter_alert_lines(lines, {"systemd-user-unit-contents.txt"})
    assert kept == _IOC_RECORD + _UNEXPECTED_RECORD


def test_filter_all_expected_returns_empty():
    kept = ed.filter_alert_lines(_EXPECTED_RECORD, {"systemd-user-unit-contents.txt"})
    assert kept == []


def test_filter_empty_expected_keeps_everything():
    lines = _EXPECTED_RECORD + _UNEXPECTED_RECORD + _IOC_RECORD
    assert ed.filter_alert_lines(lines, set()) == lines


def test_filter_exact_match_not_prefix_sibling():
    # A token naming the shorter sibling must NOT suppress the longer baseline.
    lines = _EXPECTED_RECORD  # systemd-user-unit-contents.txt
    kept = ed.filter_alert_lines(lines, {"systemd-user-units.txt"})
    assert kept == _EXPECTED_RECORD  # nothing suppressed


def test_filter_alerts_cli_roundtrip(tmp_path):
    """--filter-alerts reads stdin, drops the expected record, exits 0.

    The subprocess computes freshness against REAL wall-clock now (it can't see the
    test's injected _NOW), so the token's pending_since_utc must be real-now-relative.
    """
    real_now = _dt.datetime.now(tz=_dt.UTC)
    token = tmp_path / "rebaseline-pending.json"
    token.write_text(
        json.dumps(
            {
                "pending_since_utc": _iso(real_now - _dt.timedelta(seconds=30)),
                "expected_baselines": ["systemd-user-unit-contents.txt"],
            }
        ),
        encoding="utf-8",
    )
    stdin = "\n".join(_EXPECTED_RECORD + _IOC_RECORD) + "\n"
    env = {**__import__("os").environ, "EXPECTED_DRIFT_TOKEN_PATH": str(token)}
    proc = subprocess.run(
        [sys.executable, str(HELPER_PATH), "--filter-alerts"],
        input=stdin, capture_output=True, text=True, env=env, check=False,
    )
    assert proc.returncode == 0
    # systemd-user-unit-contents.txt is expected+fresh → its record dropped; IOC kept.
    assert "systemd-user-unit-contents.txt" not in proc.stdout
    assert "IOC: /tmp/pglog" in proc.stdout


@pytest.mark.parametrize("payload", [None, _fresh_payload(), {"bad": 1}])
def test_cli_list_always_exits_zero(tmp_path, payload):
    """--list must never fail the caller (exit 0) regardless of token state."""
    token = tmp_path / "rebaseline-pending.json"
    if payload is not None:
        token.write_text(json.dumps(payload), encoding="utf-8")
    env = {"EXPECTED_DRIFT_TOKEN_PATH": str(token), "PATH": "/usr/bin:/bin"}
    # Preserve the interpreter's environment essentials for import resolution.
    import os as _os

    full_env = {**_os.environ, **env}
    proc = subprocess.run(
        [sys.executable, str(HELPER_PATH), "--list"],
        capture_output=True,
        text=True,
        env=full_env,
        check=False,
    )
    assert proc.returncode == 0


# --- #1072: per-expectation freshness for folded baselines ------------------------

def test_a_baseline_folded_into_an_old_token_is_fresh_from_its_fold(tmp_path, monkeypatch):
    """Post-merge Codex MEDIUM: reconcile expects a reported install folded into
    an old token, so the audit must not page for it either; the token's older
    expectations stay not-fresh."""
    payload = _fresh_payload(
        pending_since_utc=_iso(_NOW - _dt.timedelta(hours=1)),
        folded_at_utc={"systemd-user-unit-contents.txt": _iso(_NOW - _dt.timedelta(seconds=30))},
    )
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == {"systemd-user-unit-contents.txt"}


def test_an_old_fold_stamp_is_not_fresh(tmp_path, monkeypatch):
    payload = _fresh_payload(
        pending_since_utc=_iso(_NOW - _dt.timedelta(hours=1)),
        folded_at_utc={"systemd-user-unit-contents.txt": _iso(_NOW - _dt.timedelta(minutes=20))},
    )
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == set()


@pytest.mark.parametrize("stamp", ["garbage", 7, "2999-01-01T00:00:00Z"])
def test_a_bad_or_future_fold_stamp_pages_only_that_baseline(tmp_path, monkeypatch, stamp):
    payload = _fresh_payload(folded_at_utc={"systemd-user-unit-contents.txt": stamp})
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == {"openclaw-cron.txt"}


@pytest.mark.parametrize("folded", [None, ["nope"], "x", 0])
def test_a_corrupt_fold_map_suppresses_nothing(tmp_path, monkeypatch, folded):
    """Codex re-review 3: present-but-invalid fold metadata fails closed."""
    _write_token(tmp_path, monkeypatch, _fresh_payload(folded_at_utc=folded))
    assert ed.fresh_expected_baselines(now=_NOW) == set()


@pytest.mark.parametrize("stamp", [None, "", 0, False, [], {}])
def test_a_present_but_empty_fold_stamp_pages(tmp_path, monkeypatch, stamp):
    """Codex re-review: present-but-invalid must not fall back to the token."""
    payload = _fresh_payload(folded_at_utc={"systemd-user-unit-contents.txt": stamp})
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == {"openclaw-cron.txt"}


def test_a_future_token_is_rejected_even_with_a_fresh_fold(tmp_path, monkeypatch):
    payload = _fresh_payload(
        pending_since_utc=_iso(_NOW + _dt.timedelta(minutes=1)),
        folded_at_utc={"systemd-user-unit-contents.txt": _iso(_NOW - _dt.timedelta(minutes=1))},
    )
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.fresh_expected_baselines(now=_NOW) == set()


@pytest.mark.parametrize("expected", [
    {"systemd-user-unit-contents.txt": False},
    "systemd-user-unit-contents.txt",
    ["systemd-user-unit-contents.txt", 7],
    ["systemd-user-unit-contents.txt", ""],
])
def test_a_malformed_expected_list_suppresses_nothing(tmp_path, monkeypatch, expected):
    _write_token(tmp_path, monkeypatch, _fresh_payload(expected_baselines=expected))
    assert ed.fresh_expected_baselines(now=_NOW) == set()


# ---------------------------------------------------------------------------
# #1164 (WP01 / T006) — pinned_unexpected is never suppressed (C-001, FR-009)
# ---------------------------------------------------------------------------


def test_pinned_unexpected_is_subtracted(tmp_path, monkeypatch):
    _write_token(tmp_path, monkeypatch, _fresh_payload(
        expected_baselines=["docker-containers.txt", "openclaw-cron.txt"],
        pinned_unexpected=["openclaw-cron.txt"],
    ))
    assert ed.fresh_expected_baselines(now=_NOW) == {"docker-containers.txt"}


def test_pinned_control_without_field_suppresses_both(tmp_path, monkeypatch):
    """Positive control: the same token without pinned_unexpected."""
    _write_token(tmp_path, monkeypatch, _fresh_payload(
        expected_baselines=["docker-containers.txt", "openclaw-cron.txt"],
    ))
    assert ed.fresh_expected_baselines(now=_NOW) == {
        "docker-containers.txt", "openclaw-cron.txt"}


@pytest.mark.parametrize("bad", ["openclaw-cron.txt", 7, {"a": 1}, [1, 2], None])
def test_malformed_pinned_subtracts_nothing_and_never_raises(tmp_path, monkeypatch, bad):
    _write_token(tmp_path, monkeypatch, _fresh_payload(
        expected_baselines=["docker-containers.txt", "openclaw-cron.txt"],
        pinned_unexpected=bad,
    ))
    assert ed.fresh_expected_baselines(now=_NOW) == {
        "docker-containers.txt", "openclaw-cron.txt"}


# ---------------------------------------------------------------------------
# #1164 post-merge F1 — the audit push is withheld for HELD baselines only
# inside the confirmation window.  felix-deployer's reconcile runs audit.sh
# every tick; without this, a held openclaw-cron.txt paged during the hold.
# ---------------------------------------------------------------------------

_CRON_RECORD = [
    "[ALERT] openclaw-cron.txt changed since baseline: 1c1",
    "< jobs-before",
    "> jobs-after",
]


def _held_payload(episode_age_seconds: float, **over):
    """A token holding openclaw-cron.txt (pinned + open episode); the deploy's
    own expectation (docker) is old, so only the episode can withhold cron."""
    payload = {
        "schema_version": 1,
        "pending_since_utc": _iso(_NOW - _dt.timedelta(hours=1)),
        "expected_baselines": ["docker-containers.txt"],
        "pinned_unexpected": ["openclaw-cron.txt"],
        "episode_since_utc": _iso(_NOW - _dt.timedelta(seconds=episode_age_seconds)),
        "episode_unexpected": ["openclaw-cron.txt"],
    }
    payload.update(over)
    return payload


def test_window_constant_is_the_engines():
    import rebaseline  # type: ignore[import-not-found]

    assert ed.confirm_window_seconds() == rebaseline.CONFIRM_WINDOW_SECONDS


def test_held_baseline_within_window_is_withheld(tmp_path, monkeypatch):
    _write_token(tmp_path, monkeypatch, _held_payload(60))
    assert ed.withheld_baselines(now=_NOW) == {"openclaw-cron.txt"}
    kept = ed.filter_alert_lines(_CRON_RECORD + _IOC_RECORD, ed.withheld_baselines(now=_NOW))
    assert kept == _IOC_RECORD


def test_held_baseline_past_window_is_pushed(tmp_path, monkeypatch):
    """Control: the same token once the window has passed -> cron is pushed."""
    import rebaseline  # type: ignore[import-not-found]

    _write_token(tmp_path, monkeypatch, _held_payload(rebaseline.CONFIRM_WINDOW_SECONDS))
    assert ed.withheld_baselines(now=_NOW) == set()
    kept = ed.filter_alert_lines(_CRON_RECORD + _IOC_RECORD, ed.withheld_baselines(now=_NOW))
    assert kept == _CRON_RECORD + _IOC_RECORD


@pytest.mark.parametrize("over", [
    {"episode_since_utc": "not-a-date"},
    {"episode_since_utc": 7},
    {"episode_since_utc": "2026-07-23T11:59:00"},  # naive: no timezone
    {"episode_unexpected": "openclaw-cron.txt"},
    {"episode_unexpected": []},
    {"episode_unexpected": ["openclaw-cron.txt", 7]},
    {"episode_unexpected": None},
])
def test_malformed_episode_is_pushed(tmp_path, monkeypatch, over):
    _write_token(tmp_path, monkeypatch, _held_payload(60, **over))
    assert ed.withheld_baselines(now=_NOW) == set()


def test_future_episode_start_is_pushed(tmp_path, monkeypatch):
    _write_token(tmp_path, monkeypatch, _held_payload(-60))
    assert ed.withheld_baselines(now=_NOW) == set()


def test_pinned_without_open_episode_is_pushed(tmp_path, monkeypatch):
    """C-001: a pinned baseline whose episode closed is never withheld, even
    while it is (re)listed as a fresh expectation."""
    payload = _held_payload(60, expected_baselines=["docker-containers.txt", "openclaw-cron.txt"],
                            pending_since_utc=_iso(_NOW - _dt.timedelta(seconds=60)))
    del payload["episode_since_utc"]
    del payload["episode_unexpected"]
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.withheld_baselines(now=_NOW) == {"docker-containers.txt"}


def test_withheld_is_union_of_fresh_expected_and_held(tmp_path, monkeypatch):
    payload = _held_payload(60, pending_since_utc=_iso(_NOW - _dt.timedelta(seconds=60)))
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.withheld_baselines(now=_NOW) == {"docker-containers.txt", "openclaw-cron.txt"}


def test_filter_alerts_cli_withholds_held_baseline(tmp_path):
    """The real audit entry point: --filter-alerts drops a held baseline's record."""
    real_now = _dt.datetime.now(tz=_dt.UTC)
    token = tmp_path / "rebaseline-pending.json"
    payload = {
        "pending_since_utc": _iso(real_now - _dt.timedelta(hours=1)),
        "expected_baselines": ["docker-containers.txt"],
        "pinned_unexpected": ["openclaw-cron.txt"],
        "episode_since_utc": _iso(real_now - _dt.timedelta(seconds=60)),
        "episode_unexpected": ["openclaw-cron.txt"],
    }
    env = {**__import__("os").environ, "EXPECTED_DRIFT_TOKEN_PATH": str(token)}
    stdin = "\n".join(_CRON_RECORD + _IOC_RECORD) + "\n"

    token.write_text(json.dumps(payload), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(HELPER_PATH), "--filter-alerts"],
                          input=stdin, capture_output=True, text=True, env=env, check=False)
    assert proc.returncode == 0
    assert "openclaw-cron.txt" not in proc.stdout
    assert "IOC: /tmp/pglog" in proc.stdout

    # Control: the same episode past the window is pushed.
    payload["episode_since_utc"] = _iso(real_now - _dt.timedelta(hours=1))
    token.write_text(json.dumps(payload), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(HELPER_PATH), "--filter-alerts"],
                          input=stdin, capture_output=True, text=True, env=env, check=False)
    assert proc.returncode == 0
    assert "openclaw-cron.txt changed since baseline" in proc.stdout


# ---------------------------------------------------------------------------
# #1164 F1b — a fresh token with no episode yet withholds ALL baseline drift.
# The reconcile audit runs BEFORE the engine opens an episode, so the first
# tick of a new unexpected drift would otherwise page.
# ---------------------------------------------------------------------------


def _cli(token: pathlib.Path, payload, stdin_lines) -> str:
    if payload is not None:
        token.write_text(json.dumps(payload), encoding="utf-8")
    elif token.exists():
        token.unlink()
    env = {**__import__("os").environ, "EXPECTED_DRIFT_TOKEN_PATH": str(token)}
    proc = subprocess.run([sys.executable, str(HELPER_PATH), "--filter-alerts"],
                          input="\n".join(stdin_lines) + "\n",
                          capture_output=True, text=True, env=env, check=False)
    assert proc.returncode == 0
    return proc.stdout


def _activate_token(real_now, age_seconds, **over):
    payload = {
        "pending_since_utc": _iso(real_now - _dt.timedelta(seconds=age_seconds)),
        "expected_baselines": ["docker-containers.txt"],
    }
    payload.update(over)
    return payload


def test_f1b_fresh_token_without_episode_withholds_unexpected_drift(tmp_path):
    real_now = _dt.datetime.now(tz=_dt.UTC)
    out = _cli(tmp_path / "t.json", _activate_token(real_now, 30), _CRON_RECORD + _IOC_RECORD)
    assert "openclaw-cron.txt" not in out
    assert "IOC: /tmp/pglog" in out  # IOC records always push


@pytest.mark.parametrize("case", ["old_token", "no_token", "malformed", "naive", "future",
                                  "episode_past_window", "pinned"])
def test_f1b_controls_push(tmp_path, case):
    import rebaseline  # type: ignore[import-not-found]

    real_now = _dt.datetime.now(tz=_dt.UTC)
    window = rebaseline.CONFIRM_WINDOW_SECONDS
    payload = {
        "old_token": _activate_token(real_now, window + 60),
        "no_token": None,
        "malformed": _activate_token(real_now, 30, pending_since_utc="not-a-date"),
        "naive": _activate_token(real_now, 30, pending_since_utc=(
            real_now - _dt.timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%S")),
        "future": _activate_token(real_now, -120),
        "episode_past_window": _activate_token(
            real_now, 30, episode_since_utc=_iso(real_now - _dt.timedelta(seconds=window + 60)),
            episode_unexpected=["openclaw-cron.txt"], pinned_unexpected=["openclaw-cron.txt"]),
        # A pinned baseline is withheld only by the episode rule, never by the blanket.
        "pinned": _activate_token(real_now, 30, pinned_unexpected=["openclaw-cron.txt"]),
    }[case]
    out = _cli(tmp_path / "t.json", payload, _CRON_RECORD + _IOC_RECORD)
    assert "openclaw-cron.txt changed since baseline" in out


def test_f1b_pinned_no_episode_still_pushed_with_drift_named(tmp_path, monkeypatch):
    """C-001 kept: the pinned-without-episode case with the drift named."""
    payload = _held_payload(60, pending_since_utc=_iso(_NOW - _dt.timedelta(seconds=60)))
    del payload["episode_since_utc"]
    del payload["episode_unexpected"]
    _write_token(tmp_path, monkeypatch, payload)
    assert ed.push_lines(_CRON_RECORD, now=_NOW) == _CRON_RECORD
