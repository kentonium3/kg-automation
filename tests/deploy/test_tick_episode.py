"""Tick-path tests for the rebaseline episode window (#1164, WP02).

Contract: ``kitty-specs/rebaseline-cutover-writer-pause-01M8Q5VN/contracts/
rebaseline-lifecycle-v2-delta.md`` (revision 3), clauses C2, C5, the
stamp-pending file and the amended #688 record stamp.

Every test drives the REAL tick entry point (``_tick.run_tick``) against the
REAL engine (``rebaseline.reconcile``) and the REAL alert dedupe
(``notify.dispatch_rebaseline_alert``).  Only the edges are faked: git (a
recording fake whose ``checkout HEAD --`` really restores a file), the apply
gate, ``_record_success`` (writes a real, schema-valid applied record), the
audit subprocess, the alert bus ``emit`` and the engine clock.

Every suppression assertion ("no alert", "unstamped", "no commit") has a
same-fixture positive control showing the thing being withheld does happen
when the condition changes, so a broken fixture cannot pass vacuously.

Host state: ``tests/deploy/conftest.py`` redirects ``DEFAULT_STATE_DIR`` and the
other ``/data`` constants into ``tmp_path`` for every live module instance.
"""

from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import pathlib
import sys
from typing import Any

import pytest
import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
FELIX_DEPLOYER_DIR = REPO_ROOT / "scripts" / "deploy" / "felix-deployer"


def _load_module(name: str, path: pathlib.Path):
    for p in (str(REPO_ROOT), str(FELIX_DEPLOYER_DIR)):
        if p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# _tick does ``import notify`` / ``import rebaseline`` at load time, so the
# siblings are registered first (same pattern as test_tick_rebaseline.py).
notify = _load_module("notify", FELIX_DEPLOYER_DIR / "notify.py")
rebaseline = _load_module("rebaseline", FELIX_DEPLOYER_DIR / "rebaseline.py")
tick = _load_module("felix_deployer_tick_episode_under_test", FELIX_DEPLOYER_DIR / "_tick.py")

from scripts.common.alert_bus import AlertResult
from scripts.deploy.lib import LibResult
from scripts.deploy.lib import applied as _applied_lib
from scripts.deploy.lib import apply as _apply_lib

PRE = "aaaa0000" * 5
POST = "bbbb1111" * 5
DEPLOY_SHA = "dep10000" * 5

EXPECTED = "openclaw-config.txt"
CRON = "openclaw-cron.txt"
DOCKER = "docker-containers.txt"

T0 = _dt.datetime(2026, 11, 30, 12, 0, 0, tzinfo=_dt.UTC)
WINDOW = rebaseline.CONFIRM_WINDOW_SECONDS


def _iso(seconds: float) -> str:
    return (T0 + _dt.timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Proc:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _Audit:
    """Stateful audit fake: reports ``drifted`` until the rebaseline command runs."""

    def __init__(self, drifted: list[str]):
        self.drifted = list(drifted)

    def __call__(self, cmd):
        if "rm " in " ".join(cmd):
            self.drifted = []
            return _Proc(0, "Security audit: All clear")
        if self.drifted:
            return _Proc(1, "\n".join(f"[ALERT] {b} changed since baseline: -a" for b in self.drifted))
        return _Proc(0, "Security audit 2026-11-30: All clear")


class _Git:
    """Recording git fake.  ``commit`` snapshots the staged files as HEAD;
    ``checkout HEAD -- <paths>`` really restores them, so a failed stamp commit
    leaves the working tree exactly as the production restore intends."""

    def __init__(self, repo: pathlib.Path):
        self.repo = repo
        self.calls: list[list[str]] = []
        self.head: dict[str, str] = {}
        self.staged: list[str] = []
        self.commit_rc = 0
        self.commits: list[str] = []
        self._sha = DEPLOY_SHA

    def __call__(self, args: list[str], cwd: pathlib.Path) -> _Proc:
        self.calls.append(list(args))
        cmd = args[0] if args else ""
        if cmd == "rev-parse":
            return _Proc(0, self._sha + "\n")
        if cmd == "add":
            self.staged = list(args[1:])
            return _Proc(0)
        if cmd == "commit":
            if self.commit_rc:
                return _Proc(self.commit_rc, stderr="hook refused")
            for rel in self.staged:
                self.head[rel] = (self.repo / rel).read_text(encoding="utf-8")
            self.staged = []
            self._sha = f"{len(self.commits) + 1:08d}" * 5
            self.commits.append(args[2] if len(args) > 2 else "")
            return _Proc(0)
        if cmd == "checkout" and args[1:3] == ["HEAD", "--"]:
            for rel in args[3:]:
                (self.repo / rel).write_text(self.head[rel], encoding="utf-8")
            self.staged = []
            return _Proc(0)
        if cmd == "status" and "--porcelain" in args and "--" in args:
            # ``status --porcelain -- <paths>``: a path is dirty when its working
            # copy differs from the fake HEAD, untracked when HEAD lacks it.
            lines = []
            for rel in args[args.index("--") + 1:]:
                if rel not in self.head:
                    lines.append(f"?? {rel}")
                elif (self.repo / rel).read_text(encoding="utf-8") != self.head[rel]:
                    lines.append(f" M {rel}")
            return _Proc(0, "".join(f"{ln}\n" for ln in lines))
        return _Proc(0)  # push / merge-base / cat-file

    def stamp_commits(self) -> list[str]:
        return [m for m in self.commits if m.startswith("deploy(rebaseline)")]


@pytest.fixture()
def world(monkeypatch, tmp_path):
    """A repo, a seeded pending token, a controllable clock and a recording bus."""
    repo = tmp_path / "repo"
    for sub in ("queued", "applied", "failed"):
        (repo / "deploys" / sub).mkdir(parents=True)

    registry, err = rebaseline.load_audited_surfaces_or_error()
    assert err is None
    baselines = tmp_path / "baselines"
    baselines.mkdir()
    for i in range(registry["expected_baseline_count"]):
        (baselines / f"b{i}.txt").write_text("x")
    monkeypatch.setattr(rebaseline, "DEFAULT_BASELINES_DIR", baselines)

    clock = {"now": 0.0}
    monkeypatch.setattr(rebaseline, "_utc_now_iso", lambda: _iso(clock["now"]))

    git = _Git(repo)
    monkeypatch.setattr(tick, "_git", git)
    monkeypatch.setenv("DEPLOY_CHECKOUT_LOCK", str(tmp_path / "checkout.lock"))
    monkeypatch.setattr(tick, "DEFAULT_STATE_DIR", tmp_path / "tick-state")
    monkeypatch.setattr(
        tick, "advance_checkout",
        lambda repo_root, **kw: tick.AdvanceResult(
            ok=True, advanced=True, pre_head=PRE, post_head=POST, origin_head=POST,
            behind=1, ahead=0, diverged=False,
        ),
    )
    monkeypatch.setattr(rebaseline, "observe", lambda *a, **kw: {"outcome": "not_required"})
    monkeypatch.setattr(
        _apply_lib, "dry_run_then_apply_gate",
        lambda manifest, path: LibResult(ok=True, summary="applied", details={}),
    )

    def _record_success(repo_root, manifest_path, manifest_data, head_sha):
        name = manifest_data["name"]
        rel = f"deploys/applied/{name}.yaml"
        record = {
            "schema_version": "v1", "name": f"deploy-{name}",
            "mission_slug": "rebaseline-cutover-writer-pause-01M8Q5VN", "tier": 3,
            "entrypoint": "scripts/deploy/noop.sh", "audited_surface": True,
            "created_at": "2026-11-30T12:00:00Z", "created_by": "felix-deployer",
            "apply_mode": "manifest", "applied_at": "2026-11-30T12:00:00Z",
        }
        (repo_root / rel).write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")
        git.head[rel] = (repo_root / rel).read_text(encoding="utf-8")
        manifest_path.unlink()
        return tick._RecordResult(ok=True, pushed=True, commit_sha=DEPLOY_SHA,
                                  applied_path=str(repo_root / rel))

    monkeypatch.setattr(tick, "_record_success", _record_success)

    sent: list[Any] = []

    def _emit(alert):
        sent.append(alert)
        return AlertResult(ok=True, reason=None, topic_configured=True)

    monkeypatch.setattr(notify, "emit", _emit)
    assert tick._notify is notify and tick._rebaseline is rebaseline

    state = rebaseline.DEFAULT_STATE_DIR
    assert not str(state).startswith("/data"), state

    def seed_token(**extra):
        token = {
            "schema_version": rebaseline.SCHEMA_VERSION,
            "pending_since_utc": _iso(-2000),
            "observed_head_sha": POST, "surface_ids": ["openclaw-config"],
            "expected_baselines": [EXPECTED],
            "matched_files": ["scripts/openclaw/openclaw.json"],
            "last_check_utc": None, "alerts_emitted": [],
            **extra,
        }
        rebaseline.write_token(token)

    def queue(name: str):
        (repo / "deploys" / "queued" / f"{name}.yaml").write_text(
            yaml.safe_dump({"name": name, "tier": 3, "entrypoint": "scripts/noop.sh"}),
            encoding="utf-8",
        )
        return f"deploys/applied/{name}.yaml"

    log_dir = tmp_path / "logs"
    log_dir.mkdir()

    def run(at: float, audit: _Audit) -> list[dict[str, Any]]:
        clock["now"] = at
        monkeypatch.setattr(rebaseline, "_default_audit_runner", audit)
        for f in log_dir.glob("*.jsonl"):
            f.unlink()
        assert tick.run_tick(repo_root=repo, log_dir=log_dir) == 0
        entries = [json.loads(ln) for f in log_dir.glob("*.jsonl")
                   for ln in f.read_text().splitlines() if ln.strip()]
        assert not [e for e in entries if e.get("event") in ("tick_error", "rebaseline_error")], entries
        return entries

    def record(rel: str) -> dict[str, Any]:
        return yaml.safe_load((repo / rel).read_text(encoding="utf-8"))

    return {"repo": repo, "git": git, "sent": sent, "seed_token": seed_token,
            "queue": queue, "run": run, "record": record,
            "stamp_pending": rebaseline.default_stamp_pending_path()}


def _event(entries, name):
    return [e for e in entries if e.get("event") == name]


def _reconcile(entries) -> dict[str, Any]:
    return _event(entries, "rebaseline_reconcile")[0]


def _unexpected_alerts(sent) -> list[Any]:
    return [a for a in sent if a.title.endswith("unexpected_drift")]


# ---------------------------------------------------------------------------
# T008 — held: logged, no alert, record unstamped; control past the window
# ---------------------------------------------------------------------------


def test_held_tick_logs_held_sends_nothing_and_leaves_record_unstamped(world):
    w = world
    w["seed_token"]()
    rel = w["queue"]("0201-cutover")

    entries = w["run"](0, _Audit([CRON]))

    rec = _reconcile(entries)
    assert rec["outcome"] == "unexpected_held"
    assert rec["drifted"] == [CRON]
    assert rec["unexpected"] == [CRON]
    assert rec["episode_since_utc"] == _iso(0)
    assert w["sent"] == []
    assert "rebaseline" not in w["record"](rel)
    assert w["git"].stamp_commits() == []
    assert not w["stamp_pending"].exists()

    # Control (same fixture): the drift persists past the window -> exactly one
    # unexpected_drift alert, and the queued record is stamped with it.
    entries = w["run"](WINDOW + 60, _Audit([CRON]))
    assert _reconcile(entries)["outcome"] == "unexpected_drift"
    assert len(_unexpected_alerts(w["sent"])) == 1
    stamped = w["record"](rel)["rebaseline"]
    assert stamped["outcome"] == "unexpected_drift"
    assert stamped["unexpected"] == [CRON]
    assert "held_then_cleared" not in stamped
    assert len(w["git"].stamp_commits()) == 1


def test_persisting_drift_alerts_exactly_once_after_the_window(world):
    """Restores tick-path alert coverage (WP01 review): a drift that persists
    dispatches exactly one unexpected_drift alert, at the first tick at or
    after the window, and never again for the same set."""
    w = world
    w["seed_token"]()
    for at in (0, 360, 720):
        entries = w["run"](at, _Audit([CRON]))
        assert _reconcile(entries)["outcome"] == "unexpected_held"
    assert w["sent"] == []

    entries = w["run"](1080, _Audit([CRON]))
    assert _reconcile(entries)["outcome"] == "unexpected_drift"
    assert len(_unexpected_alerts(w["sent"])) == 1

    for at in (1440, 1800):
        w["run"](at, _Audit([CRON]))
    assert len(_unexpected_alerts(w["sent"])) == 1
    token = rebaseline.read_token()
    assert f"unexpected_drift:{CRON}" in token["alerts_emitted"]


# ---------------------------------------------------------------------------
# T010 — set-keyed dedupe
# ---------------------------------------------------------------------------


def test_a_different_set_on_the_same_token_alerts_once_more(world):
    w = world
    w["seed_token"]()
    w["run"](0, _Audit([CRON]))
    w["run"](WINDOW + 60, _Audit([CRON]))
    assert len(_unexpected_alerts(w["sent"])) == 1  # first set

    w["run"](WINDOW + 400, _Audit([DOCKER]))
    w["run"](WINDOW + 800, _Audit([DOCKER]))
    alerts = _unexpected_alerts(w["sent"])
    assert len(alerts) == 2
    assert DOCKER in alerts[1].details["detail"]
    token = rebaseline.read_token()
    assert {f"unexpected_drift:{CRON}", f"unexpected_drift:{DOCKER}"} <= set(token["alerts_emitted"])


def test_a_legacy_bare_marker_does_not_suppress_a_set_keyed_alert(world):
    w = world
    # A v1 token that already alerted with the bare key, now in an expired episode.
    w["seed_token"](alerts_emitted=["unexpected_drift"],
                    episode_since_utc=_iso(-WINDOW - 60), episode_unexpected=[CRON],
                    pinned_unexpected=[CRON])
    entries = w["run"](0, _Audit([CRON]))
    assert _reconcile(entries)["outcome"] == "unexpected_drift"
    assert len(_unexpected_alerts(w["sent"])) == 1

    # Control: the set key it wrote does suppress the repeat.
    w["run"](360, _Audit([CRON]))
    assert len(_unexpected_alerts(w["sent"])) == 1


def test_tick_never_writes_the_token_for_alert_dedupe(world, monkeypatch):
    """The dedupe write goes through the engine helper, not tick-side write_token."""
    w = world
    w["seed_token"](episode_since_utc=_iso(-WINDOW - 60), episode_unexpected=[CRON],
                    pinned_unexpected=[CRON])
    tick_writes: list[Any] = []
    real_write = rebaseline.write_token

    def _spy(token, token_path=None):
        import inspect
        caller = inspect.stack()[1]
        if pathlib.Path(caller.filename).name == "_tick.py":
            tick_writes.append(caller.function)
        return real_write(token, token_path)

    monkeypatch.setattr(rebaseline, "write_token", _spy)
    w["run"](0, _Audit([CRON]))
    assert len(_unexpected_alerts(w["sent"])) == 1  # control: an alert was persisted
    assert f"unexpected_drift:{CRON}" in rebaseline.read_token()["alerts_emitted"]
    assert tick_writes == []


# ---------------------------------------------------------------------------
# T009 — durable, idempotent stamping driven by the engine
# ---------------------------------------------------------------------------


def test_held_then_cleared_stamps_completed_with_provenance_and_advances_watermark(world):
    w = world
    w["seed_token"]()
    rel = w["queue"]("0202-cutover")
    w["run"](0, _Audit([CRON]))
    assert "rebaseline" not in w["record"](rel)

    # The unexpected drift clears; only the expected baseline drifts -> rebaseline.
    entries = w["run"](300, _Audit([EXPECTED]))
    assert _reconcile(entries)["outcome"] == "completed"
    stamped = w["record"](rel)["rebaseline"]
    assert stamped["outcome"] == "completed"
    assert stamped["held_then_cleared"] is True
    assert stamped["held_since_utc"] == _iso(0)
    assert w["sent"] == []

    # C4: the stamp commit SHA joined own_commit_shas before the watermark write.
    assert len(w["git"].stamp_commits()) == 1
    stamp_sha = _event(entries, "rebaseline_record_stamped")[0]["commit_sha"]
    wm = _event(entries, "rebaseline_watermark")[0]
    assert stamp_sha in wm["own_commits"]
    assert wm["observed_head_sha"] == stamp_sha
    assert rebaseline.read_observed_head() == stamp_sha
    assert not w["stamp_pending"].exists()


def test_expected_only_deploy_stamps_on_its_apply_tick_without_hold_extra(world):
    w = world
    w["seed_token"]()
    rel = w["queue"]("0203-expected")
    entries = w["run"](0, _Audit([EXPECTED]))
    assert _reconcile(entries)["outcome"] == "completed"
    stamped = w["record"](rel)["rebaseline"]
    assert stamped["outcome"] == "completed"
    assert "held_then_cleared" not in stamped and "held_since_utc" not in stamped
    assert len(w["git"].stamp_commits()) == 1


def test_failed_stamp_commit_keeps_targets_pending_and_next_tick_stamps(world):
    w = world
    w["seed_token"]()
    rel = w["queue"]("0204-retry")
    w["git"].commit_rc = 1
    w["run"](0, _Audit([EXPECTED]))
    # The commit failed: record restored, target still pending.
    assert "rebaseline" not in w["record"](rel)
    assert rebaseline.pending_stamp()["targets"] == [rel]
    assert w["git"].stamp_commits() == []

    # Control: the commit works next tick (token already gone -> not_required),
    # and the leftover target is stamped and acknowledged.
    w["git"].commit_rc = 0
    entries = w["run"](360, _Audit([]))
    assert _reconcile(entries)["outcome"] == "not_required"
    assert w["record"](rel)["rebaseline"]["outcome"] == "completed"
    assert len(w["git"].stamp_commits()) == 1
    assert rebaseline.pending_stamp() is None
    stamp_sha = _event(entries, "rebaseline_record_stamped")[0]["commit_sha"]
    assert rebaseline.read_observed_head() == stamp_sha


def test_crash_between_commit_and_ack_replays_without_a_new_commit(world, monkeypatch):
    w = world
    w["seed_token"]()
    rel = w["queue"]("0205-replay")
    real_ack = rebaseline.ack_stamp
    monkeypatch.setattr(rebaseline, "ack_stamp", lambda *a, **kw: None)  # "crash" before ack
    w["run"](0, _Audit([EXPECTED]))
    assert len(w["git"].stamp_commits()) == 1  # control: it did commit
    assert w["record"](rel)["rebaseline"]["outcome"] == "completed"
    assert rebaseline.pending_stamp() is not None

    monkeypatch.setattr(rebaseline, "ack_stamp", real_ack)
    entries = w["run"](360, _Audit([]))
    assert len(w["git"].stamp_commits()) == 1  # no new commit
    assert rebaseline.pending_stamp() is None
    assert _event(entries, "rebaseline_record_stamped") == []


def test_uncommitted_stamp_is_not_acked_without_a_commit(world, monkeypatch):
    """Review cycle 1: a stamp written to the working tree but never committed
    (commit AND restore both fail, e.g. a stale index.lock) must not be read
    as "already stamped" next tick; it rides the next stamp commit instead."""
    w = world
    git = w["git"]
    w["seed_token"]()
    rel = w["queue"]("0299-probe")
    state = {"broken": True}

    def _g(args, cwd):
        if state["broken"] and args[0] in ("commit", "checkout"):
            return _Proc(128, stderr="index.lock exists")
        return git(args, cwd)

    monkeypatch.setattr(tick, "_git", _g)
    w["run"](0, _Audit([EXPECTED]))
    assert rebaseline.pending_stamp()["targets"] == [rel]
    # The working tree carries the stamp; HEAD does not.
    assert w["record"](rel)["rebaseline"]["outcome"] == "completed"
    assert "rebaseline" not in yaml.safe_load(git.head[rel])

    state["broken"] = False
    entries = w["run"](360, _Audit([]))
    assert yaml.safe_load(git.head[rel])["rebaseline"]["outcome"] == "completed"
    assert len(git.stamp_commits()) == 1
    assert rebaseline.pending_stamp() is None
    assert _event(entries, "rebaseline_record_stamped")[0]["applied_records"] == [rel]


def test_committed_equal_stamp_still_acks_without_a_new_commit(world, monkeypatch):
    """Same-fixture control for the test above: when the equal block IS
    committed (clean against HEAD), replay acks it with no new commit."""
    w = world
    git = w["git"]
    w["seed_token"]()
    rel = w["queue"]("0298-control")
    real_ack = rebaseline.ack_stamp
    monkeypatch.setattr(rebaseline, "ack_stamp", lambda *a, **kw: None)
    w["run"](0, _Audit([EXPECTED]))
    assert len(git.stamp_commits()) == 1
    assert yaml.safe_load(git.head[rel])["rebaseline"] == w["record"](rel)["rebaseline"]

    monkeypatch.setattr(rebaseline, "ack_stamp", real_ack)
    entries = w["run"](360, _Audit([]))
    assert len(git.stamp_commits()) == 1
    assert rebaseline.pending_stamp() is None
    assert _event(entries, "rebaseline_record_stamped") == []
    assert ["status", "--porcelain", "--", rel] in git.calls


def test_partial_stamp_failure_acks_only_the_stamped_record(world, monkeypatch):
    w = world
    w["seed_token"]()
    good = w["queue"]("0206-good")
    bad = w["queue"]("0207-bad")
    real_stamp = _applied_lib.stamp_rebaseline

    def _stamp(path, annotation, schema_path=None):
        if str(path).endswith("0207-bad.yaml"):
            return LibResult(ok=False, summary="disk full", details={})
        return real_stamp(path, annotation, schema_path)

    monkeypatch.setattr(_applied_lib, "stamp_rebaseline", _stamp)
    w["run"](0, _Audit([EXPECTED]))
    assert w["record"](good)["rebaseline"]["outcome"] == "completed"
    assert "rebaseline" not in w["record"](bad)
    assert rebaseline.pending_stamp()["targets"] == [bad]

    # Control: once the failure clears, the remaining record is stamped.
    monkeypatch.setattr(_applied_lib, "stamp_rebaseline", real_stamp)
    w["run"](360, _Audit([]))
    assert w["record"](bad)["rebaseline"]["outcome"] == "completed"
    assert rebaseline.pending_stamp() is None


def test_leftover_stamp_is_retried_at_tick_start_before_the_queue(world, monkeypatch):
    """A stamp-pending file left by an earlier tick is retried before the queue
    loop runs, so a later crash in the rebaseline block cannot starve it."""
    w = world
    w["seed_token"]()
    rel = w["queue"]("0208-early")
    w["git"].commit_rc = 1
    w["run"](0, _Audit([EXPECTED]))
    assert rebaseline.pending_stamp()["targets"] == [rel]
    w["git"].commit_rc = 0

    def _boom(**kw):
        raise RuntimeError("reconcile exploded")

    monkeypatch.setattr(rebaseline, "reconcile", _boom)
    log_dir = w["repo"].parent / "logs"
    for f in log_dir.glob("*.jsonl"):
        f.unlink()
    assert tick.run_tick(repo_root=w["repo"], log_dir=log_dir) == 0
    entries = [json.loads(ln) for f in log_dir.glob("*.jsonl")
               for ln in f.read_text().splitlines() if ln.strip()]
    assert w["record"](rel)["rebaseline"]["outcome"] == "completed"
    assert rebaseline.pending_stamp() is None
    names = [e.get("event") for e in entries]
    assert names.index("rebaseline_record_stamped") < names.index("queue_scanned")


# ---------------------------------------------------------------------------
# Post-merge fix round (#1164)
# ---------------------------------------------------------------------------


def _fail_advance(monkeypatch):
    monkeypatch.setattr(
        tick, "advance_checkout",
        lambda repo_root, **kw: tick.AdvanceResult(
            ok=False, advanced=False, pre_head=PRE, post_head=PRE, origin_head=POST,
            behind=1, ahead=0, diverged=False, reason="fetch_failed", stderr="net down",
        ),
    )


def _lock_unavailable(monkeypatch):
    import contextlib

    @contextlib.contextmanager
    def _busy():
        raise tick.LockUnavailable("held by agent-prompt-sync")
        yield  # pragma: no cover

    monkeypatch.setattr(tick, "deploylock", _busy)


@pytest.mark.parametrize("skip", [_fail_advance, _lock_unavailable])
def test_f4_skipped_ticks_past_the_window_alert_exactly_once(world, monkeypatch, skip):
    """F4: a hold followed by skipped ticks (advance failure / lock busy) must
    still alert once the window has passed, exactly once."""
    w = world
    w["seed_token"]()
    entries = w["run"](0, _Audit([CRON]))
    assert _reconcile(entries)["outcome"] == "unexpected_held"
    skip(monkeypatch)

    # Control: skipped ticks inside the window send nothing.
    for at in (360, WINDOW - 60):
        w["run"](at, _Audit([CRON]))
    assert w["sent"] == []

    for at in (WINDOW, WINDOW + 360, WINDOW + 720):
        entries = w["run"](at, _Audit([CRON]))
    alerts = _unexpected_alerts(w["sent"])
    assert len(alerts) == 1
    assert CRON in alerts[0].details["detail"]
    assert f"unexpected_drift:{CRON}" in rebaseline.read_token()["alerts_emitted"]


def test_f4_skipped_tick_after_an_alert_does_not_repeat_it(world, monkeypatch):
    """The reconcile path already alerted the set: a later skipped tick is silent."""
    w = world
    w["seed_token"]()
    w["run"](0, _Audit([CRON]))
    w["run"](WINDOW + 60, _Audit([CRON]))
    assert len(_unexpected_alerts(w["sent"])) == 1
    _fail_advance(monkeypatch)
    w["run"](WINDOW + 400, _Audit([CRON]))
    assert len(_unexpected_alerts(w["sent"])) == 1


def test_f5_alert_is_dispatched_before_the_stamp_commit_and_push(world, monkeypatch):
    """F5: a hanging stamp push must not delay the unexpected_drift alert."""
    w = world
    git = w["git"]
    w["seed_token"]()
    w["queue"]("0301-order")
    w["run"](0, _Audit([CRON]))
    order: list[str] = []

    def _g(args, cwd):
        if args and args[0] in ("commit", "push"):
            order.append(args[0])
        return git(args, cwd)

    real_emit = notify.emit

    def _emit(alert):
        order.append("emit")
        return real_emit(alert)

    monkeypatch.setattr(tick, "_git", _g)
    monkeypatch.setattr(notify, "emit", _emit)
    w["run"](WINDOW + 60, _Audit([CRON]))
    # Control: both happened on this tick.
    assert len(_unexpected_alerts(w["sent"])) == 1
    assert len(git.stamp_commits()) == 1
    assert order.index("emit") < order.index("commit") < order.index("push")


def test_f8_equal_but_dirty_record_is_reset_before_the_stamp_commit(world, monkeypatch):
    """F8: an equal-but-uncommitted record that ALSO carries an unrelated
    working-tree edit is reset to HEAD and re-stamped, so the edit cannot ride
    the stamp commit (control: the stamp itself still lands)."""
    w = world
    git = w["git"]
    w["seed_token"]()
    rel = w["queue"]("0297-dirty")
    state = {"broken": True}

    def _g(args, cwd):
        if state["broken"] and args[0] in ("commit", "checkout"):
            return _Proc(128, stderr="index.lock exists")
        return git(args, cwd)

    monkeypatch.setattr(tick, "_git", _g)
    w["run"](0, _Audit([EXPECTED]))
    assert rebaseline.pending_stamp()["targets"] == [rel]
    # An unrelated edit lands on the dirty record.
    doc = w["record"](rel)
    doc["entrypoint"] = "scripts/deploy/tampered.sh"
    (w["repo"] / rel).write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")

    state["broken"] = False
    w["run"](360, _Audit([]))
    committed = yaml.safe_load(git.head[rel])
    assert committed["rebaseline"]["outcome"] == "completed"
    assert committed["entrypoint"] == "scripts/deploy/noop.sh"
    assert rebaseline.pending_stamp() is None


_ED = _load_module("felix_deployer_expected_drift_tick_test", FELIX_DEPLOYER_DIR / "expected_drift.py")
_CRON_ALERT = [f"[ALERT] {CRON} changed since baseline: 1c1", "< a", "> b"]


def _audit_push(monkeypatch, at: float) -> list[str]:
    """What audit.sh would PUSH for a cron drift record at clock time *at*."""
    monkeypatch.setenv("EXPECTED_DRIFT_TOKEN_PATH", str(rebaseline.DEFAULT_TOKEN_PATH))
    return _ED.push_lines(_CRON_ALERT, now=T0 + _dt.timedelta(seconds=at))


@pytest.mark.parametrize("persist", [False, True])
def test_f1b_activate_sequence_pages_nobody_unless_drift_persists(world, monkeypatch, persist):
    """ACTIVATE shape: the apply tick's fresh token sees an unexpected cron
    drift -> the audit push is withheld (before AND after the episode opens);
    next tick it has cleared -> no page at all.  Control (persist=True): past
    the window the audit pushes and felix-deployer alerts once."""
    w = world
    w["seed_token"](pending_since_utc=_iso(-10))  # created by this apply tick
    w["queue"]("0401-activate")
    assert _audit_push(monkeypatch, 0) == []        # first audit: no episode yet
    entries = w["run"](0, _Audit([CRON]))
    assert _reconcile(entries)["outcome"] == "unexpected_held"
    assert _audit_push(monkeypatch, 300) == []      # held inside the window
    if not persist:
        entries = w["run"](300, _Audit([EXPECTED]))
        assert _reconcile(entries)["outcome"] == "completed"
        assert w["sent"] == []
        assert not rebaseline.DEFAULT_TOKEN_PATH.exists()
        return
    assert _audit_push(monkeypatch, WINDOW + 60) == _CRON_ALERT
    w["run"](WINDOW + 60, _Audit([CRON]))
    assert len(_unexpected_alerts(w["sent"])) == 1
