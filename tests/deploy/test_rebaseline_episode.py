"""Episode confirmation window in the rebaseline engine (#1164, WP01).

Contract: ``kitty-specs/rebaseline-cutover-writer-pause-01M8Q5VN/contracts/
rebaseline-lifecycle-v2-delta.md`` (revision 3).

Every test drives the production ``reconcile`` (or ``observe``) entry point
with an injected audit runner, an injected token path and a controllable clock
(``_utc_now_iso`` patched on the module).  Every "held" / "no alert" assertion
has a same-fixture positive control that shows the escalation the hold is
withholding, so a vacuous pass cannot hide behind a broken fixture.

Host state: ``tests/deploy/conftest.py`` redirects ``DEFAULT_STATE_DIR`` (and
so the default stamp-pending path) into ``tmp_path``; tests pass explicit
paths anyway.
"""

from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import pathlib
import subprocess
import sys
from typing import Any
from unittest.mock import MagicMock

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
FELIX_DEPLOYER_DIR = REPO_ROOT / "scripts" / "deploy" / "felix-deployer"


def _load_rebaseline():
    for p in (REPO_ROOT, FELIX_DEPLOYER_DIR):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    spec = importlib.util.spec_from_file_location(
        "felix_deployer_rebaseline_episode_under_test",
        FELIX_DEPLOYER_DIR / "rebaseline.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["felix_deployer_rebaseline_episode_under_test"] = module
    spec.loader.exec_module(module)
    return module


rbl = _load_rebaseline()

# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------

DOCKER = "docker-containers.txt"
CRON = "openclaw-cron.txt"
X = "x-baseline.txt"
Y = "y-baseline.txt"
A, B, C = "a.txt", "b.txt", "c.txt"

_BASELINE_COUNT = 3
_REGISTRY: dict[str, Any] = {
    "schema_version": "1.0",
    "expected_baseline_count": _BASELINE_COUNT,
    "rebaseline_command": (
        "ssh office2-claude 'rm /data/services/security-monitor/baselines/* "
        "&& sg docker -c /data/services/security-monitor/scripts/audit.sh'"
    ),
    "audited_surfaces": [],
}

T0 = _dt.datetime(2026, 11, 30, 12, 0, 0, tzinfo=_dt.UTC)


def _iso(minutes: float) -> str:
    return (T0 + _dt.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Clock:
    def __init__(self) -> None:
        self.now = _iso(0)

    def at(self, minutes: float) -> None:
        self.now = _iso(minutes)


@pytest.fixture
def clock(monkeypatch) -> _Clock:
    c = _Clock()
    monkeypatch.setattr(rbl, "_utc_now_iso", lambda: c.now)
    return c


@pytest.fixture
def paths(tmp_path) -> dict[str, pathlib.Path]:
    baselines = tmp_path / "baselines"
    baselines.mkdir()
    for i in range(_BASELINE_COUNT):
        (baselines / f"b{i}.txt").write_text(str(i), encoding="utf-8")
    return {
        "token": tmp_path / "state" / "rebaseline-pending.json",
        "stamp": tmp_path / "state" / "rebaseline-stamp-pending.json",
        "baselines": baselines,
    }


def _proc(stdout: str = "", returncode: int = 0):
    p = MagicMock(spec=subprocess.CompletedProcess)
    p.stdout = stdout
    p.stderr = ""
    p.returncode = returncode
    return p


class _Audit:
    """Scriptable audit: the read-only audit reports ``drift`` until a
    rebaseline command (``sh -c rm ... && sg ...``) runs, then reports clean.
    ``drift=None`` makes the read-only audit inconclusive (exit 2)."""

    def __init__(self, drift: set[str] | None) -> None:
        self.drift = drift
        self.rebaselines = 0

    def __call__(self, cmd: list[str]):
        if cmd and cmd[0] == "sh":
            self.rebaselines += 1
            self.drift = set()
            return _proc("Security audit 2026-11-30: All clear", 0)
        if self.drift is None:
            return _proc("garbage", 2)
        if not self.drift:
            return _proc("Security audit 2026-11-30: All clear", 0)
        lines = [f"[ALERT] {n} changed since baseline: -a\n+b" for n in sorted(self.drift)]
        return _proc("\n".join(lines), 1)


def _seed(paths, expected: list[str], **extra: Any) -> None:
    token = {
        "schema_version": 1,
        "pending_since_utc": _iso(-60),  # well outside grace, well inside stale
        "observed_head_sha": "b" * 40,
        "surface_ids": ["openclaw-config"],
        "expected_baselines": sorted(expected),
        "matched_files": [],
        "last_check_utc": None,
        "alerts_emitted": [],
    }
    token.update(extra)
    rbl.write_token(token, paths["token"])


def _reconcile(paths, audit, **kw):
    return rbl.reconcile(
        token_path=paths["token"],
        audit_runner=audit,
        registry=_REGISTRY,
        baselines_dir=paths["baselines"],
        stamp_pending_path=paths["stamp"],
        **kw,
    )


def _run_series(clock, paths, series: list[tuple[float, set[str] | None]]) -> list[str]:
    outcomes = []
    for minute, drift in series:
        clock.at(minute)
        outcomes.append(_reconcile(paths, _Audit(drift))["outcome"])
    return outcomes


# ---------------------------------------------------------------------------
# Exports
# ---------------------------------------------------------------------------


def test_new_names_are_exported():
    for name in (
        "CONFIRM_WINDOW_SECONDS",
        "OUTCOME_UNEXPECTED_HELD",
        "pending_stamp",
        "ack_stamp",
    ):
        assert name in rbl.__all__
    assert rbl.CONFIRM_WINDOW_SECONDS == 840  # 14 min (#1164 F8)
    assert rbl.OUTCOME_UNEXPECTED_HELD == "unexpected_held"


# ---------------------------------------------------------------------------
# T001 — observe preserves v2 fields
# ---------------------------------------------------------------------------

_OBS_REGISTRY = {
    "rebaseline_command": _REGISTRY["rebaseline_command"],
    "audited_surfaces": [
        {"id": "openclaw-config", "patterns": ["scripts/openclaw/openclaw.json"],
         "affected_baselines": [CRON]},
    ],
}


def _git_match(args):
    return _proc("scripts/openclaw/openclaw.json\n") if args[0] == "diff" else _proc()


_V2 = {
    "episode_since_utc": _iso(0),
    "episode_unexpected": [DOCKER],
    "pinned_unexpected": [DOCKER],
    "episode_provenance": {"held_since_utc": _iso(-30), "held_unexpected": [X]},
    "awaiting_stamp": ["deploys/applied/0001-a.yaml"],
    "alerts_emitted": ["stale", f"unexpected_drift:{DOCKER}"],
}


def test_observe_merge_preserves_v2_fields(clock, paths):
    _seed(paths, [CRON], **_V2)
    rbl.observe("a" * 40, "c" * 40, token_path=paths["token"], git_runner=_git_match,
                registry=_OBS_REGISTRY)
    token = rbl.read_token(paths["token"])
    for key, value in _V2.items():
        assert token[key] == value, key


def test_observe_merge_control_token_without_v2_stays_without(clock, paths):
    """Positive control: the same merge on a v1 token adds no v2 fields, so the
    test above sees presence, not a default the merge invents."""
    _seed(paths, [CRON])
    rbl.observe("a" * 40, "c" * 40, token_path=paths["token"], git_runner=_git_match,
                registry=_OBS_REGISTRY)
    token = rbl.read_token(paths["token"])
    for key in ("episode_since_utc", "episode_unexpected", "pinned_unexpected",
                "episode_provenance", "awaiting_stamp"):
        assert key not in token


def test_fold_preserves_v2_fields(clock, paths):
    _seed(paths, [CRON], **_V2)
    rbl.fold_manifest_baselines({X}, observed_head_sha="c" * 40, manifest_names=["m"],
                                token_path=paths["token"])
    token = rbl.read_token(paths["token"])
    for key, value in _V2.items():
        assert token[key] == value, key


# ---------------------------------------------------------------------------
# T002 — episode window
# ---------------------------------------------------------------------------


def test_held_then_cleared_never_alerts(clock, paths):
    _seed(paths, [DOCKER])
    clock.at(0)
    r1 = _reconcile(paths, _Audit({DOCKER, CRON}))
    assert r1["outcome"] == rbl.OUTCOME_UNEXPECTED_HELD
    assert r1["unexpected"] == [CRON]
    assert r1["episode_since_utc"] == _iso(0)
    assert "alert_key" not in r1
    clock.at(6)
    r2 = _reconcile(paths, _Audit({DOCKER}))
    assert r2["outcome"] == rbl.OUTCOME_COMPLETED
    assert not paths["token"].exists()


def test_held_control_persisting_drift_alerts_at_18_minutes(clock, paths):
    """Positive control for the hold: the same {docker, cron} persisting."""
    _seed(paths, [DOCKER])
    outcomes = _run_series(clock, paths, [(0, {DOCKER, CRON}), (6, {DOCKER, CRON}),
                                          (12, {DOCKER, CRON}), (18, {DOCKER, CRON})])
    assert outcomes == ["unexpected_held"] * 3 + ["unexpected_drift"]


def test_episode_start_never_moves(clock, paths):
    _seed(paths, [DOCKER])
    _run_series(clock, paths, [(0, {DOCKER, CRON}), (6, {DOCKER, CRON})])
    token = rbl.read_token(paths["token"])
    assert token["episode_since_utc"] == _iso(0)
    assert token["pinned_unexpected"] == [CRON]


def test_alternating_sets_alert_by_18_minutes(clock, paths):
    _seed(paths, [])
    outcomes = _run_series(clock, paths, [(0, {X}), (6, {X, Y}), (12, {X}), (18, {X, Y})])
    assert outcomes[:3] == ["unexpected_held"] * 3
    assert outcomes[3] == "unexpected_drift"


def test_growing_sets_alert_by_18_minutes(clock, paths):
    _seed(paths, [])
    outcomes = _run_series(clock, paths, [(0, {A}), (6, {A, B}), (12, {A, B, C}),
                                          (18, {A, B, C})])
    assert outcomes == ["unexpected_held"] * 3 + ["unexpected_drift"]
    token = rbl.read_token(paths["token"])
    assert token["episode_unexpected"] == [A, B, C]


def test_fold_mid_episode_cannot_make_held_baseline_expected(clock, paths):
    _seed(paths, [DOCKER])
    clock.at(0)
    assert _reconcile(paths, _Audit({DOCKER, CRON}))["outcome"] == "unexpected_held"
    clock.at(6)
    rbl.fold_manifest_baselines({CRON}, observed_head_sha="c" * 40, token_path=paths["token"])
    assert CRON in rbl.read_token(paths["token"])["expected_baselines"]
    clock.at(12)
    r12 = _reconcile(paths, _Audit({DOCKER, CRON}))
    assert r12["outcome"] == "unexpected_held"
    assert CRON not in r12["expected"]
    clock.at(18)
    r18 = _reconcile(paths, _Audit({DOCKER, CRON}))
    assert r18["outcome"] == "unexpected_drift"
    assert r18["unexpected"] == [CRON]


def test_fold_control_without_prior_hold_is_expected(clock, paths):
    """Positive control: the same fold with no prior hold makes cron expected."""
    _seed(paths, [DOCKER])
    clock.at(6)
    rbl.fold_manifest_baselines({CRON}, observed_head_sha="c" * 40, token_path=paths["token"])
    clock.at(12)
    audit = _Audit({DOCKER, CRON})
    assert _reconcile(paths, audit)["outcome"] == rbl.OUTCOME_COMPLETED
    assert audit.rebaselines == 1


def test_overdue_tick_alerts_at_once(clock, paths):
    _seed(paths, [])
    outcomes = _run_series(clock, paths, [(0, {X}), (40, {X})])
    assert outcomes == ["unexpected_held", "unexpected_drift"]


def test_malformed_episode_opens_fresh_episode_at_now(clock, paths):
    _seed(paths, [], episode_since_utc="not-a-date", episode_unexpected=[X],
          pinned_unexpected=[X])
    clock.at(30)
    r = _reconcile(paths, _Audit({X}))
    assert r["outcome"] == "unexpected_held"
    assert rbl.read_token(paths["token"])["episode_since_utc"] == _iso(30)


def test_clock_skew_backwards_holds_and_never_moves_start(clock, paths):
    _seed(paths, [])
    clock.at(10)
    _reconcile(paths, _Audit({X}))
    clock.at(5)  # clock stepped backwards
    assert _reconcile(paths, _Audit({X}))["outcome"] == "unexpected_held"
    assert rbl.read_token(paths["token"])["episode_since_utc"] == _iso(10)
    clock.at(25)
    assert _reconcile(paths, _Audit({X}))["outcome"] == "unexpected_drift"


def test_episode_closed_by_clean_audit_clears(clock, paths):
    """A held episode whose drift disappears closes on a conclusive clean audit."""
    _seed(paths, [DOCKER, CRON])
    clock.at(0)
    assert _reconcile(paths, _Audit({X}))["outcome"] == "unexpected_held"
    clock.at(6)
    assert _reconcile(paths, _Audit(set()))["outcome"] == rbl.OUTCOME_CLEARED_CLEAN


# ---------------------------------------------------------------------------
# T003 — fail closed on an inconclusive audit
# ---------------------------------------------------------------------------


def test_inconclusive_after_window_fails_closed(clock, paths):
    _seed(paths, [])
    outcomes = _run_series(clock, paths, [(0, {X}), (6, None), (12, None), (18, None)])
    assert outcomes == ["unexpected_held", "inconclusive", "inconclusive", "unexpected_drift"]
    clock.at(24)
    r = _reconcile(paths, _Audit(None))
    assert r["outcome"] == "unexpected_drift"
    assert r["unexpected"] == [X]
    assert r["alert_key"] == f"unexpected_drift:{X}"


def test_inconclusive_control_without_episode_stays_inconclusive(clock, paths):
    _seed(paths, [])
    outcomes = _run_series(clock, paths, [(0, None), (6, None), (12, None), (18, None),
                                          (40, None)])
    assert outcomes == ["inconclusive"] * 5


def test_registry_unreadable_is_inconclusive_and_fails_closed(clock, paths, monkeypatch):
    _seed(paths, [])
    clock.at(0)
    _reconcile(paths, _Audit({X}))
    monkeypatch.setattr(rbl, "load_audited_surfaces_or_error", lambda: (None, "boom"))
    clock.at(6)
    r6 = rbl.reconcile(token_path=paths["token"], audit_runner=_Audit({X}),
                       stamp_pending_path=paths["stamp"], applied_record_paths=["p6"])
    assert r6["outcome"] == "inconclusive"
    assert rbl.read_token(paths["token"])["awaiting_stamp"] == ["p6"]
    clock.at(18)
    r18 = rbl.reconcile(token_path=paths["token"], audit_runner=_Audit({X}),
                        stamp_pending_path=paths["stamp"])
    assert r18["outcome"] == "unexpected_drift"


# ---------------------------------------------------------------------------
# T004 — awaiting-stamp queue and the stamp-pending file
# ---------------------------------------------------------------------------


def test_non_final_outcomes_queue_and_final_outcome_stamps_all(clock, paths):
    _seed(paths, [DOCKER])
    clock.at(0)
    r1 = _reconcile(paths, _Audit({DOCKER, CRON}), applied_record_paths=["r/a.yaml"])
    assert r1["stamp_targets"] == []
    clock.at(3)
    r2 = _reconcile(paths, _Audit(None), applied_record_paths=["r/b.yaml", "r/a.yaml"])
    assert r2["outcome"] == "inconclusive" and r2["stamp_targets"] == []
    assert rbl.read_token(paths["token"])["awaiting_stamp"] == ["r/a.yaml", "r/b.yaml"]
    assert rbl.pending_stamp(paths["stamp"]) is None
    clock.at(6)
    r3 = _reconcile(paths, _Audit({DOCKER}), applied_record_paths=["r/c.yaml"])
    assert r3["outcome"] == rbl.OUTCOME_COMPLETED
    assert r3["stamp_targets"] == ["r/a.yaml", "r/b.yaml", "r/c.yaml"]
    assert r3["annotation_extra"] == {"held_then_cleared": True, "held_since_utc": _iso(0)}
    pending = rbl.pending_stamp(paths["stamp"])
    assert pending is not None
    assert sorted(pending["records"]) == ["r/a.yaml", "r/b.yaml", "r/c.yaml"]
    ann = pending["records"]["r/a.yaml"]
    assert ann["outcome"] == "completed"
    assert ann["held_then_cleared"] is True and ann["held_since_utc"] == _iso(0)
    assert ann["baseline_count"] == _BASELINE_COUNT


def test_provenance_control_without_hold_has_no_extra(clock, paths):
    """Positive control: the same completed outcome without a prior hold."""
    _seed(paths, [DOCKER])
    clock.at(6)
    r = _reconcile(paths, _Audit({DOCKER}), applied_record_paths=["r/c.yaml"])
    assert r["outcome"] == rbl.OUTCOME_COMPLETED
    assert r["annotation_extra"] == {}
    ann = rbl.pending_stamp(paths["stamp"])["records"]["r/c.yaml"]
    assert "held_then_cleared" not in ann


def test_unexpected_drift_stamps_without_held_extra_and_keeps_token(clock, paths):
    _seed(paths, [], episode_provenance={"held_since_utc": _iso(-30), "held_unexpected": [Y]})
    clock.at(0)
    _reconcile(paths, _Audit({X}), applied_record_paths=["r/a.yaml"])
    clock.at(18)
    r = _reconcile(paths, _Audit({X}), applied_record_paths=["r/b.yaml"])
    assert r["outcome"] == "unexpected_drift"
    assert r["stamp_targets"] == ["r/a.yaml", "r/b.yaml"]
    assert r["annotation_extra"] == {}
    token = rbl.read_token(paths["token"])
    assert token.get("awaiting_stamp", []) == []
    ann = rbl.pending_stamp(paths["stamp"])["records"]["r/a.yaml"]
    assert ann["outcome"] == "unexpected_drift" and ann["unexpected"] == [X]


class _Crash(BaseException):
    """Simulates the process dying (not an Exception the engine may swallow)."""


def test_crash_after_stamp_write_keeps_targets(clock, paths, monkeypatch):
    _seed(paths, [DOCKER], awaiting_stamp=["r/a.yaml"])
    clock.at(6)

    def boom(*a, **kw):
        raise _Crash()

    monkeypatch.setattr(rbl, "clear_token", boom)
    with pytest.raises(_Crash):
        _reconcile(paths, _Audit({DOCKER}), applied_record_paths=["r/b.yaml"])
    pending = rbl.pending_stamp(paths["stamp"])
    assert pending is not None
    assert sorted(pending["records"]) == ["r/a.yaml", "r/b.yaml"]


def test_crash_control_normal_run_deletes_token(clock, paths):
    _seed(paths, [DOCKER], awaiting_stamp=["r/a.yaml"])
    clock.at(6)
    r = _reconcile(paths, _Audit({DOCKER}), applied_record_paths=["r/b.yaml"])
    assert r["outcome"] == rbl.OUTCOME_COMPLETED
    assert not paths["token"].exists()
    assert sorted(rbl.pending_stamp(paths["stamp"])["records"]) == ["r/a.yaml", "r/b.yaml"]


def test_two_final_outcomes_without_ack_merge(clock, paths):
    _seed(paths, [DOCKER])
    clock.at(6)
    _reconcile(paths, _Audit({DOCKER}), applied_record_paths=["r/a.yaml"])
    _seed(paths, [CRON])
    clock.at(12)
    r = _reconcile(paths, _Audit(set()), applied_record_paths=["r/b.yaml", "r/a.yaml"])
    assert r["outcome"] == rbl.OUTCOME_CLEARED_CLEAN
    pending = rbl.pending_stamp(paths["stamp"])
    assert sorted(pending["records"]) == ["r/a.yaml", "r/b.yaml"]
    # A record present in both batches keeps the latest annotation.
    assert pending["records"]["r/a.yaml"]["outcome"] == "cleared_clean"
    assert pending["targets"] == ["r/a.yaml", "r/b.yaml"]


def test_ack_removes_only_named_records_then_deletes(clock, paths):
    _seed(paths, [DOCKER])
    clock.at(6)
    _reconcile(paths, _Audit({DOCKER}), applied_record_paths=["a", "b"])
    rbl.ack_stamp(["a"], paths["stamp"])
    assert sorted(rbl.pending_stamp(paths["stamp"])["records"]) == ["b"]
    rbl.ack_stamp(["b", "not-there"], paths["stamp"])
    assert not paths["stamp"].exists()
    assert rbl.pending_stamp(paths["stamp"]) is None


def test_malformed_stamp_file_reads_empty_and_is_not_deleted(paths):
    paths["stamp"].parent.mkdir(parents=True, exist_ok=True)
    paths["stamp"].write_text("{not json", encoding="utf-8")
    assert rbl.pending_stamp(paths["stamp"]) is None
    rbl.ack_stamp(["a"], paths["stamp"])  # must not raise
    assert paths["stamp"].read_text(encoding="utf-8") == "{not json"


def test_merge_into_malformed_stamp_file_preserves_it_aside(clock, paths):
    paths["stamp"].parent.mkdir(parents=True, exist_ok=True)
    paths["stamp"].write_text("{not json", encoding="utf-8")
    _seed(paths, [DOCKER])
    clock.at(6)
    _reconcile(paths, _Audit({DOCKER}), applied_record_paths=["a"])
    assert sorted(rbl.pending_stamp(paths["stamp"])["records"]) == ["a"]
    aside = list(paths["stamp"].parent.glob("rebaseline-stamp-pending.json.corrupt-*"))
    assert len(aside) == 1 and aside[0].read_text(encoding="utf-8") == "{not json"


def test_missing_stamp_file_ack_is_noop(paths):
    rbl.ack_stamp(["a"], paths["stamp"])
    assert rbl.pending_stamp(paths["stamp"]) is None


def test_default_stamp_path_follows_state_dir(clock, paths, tmp_path, monkeypatch):
    monkeypatch.setattr(rbl, "DEFAULT_STATE_DIR", tmp_path / "redirected")
    _seed(paths, [DOCKER])
    clock.at(6)
    rbl.reconcile(token_path=paths["token"], audit_runner=_Audit({DOCKER}), registry=_REGISTRY,
                  baselines_dir=paths["baselines"], applied_record_paths=["a"])
    assert (tmp_path / "redirected" / "rebaseline-stamp-pending.json").exists()
    assert "a" in rbl.pending_stamp()["records"]


# ---------------------------------------------------------------------------
# T005 — set-keyed alert key
# ---------------------------------------------------------------------------


def test_alert_key_is_set_keyed(clock, paths):
    _seed(paths, [])
    _run_series(clock, paths, [(0, {X})])
    clock.at(18)
    k1 = _reconcile(paths, _Audit({X}))["alert_key"]
    clock.at(24)
    k2 = _reconcile(paths, _Audit({X}))["alert_key"]
    clock.at(30)
    k3 = _reconcile(paths, _Audit({Y, X}))["alert_key"]
    assert k1 == k2 == f"unexpected_drift:{X}"
    assert k3 == f"unexpected_drift:{X},{Y}"
    assert k3 != k1


# ---------------------------------------------------------------------------
# Back-compat: _tick calls reconcile() with no arguments
# ---------------------------------------------------------------------------


def test_reconcile_with_no_arguments_still_works(clock, monkeypatch):
    monkeypatch.setattr(rbl, "load_audited_surfaces_or_error", lambda: (_REGISTRY, None))
    assert rbl.reconcile()["outcome"] == rbl.OUTCOME_NOT_REQUIRED
    rbl.write_token({"schema_version": 1, "pending_since_utc": _iso(-60),
                     "expected_baselines": [], "alerts_emitted": []})
    monkeypatch.setattr(rbl, "_default_audit_runner", _Audit({X}))
    clock.at(0)
    r = rbl.reconcile()
    assert r["outcome"] == "unexpected_held" and r["stamp_targets"] == []
    assert json.loads(rbl.DEFAULT_TOKEN_PATH.read_text())["pinned_unexpected"] == [X]


def test_crash_before_stamp_write_keeps_this_ticks_targets_in_token(clock, paths, monkeypatch):
    """Crash between the token write and the stamp-pending write: the token
    still holds every target, including the ones applied on this tick."""
    _seed(paths, [], awaiting_stamp=["r/a.yaml"])
    clock.at(6)

    def boom(*a, **kw):
        raise _Crash()

    monkeypatch.setattr(rbl, "_merge_stamp_pending", boom)
    with pytest.raises(_Crash):
        _reconcile(paths, _Audit(set()), applied_record_paths=["r/b.yaml"])
    assert rbl.read_token(paths["token"])["awaiting_stamp"] == ["r/a.yaml", "r/b.yaml"]


def test_failed_stamp_write_keeps_token_and_queue(clock, paths, monkeypatch):
    _seed(paths, [], awaiting_stamp=["r/a.yaml"])
    clock.at(6)
    real_write = rbl._write_stamp_file
    monkeypatch.setattr(rbl, "_write_stamp_file", lambda *a, **kw: False)
    r = _reconcile(paths, _Audit(set()), applied_record_paths=["r/b.yaml"])
    assert r["outcome"] == rbl.OUTCOME_CLEARED_CLEAN
    assert r["stamp_pending_write_failed"] is True
    assert rbl.read_token(paths["token"])["awaiting_stamp"] == ["r/a.yaml", "r/b.yaml"]
    # Control: the same run with a working stamp file deletes the token.
    # (Not monkeypatch.undo(): that would also undo conftest's /data redirect.)
    monkeypatch.setattr(rbl, "_write_stamp_file", real_write)
    r2 = _reconcile(paths, _Audit(set()))
    assert r2["outcome"] == rbl.OUTCOME_CLEARED_CLEAN and "stamp_pending_write_failed" not in r2
    assert not paths["token"].exists()
    assert sorted(rbl.pending_stamp(paths["stamp"])["records"]) == ["r/a.yaml", "r/b.yaml"]


def test_far_future_episode_start_is_clamped_and_still_alerts(clock, paths):
    _seed(paths, [], episode_since_utc=_iso(24 * 60), episode_unexpected=[X],
          pinned_unexpected=[X])
    outcomes = _run_series(clock, paths, [(0, {X}), (6, {X}), (12, {X}), (18, {X})])
    assert outcomes == ["unexpected_held"] * 3 + ["unexpected_drift"]


def test_far_future_control_small_skew_keeps_start(clock, paths):
    """Control: a start only slightly ahead (inside one window) is kept."""
    _seed(paths, [], episode_since_utc=_iso(5), episode_unexpected=[X], pinned_unexpected=[X])
    clock.at(0)
    assert _reconcile(paths, _Audit({X}))["outcome"] == "unexpected_held"
    assert rbl.read_token(paths["token"])["episode_since_utc"] == _iso(5)


# ---------------------------------------------------------------------------
# Post-merge fix round (#1164)
# ---------------------------------------------------------------------------


class _RaisingAudit:
    def __call__(self, cmd):
        raise OSError("sg: cannot exec")


def test_f2_applied_paths_survive_an_audit_runner_crash(clock, paths):
    """F2: this tick's records are durable BEFORE the audit runs, and a runner
    exception is inconclusive (never raised)."""
    _seed(paths, [DOCKER])
    clock.at(0)
    r = _reconcile(paths, _RaisingAudit(), applied_record_paths=["r/a.yaml"])
    assert r["outcome"] == rbl.OUTCOME_INCONCLUSIVE
    assert rbl.read_token(paths["token"])["awaiting_stamp"] == ["r/a.yaml"]
    # "Restart": a later tick reaches a final outcome and stamps them.
    clock.at(6)
    r2 = _reconcile(paths, _Audit({DOCKER}))
    assert r2["outcome"] == rbl.OUTCOME_COMPLETED
    assert r2["stamp_targets"] == ["r/a.yaml"]
    assert "r/a.yaml" in rbl.pending_stamp(paths["stamp"])["records"]


def test_f2_paths_are_in_the_token_when_the_audit_process_dies(clock, paths):
    """F2: a hard crash inside the audit (BaseException) still leaves the
    records queued in the token; control: a normal held tick queues them too."""
    _seed(paths, [DOCKER])
    clock.at(0)

    def _die(cmd):
        raise _Crash()

    with pytest.raises(_Crash):
        _reconcile(paths, _die, applied_record_paths=["r/a.yaml"])
    assert rbl.read_token(paths["token"])["awaiting_stamp"] == ["r/a.yaml"]


def _crash_after_merge(monkeypatch):
    real = rbl._merge_stamp_pending

    def merge_then_die(*a, **kw):
        assert real(*a, **kw)
        raise _Crash()

    monkeypatch.setattr(rbl, "_merge_stamp_pending", merge_then_die)
    return real


@pytest.mark.parametrize("final", ["completed", "unexpected_drift"])
def test_f3_crash_after_handoff_then_replay_ack_is_not_restamped(clock, paths, monkeypatch, final):
    """F3: crash after the stamp-pending merge, before awaiting_stamp is
    cleared; the startup replay stamps + acks; the next final outcome must
    not hand the same record off again with a new at_utc."""
    if final == "completed":
        _seed(paths, [DOCKER])
        drift = {DOCKER}
    else:
        _seed(paths, [], episode_since_utc=_iso(-20), episode_unexpected=[X],
              pinned_unexpected=[X])
        drift = {X}
    clock.at(0)
    real = _crash_after_merge(monkeypatch)
    with pytest.raises(_Crash):
        _reconcile(paths, _Audit(drift), applied_record_paths=["r/a.yaml"])
    monkeypatch.setattr(rbl, "_merge_stamp_pending", real)
    assert rbl.read_token(paths["token"])["awaiting_stamp"] == ["r/a.yaml"]
    first = rbl.pending_stamp(paths["stamp"])["records"]["r/a.yaml"]
    assert first["outcome"] == final

    # Startup replay: the tick stamps the record and acknowledges it.
    rbl.ack_stamp(["r/a.yaml"], paths["stamp"], token_path=paths["token"])
    assert rbl.pending_stamp(paths["stamp"]) is None

    # Next reconcile reaches another final outcome: no re-handoff of r/a.yaml,
    # while a record applied on THIS tick is handed off (positive control).
    clock.at(30)
    r = _reconcile(paths, _Audit(set() if final == "completed" else {X}),
                   applied_record_paths=["r/b.yaml"])
    assert r["outcome"] in rbl.FINAL_OUTCOMES
    assert r["stamp_targets"] == ["r/b.yaml"]
    assert sorted(rbl.pending_stamp(paths["stamp"])["records"]) == ["r/b.yaml"]


def test_f3_a_target_still_pending_keeps_its_first_annotation(clock, paths, monkeypatch):
    """F3: a target already in stamp-pending (not yet acked) is not handed off
    again, so its first annotation (and at_utc) is kept."""
    _seed(paths, [], episode_since_utc=_iso(-20), episode_unexpected=[X],
          pinned_unexpected=[X])
    clock.at(0)
    real = _crash_after_merge(monkeypatch)
    with pytest.raises(_Crash):
        _reconcile(paths, _Audit({X}), applied_record_paths=["r/a.yaml"])
    monkeypatch.setattr(rbl, "_merge_stamp_pending", real)
    first = dict(rbl.pending_stamp(paths["stamp"])["records"]["r/a.yaml"])
    clock.at(6)
    r = _reconcile(paths, _Audit({X}), applied_record_paths=["r/b.yaml"])
    assert r["outcome"] == "unexpected_drift"
    records = rbl.pending_stamp(paths["stamp"])["records"]
    assert records["r/a.yaml"] == first
    assert records["r/b.yaml"]["at_utc"] == _iso(6)  # control: new target handed off
    assert rbl.read_token(paths["token"]).get("awaiting_stamp", []) == []


@pytest.mark.parametrize("bad", ["garbage", 7, {"a": 1}, [X, 3]])
def test_f6_malformed_pins_are_preserved_and_fail_safe(clock, paths, bad):
    """F6: a malformed pinned_unexpected is never overwritten, and with the
    pins unreadable no drift is trusted as expected: it is held, then alerts."""
    _seed(paths, [DOCKER], pinned_unexpected=bad)
    clock.at(0)
    audit = _Audit({DOCKER})
    r = _reconcile(paths, audit)
    assert r["outcome"] == rbl.OUTCOME_UNEXPECTED_HELD
    assert r["unexpected"] == [DOCKER]
    assert audit.rebaselines == 0
    assert rbl.read_token(paths["token"])["pinned_unexpected"] == bad
    clock.at(18)
    assert _reconcile(paths, _Audit({DOCKER}))["outcome"] == rbl.OUTCOME_UNEXPECTED_DRIFT
    assert rbl.read_token(paths["token"])["pinned_unexpected"] == bad


def test_f6_control_wellformed_empty_pins_rebaseline(clock, paths):
    _seed(paths, [DOCKER], pinned_unexpected=[])
    clock.at(0)
    audit = _Audit({DOCKER})
    assert _reconcile(paths, audit)["outcome"] == rbl.OUTCOME_COMPLETED
    assert audit.rebaselines == 1


@pytest.mark.parametrize("escalate", ["conclusive", "inconclusive"])
def test_f7_an_alerted_episode_leaves_no_held_then_cleared_provenance(clock, paths, escalate):
    """F7: once an episode escalated to unexpected_drift it was not "held then
    cleared"; later records on the token must not be stamped that way."""
    _seed(paths, [DOCKER], episode_provenance={"held_since_utc": _iso(-30),
                                               "held_unexpected": [Y]})
    clock.at(0)
    assert _reconcile(paths, _Audit({DOCKER, CRON}))["outcome"] == "unexpected_held"
    clock.at(18)
    r = _reconcile(paths, _Audit({DOCKER, CRON} if escalate == "conclusive" else None))
    assert r["outcome"] == "unexpected_drift"
    assert rbl.FIELD_EPISODE_PROVENANCE not in rbl.read_token(paths["token"])
    clock.at(24)
    r = _reconcile(paths, _Audit({DOCKER}), applied_record_paths=["r/z.yaml"])
    assert r["outcome"] == rbl.OUTCOME_COMPLETED
    assert r["annotation_extra"] == {}
    assert "held_then_cleared" not in rbl.pending_stamp(paths["stamp"])["records"]["r/z.yaml"]


def test_f7_control_a_held_episode_that_clears_keeps_provenance(clock, paths):
    _seed(paths, [DOCKER])
    clock.at(0)
    assert _reconcile(paths, _Audit({DOCKER, CRON}))["outcome"] == "unexpected_held"
    clock.at(12)
    r = _reconcile(paths, _Audit({DOCKER}), applied_record_paths=["r/z.yaml"])
    assert r["outcome"] == rbl.OUTCOME_COMPLETED
    assert r["annotation_extra"] == {"held_then_cleared": True, "held_since_utc": _iso(0)}


def test_f8_early_jittered_5_minute_ticks_alert_on_the_third_tick(clock, paths):
    """F8: at a 5-min timer whose ticks land a little early, the third tick
    after the first observation (~14.7 min) alerts; a 900 s window would slip
    the alert to the fourth (~19.6 min), at the edge of NFR-001's 20 min."""
    _seed(paths, [])
    outcomes = _run_series(clock, paths, [(0, {X}), (4.9, {X}), (9.8, {X}), (14.7, {X})])
    assert outcomes == ["unexpected_held"] * 3 + ["unexpected_drift"]


def test_f8_control_inside_14_minutes_still_holds(clock, paths):
    _seed(paths, [])
    outcomes = _run_series(clock, paths, [(0, {X}), (13.9, {X})])
    assert outcomes == ["unexpected_held", "unexpected_held"]


def test_f8_token_write_failure_fails_closed(clock, paths, monkeypatch):
    """F8: if the episode cannot be persisted, every tick would reopen it at
    now and hold forever; fail closed to unexpected_drift instead."""
    _seed(paths, [])
    clock.at(0)
    real_replace = rbl.os.replace
    token_path = paths["token"]

    def _replace(src, dst):
        if pathlib.Path(dst) == token_path:
            raise OSError(28, "No space left on device")
        return real_replace(src, dst)

    monkeypatch.setattr(rbl.os, "replace", _replace)
    r = _reconcile(paths, _Audit({X}))
    assert r["outcome"] == rbl.OUTCOME_UNEXPECTED_DRIFT
    assert r["alert_key"] == f"unexpected_drift:{X}"
    assert r.get("token_write_failed") is True
    # Control: the same tick with a working token write holds.
    monkeypatch.setattr(rbl.os, "replace", real_replace)
    assert _reconcile(paths, _Audit({X}))["outcome"] == rbl.OUTCOME_UNEXPECTED_HELD


def test_f8_inconclusive_clamps_a_far_future_episode_start(clock, paths):
    """F8: the inconclusive path clamps a start more than one window ahead,
    as the conclusive path does, so fail-closed still fires."""
    _seed(paths, [], episode_since_utc=_iso(24 * 60), episode_unexpected=[X],
          pinned_unexpected=[X])
    outcomes = _run_series(clock, paths, [(0, None), (6, None), (12, None), (18, None)])
    assert outcomes == ["inconclusive"] * 3 + ["unexpected_drift"]


def test_f8_inconclusive_control_small_skew_keeps_start(clock, paths):
    _seed(paths, [], episode_since_utc=_iso(5), episode_unexpected=[X], pinned_unexpected=[X])
    clock.at(0)
    assert _reconcile(paths, _Audit(None))["outcome"] == "inconclusive"
    assert rbl.read_token(paths["token"])["episode_since_utc"] == _iso(5)


# ---------------------------------------------------------------------------
# Re-check round (#1164 G1, G2)
# ---------------------------------------------------------------------------


def _ed_push(monkeypatch, paths, minute: float) -> list[str]:
    """What audit.sh would push for an X drift record at clock *minute*."""
    spec = importlib.util.spec_from_file_location(
        "felix_deployer_expected_drift_g1", FELIX_DEPLOYER_DIR / "expected_drift.py")
    ed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ed)
    monkeypatch.setenv("EXPECTED_DRIFT_TOKEN_PATH", str(paths["token"]))
    lines = [f"[ALERT] {X} changed since baseline: 1c1"]
    return ed.push_lines(lines, now=T0 + _dt.timedelta(minutes=minute))


def test_g1_episode_on_a_fresh_token_shares_the_tokens_deadline(clock, paths, monkeypatch):
    """G1: inconclusive 0-10, drift first seen at 10 on a token created at 0:
    one deadline (pending_since + W), not two back-to-back windows."""
    _seed(paths, [], pending_since_utc=_iso(0))
    outcomes = _run_series(clock, paths, [(0, None), (5, None), (10, {X})])
    assert outcomes == ["inconclusive", "inconclusive", "unexpected_held"]
    assert rbl.read_token(paths["token"])["episode_since_utc"] == _iso(0)
    assert _ed_push(monkeypatch, paths, 13) == []          # still inside the one window
    assert _ed_push(monkeypatch, paths, 14.5) != []        # pushes after pending + W
    clock.at(14.5)
    assert _reconcile(paths, _Audit({X}))["outcome"] == rbl.OUTCOME_UNEXPECTED_DRIFT


def test_g1_control_drift_on_a_stale_token_gets_a_full_window(clock, paths, monkeypatch):
    _seed(paths, [], pending_since_utc=_iso(-60))
    outcomes = _run_series(clock, paths, [(10, {X}), (23, {X}), (24.5, {X})])
    assert outcomes == ["unexpected_held", "unexpected_held", "unexpected_drift"]
    assert rbl.read_token(paths["token"])["episode_since_utc"] == _iso(10)


def test_g1_control_cutover_held_then_cleared_never_alerts(clock, paths):
    _seed(paths, [DOCKER], pending_since_utc=_iso(0))
    outcomes = _run_series(clock, paths, [(0, {DOCKER, CRON}), (6, {DOCKER, CRON}),
                                          (12, {DOCKER})])
    assert outcomes == ["unexpected_held", "unexpected_held", rbl.OUTCOME_COMPLETED]


def test_g2_failed_token_retirement_keeps_the_stamp_pending_entry(clock, paths, monkeypatch):
    """G2: if ack cannot retire the path from awaiting_stamp, the stamp-pending
    entry stays so the next tick retries; control: a working write clears both."""
    _seed(paths, [], awaiting_stamp=["r/a.yaml"])
    rbl._merge_stamp_pending("completed", ["r/a.yaml"], {"outcome": "completed",
                                                         "at_utc": _iso(0)}, paths["stamp"])
    real_replace = rbl.os.replace

    def _replace(src, dst):
        if pathlib.Path(dst) == paths["token"]:
            raise OSError(28, "No space left on device")
        return real_replace(src, dst)

    monkeypatch.setattr(rbl.os, "replace", _replace)
    rbl.ack_stamp(["r/a.yaml"], paths["stamp"], token_path=paths["token"])
    assert "r/a.yaml" in rbl.pending_stamp(paths["stamp"])["records"]
    assert rbl.read_token(paths["token"])["awaiting_stamp"] == ["r/a.yaml"]

    monkeypatch.setattr(rbl.os, "replace", real_replace)
    rbl.ack_stamp(["r/a.yaml"], paths["stamp"], token_path=paths["token"])
    assert rbl.pending_stamp(paths["stamp"]) is None
    assert rbl.read_token(paths["token"])["awaiting_stamp"] == []


class _SlowAudit(_Audit):
    """An audit that advances the fake clock while it runs."""

    def __init__(self, drift, clock, end_minute):
        super().__init__(drift)
        self.clock, self.end = clock, end_minute

    def __call__(self, cmd):
        self.clock.at(self.end)
        return super().__call__(cmd)


def test_g1b_audit_started_while_fresh_anchors_at_pending_since(clock, paths):
    """An audit that BEGINS while the token is fresh (839 s) and returns after
    the deadline (841 s) must not start a second window."""
    _seed(paths, [], pending_since_utc=_iso(0))
    clock.at(839 / 60)
    r = _reconcile(paths, _SlowAudit({X}, clock, 841 / 60))
    assert r["episode_since_utc"] == _iso(0)
    assert r["outcome"] == rbl.OUTCOME_UNEXPECTED_DRIFT


def test_g1b_control_audit_starting_after_the_deadline_gets_a_full_window(clock, paths):
    _seed(paths, [], pending_since_utc=_iso(0))
    clock.at(841 / 60)
    r = _reconcile(paths, _SlowAudit({X}, clock, 842 / 60))
    assert r["outcome"] == rbl.OUTCOME_UNEXPECTED_HELD
    assert r["episode_since_utc"] == _iso(841 / 60)
