"""Tests for the office2 /data boot check (#1196, WP01).

Contract: kitty-specs/data-mount-guard-01M99713/contracts/boot-check.md.
Everything time-, mount-, boot- and bus-related is injected, so no test sleeps,
probes a real mount, or reaches ntfy.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts.common.alert_bus.model import Alert, AlertResult, Severity
from scripts.office2 import data_mount_check as dmc

REPO_ROOT = Path(__file__).resolve().parents[2]
OFFICE2 = REPO_ROOT / "scripts" / "office2"
FIXED_NOW = datetime(2026, 12, 7, 12, 0, 0, tzinfo=UTC)
BOOT = "11111111-2222-3333-4444-555555555555"


# --------------------------------------------------------------------- fakes


class FakeClock:
    """Monotonic clock whose sleep advances time instead of blocking."""

    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


class ScriptedEmitter:
    """Returns scripted results; records each call and its start time."""

    def __init__(
        self,
        results: list[AlertResult],
        clock: FakeClock | None = None,
        cost_s: float = 0.0,
        repeat_last: bool = True,
    ) -> None:
        self.results = list(results)
        self.clock = clock
        self.cost_s = cost_s
        self.repeat_last = repeat_last
        self.calls: list[Alert] = []
        self.start_times: list[float] = []

    def __call__(self, alert: Alert) -> AlertResult:
        self.calls.append(alert)
        if self.clock is not None:
            self.start_times.append(self.clock.t)
            self.clock.t += self.cost_s
        if len(self.results) > 1 or not self.repeat_last:
            return self.results.pop(0)
        return self.results[0]


OK = AlertResult(ok=True, reason=None, topic_configured=True)
FAIL = AlertResult(ok=False, reason="CURL_CONNECT", topic_configured=True)
NO_TOPIC = AlertResult(ok=False, reason="NTFY_MISSING_TOPIC", topic_configured=False)


@pytest.fixture
def env(tmp_path: Path) -> dict:
    mountpoint = tmp_path / "data"
    mountpoint.mkdir()
    state = tmp_path / "state"
    return {
        "mountpoint": mountpoint,
        "status_path": state / "last.json",
    }


def _run(env: dict, *, mounted, emit, clock: FakeClock | None = None, **kw):
    clock = clock or FakeClock()
    if callable(mounted):
        is_mount = mounted
    else:
        is_mount = lambda _p: mounted
    return dmc.run_check(
        mountpoint=env["mountpoint"],
        status_path=env["status_path"],
        is_mount=is_mount,
        mount_source=lambda _p: "/dev/sdb1",
        boot_id=kw.pop("boot_id", lambda: BOOT),
        now=lambda: FIXED_NOW,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
        emit=emit,
        **kw,
    )


def _status(**overrides) -> dmc.BootCheckStatus:
    base = dmc.BootCheckStatus(
        boot_id=BOOT,
        checked_at_utc="2026-12-07T11:00:00Z",
        mounted=True,
        source="/dev/sdb1",
        alerted=False,
        attempts=0,
        last_reason=None,
        recovered=False,
        decided=True,
    )
    return replace(base, **overrides)


# ------------------------------------------------------------- T001: record


def test_status_round_trips_through_json() -> None:
    status = _status(mounted=False, source=None, attempts=3, last_reason="CURL_HTTP")
    again = dmc.BootCheckStatus.from_json(status.to_json())
    assert again == status
    assert json.loads(status.to_json())["schema_version"] == 1


def test_status_has_exactly_the_data_model_fields() -> None:
    assert set(json.loads(_status().to_json())) == {
        "schema_version",
        "boot_id",
        "checked_at_utc",
        "mounted",
        "source",
        "alerted",
        "attempts",
        "last_reason",
        "recovered",
        "decided",
    }


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[]",
        '{"schema_version": 1}',
        json.dumps({**json.loads(_status().to_json()), "schema_version": 99}),
        json.dumps({**json.loads(_status().to_json()), "decided": "yes"}),
    ],
)
def test_malformed_or_unknown_record_reads_as_no_record(
    tmp_path: Path, text: str, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "last.json"
    path.write_text(text)
    assert dmc.read_status(path) is None
    assert "ignoring status file" in capsys.readouterr().err


def test_missing_record_reads_as_no_record(tmp_path: Path) -> None:
    assert dmc.read_status(tmp_path / "absent.json") is None


def test_read_boot_id_strips_whitespace(tmp_path: Path) -> None:
    p = tmp_path / "boot_id"
    p.write_text(BOOT + "\n")
    assert dmc.read_boot_id(p) == BOOT


def test_write_status_creates_private_parent_and_writes_atomically(tmp_path: Path) -> None:
    path = tmp_path / "a" / "b" / "last.json"
    dmc.write_status(path, _status(), mountpoint=tmp_path / "data")
    assert dmc.read_status(path) == _status()
    assert (path.parent.stat().st_mode & 0o777) == 0o700
    assert [p.name for p in path.parent.iterdir()] == ["last.json"]


def test_write_status_refuses_a_path_under_the_mountpoint(tmp_path: Path) -> None:
    mp = tmp_path / "data"
    mp.mkdir()
    target = mp / "state" / "last.json"
    with pytest.raises(dmc.StatusPathError):
        dmc.write_status(target, _status(), mountpoint=mp)
    assert not (mp / "state").exists()


def test_write_status_refuses_a_symlinked_route_under_the_mountpoint(tmp_path: Path) -> None:
    mp = tmp_path / "data"
    mp.mkdir()
    link = tmp_path / "sneaky"
    link.symlink_to(mp)
    with pytest.raises(dmc.StatusPathError):
        dmc.write_status(link / "last.json", _status(), mountpoint=mp)


def test_write_status_cleans_temp_file_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "st" / "last.json"

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(dmc.os, "replace", boom)
    with pytest.raises(OSError):
        dmc.write_status(path, _status(), mountpoint=tmp_path / "data")
    assert list(path.parent.iterdir()) == []


def test_default_status_path_follows_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    assert dmc.default_status_path() == (
        tmp_path / ".local/state/felix/data-mount-check/last.json"
    )


# ----------------------------------------------------- T002: decision/retry


def test_mounted_records_decision_and_never_emits(env: dict) -> None:
    emitter = ScriptedEmitter([OK])
    status, code = _run(env, mounted=True, emit=emitter)
    assert code == 0
    assert emitter.calls == []
    assert status.mounted and status.decided
    assert status.attempts == 0 and not status.alerted and not status.recovered
    assert status.source == "/dev/sdb1"
    assert dmc.read_status(env["status_path"]) == status


def test_not_mounted_first_emit_ok_sends_exactly_one_alert(env: dict) -> None:
    emitter = ScriptedEmitter([OK])
    status, code = _run(env, mounted=False, emit=emitter)
    assert code == 0
    assert len(emitter.calls) == 1
    assert status.alerted and status.decided and status.attempts == 1
    assert not status.mounted
    assert dmc.read_status(env["status_path"]) == status


def test_three_failures_then_success_makes_four_attempts(env: dict) -> None:
    emitter = ScriptedEmitter([FAIL, FAIL, FAIL, OK])
    status, code = _run(env, mounted=False, emit=emitter)
    assert code == 0
    assert len(emitter.calls) == 4
    assert status.attempts == 4 and status.alerted and status.decided
    assert status.last_reason is None


def test_every_attempt_writes_an_undecided_status(env: dict) -> None:
    seen: list[dmc.BootCheckStatus | None] = []

    def emitter(alert: Alert) -> AlertResult:
        seen.append(dmc.read_status(env["status_path"]))
        return FAIL if len(seen) < 3 else OK

    _run(env, mounted=False, emit=emitter)
    assert seen[0] is None
    assert seen[1] is not None and seen[1].attempts == 1 and not seen[1].decided
    assert seen[2] is not None and seen[2].attempts == 2 and not seen[2].decided


def test_always_failing_is_bounded_by_the_deadline(env: dict) -> None:
    clock = FakeClock()
    emitter = ScriptedEmitter([FAIL], clock=clock)
    status, code = _run(env, mounted=False, emit=emitter, clock=clock)
    assert code == 1
    assert status.decided and not status.alerted
    assert status.last_reason == "CURL_CONNECT"
    # Attempts at t = 0, 45, 90, ... ; the last start leaves room for a 15 s attempt.
    assert emitter.start_times == [45.0 * i for i in range(11)]
    assert max(emitter.start_times) <= 480 - 15
    assert status.attempts == 11
    assert dmc.read_status(env["status_path"]) == status


def test_slow_failures_then_late_success_stay_inside_the_budget(env: dict) -> None:
    clock = FakeClock()
    # Seven 15 s failures, then a success that also takes 15 s.
    emitter = ScriptedEmitter([FAIL] * 7 + [OK], clock=clock, cost_s=15.0)
    status, code = _run(env, mounted=False, emit=emitter, clock=clock)
    assert code == 0 and status.alerted and status.attempts == 8
    assert clock.t <= 480 + 15
    # NFR-001: 60 s timer offset + worst-case run < 10 min.
    assert 60 + clock.t < 600


def test_slow_failures_forever_finish_inside_the_budget(env: dict) -> None:
    clock = FakeClock()
    emitter = ScriptedEmitter([FAIL], clock=clock, cost_s=15.0)
    status, code = _run(env, mounted=False, emit=emitter, clock=clock)
    assert code == 1 and status.decided
    assert all(t <= 480 - 15 for t in emitter.start_times)
    assert clock.t <= 480 + 15 and 60 + clock.t < 600


def test_remount_between_attempts_stops_with_recovered(env: dict) -> None:
    probes = iter([False, False, True])
    emitter = ScriptedEmitter([FAIL])
    status, code = _run(env, mounted=lambda _p: next(probes), emit=emitter)
    assert code == 0
    assert len(emitter.calls) == 2  # attempt 1, recheck False, attempt 2, recheck True
    assert status.mounted and status.recovered and status.decided
    assert not status.alerted
    assert dmc.read_status(env["status_path"]) == status


@pytest.mark.parametrize(
    "prior",
    [
        _status(),  # mounted
        _status(mounted=False, source=None, alerted=True, attempts=1),  # alerted
        _status(recovered=True, attempts=2),  # recovered
        _status(mounted=False, source=None, attempts=11, last_reason="CURL_HTTP"),  # exhausted
    ],
)
def test_second_run_in_the_same_boot_never_probes_or_emits(env: dict, prior) -> None:
    dmc.write_status(env["status_path"], prior, mountpoint=env["mountpoint"])

    def probe(_p):
        raise AssertionError("must not probe a decided boot")

    emitter = ScriptedEmitter([OK])
    status, code = _run(env, mounted=probe, emit=emitter)
    assert code == 0 and emitter.calls == [] and status == prior


def test_undecided_record_in_the_same_boot_runs_again(env: dict) -> None:
    prior = _status(mounted=False, source=None, attempts=2, decided=False)
    dmc.write_status(env["status_path"], prior, mountpoint=env["mountpoint"])
    emitter = ScriptedEmitter([OK])
    status, code = _run(env, mounted=False, emit=emitter)
    assert code == 0 and len(emitter.calls) == 1 and status.alerted


def test_a_new_boot_id_runs_again(env: dict) -> None:
    prior = _status(mounted=False, source=None, alerted=True, attempts=1, boot_id="old-boot")
    dmc.write_status(env["status_path"], prior, mountpoint=env["mountpoint"])
    emitter = ScriptedEmitter([OK])
    status, _code = _run(env, mounted=False, emit=emitter)
    assert len(emitter.calls) == 1 and status.boot_id == BOOT and status.alerted


def test_ignore_boot_record_runs_despite_a_decided_record(env: dict) -> None:
    dmc.write_status(
        env["status_path"],
        _status(mounted=False, source=None, alerted=True, attempts=1),
        mountpoint=env["mountpoint"],
    )
    emitter = ScriptedEmitter([OK])
    _status_out, code = _run(env, mounted=False, emit=emitter, ignore_boot_record=True)
    assert code == 0 and len(emitter.calls) == 1


@pytest.mark.parametrize("mounted", [True, False])
def test_dry_run_never_emits_and_never_writes(env: dict, mounted: bool) -> None:
    emitter = ScriptedEmitter([OK])
    status, code = _run(env, mounted=mounted, emit=emitter, dry_run=True)
    assert code == 0
    assert emitter.calls == []
    assert not env["status_path"].exists()
    assert status.mounted is mounted and status.attempts == 0


def test_run_check_refuses_status_path_under_mountpoint_before_emitting(env: dict) -> None:
    emitter = ScriptedEmitter([OK])
    env = {**env, "status_path": env["mountpoint"] / "last.json"}
    with pytest.raises(dmc.StatusPathError):
        _run(env, mounted=False, emit=emitter)
    assert emitter.calls == []


def test_status_write_failure_does_not_stop_the_alert(
    env: dict, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(*_a, **_k):
        raise OSError("read-only home")

    monkeypatch.setattr(dmc.os, "replace", boom)
    emitter = ScriptedEmitter([FAIL, OK])
    status, code = _run(env, mounted=False, emit=emitter)
    assert code == 0 and status.alerted and len(emitter.calls) == 2
    assert "could not write status" in capsys.readouterr().err


# ------------------------------------------------------------ T003: alert


def test_alert_fields_are_exactly_the_data_model() -> None:
    alert = dmc.build_alert(boot_id=BOOT, checked_at_utc="2026-12-07T12:00:00Z")
    assert alert.source == "office2/data-mount-check"
    assert alert.severity is Severity.CRITICAL
    assert alert.title == "office2: /data not mounted after boot"
    assert "held" in alert.description
    assert "disk check log" in alert.description
    assert alert.details == {"boot_id": BOOT, "checked_at_utc": "2026-12-07T12:00:00Z"}
    action = alert.action or ""
    report = action.index("python3 -m scripts.office2.data_mount_check --report")
    journal = action.index("sudo journalctl -b -u 'systemd-fsck@*'")
    runbook = action.index("docs/runbooks/office2-os-maintenance.md")
    assert report < journal < runbook
    assert "~/kg-automation" in action


def test_run_check_emits_the_built_alert(env: dict) -> None:
    emitter = ScriptedEmitter([OK])
    _run(env, mounted=False, emit=emitter)
    sent = emitter.calls[0]
    assert sent.severity is Severity.CRITICAL
    assert sent.details == {"boot_id": BOOT, "checked_at_utc": "2026-12-07T12:00:00Z"}


def test_safe_emit_turns_any_exception_into_a_failed_result() -> None:
    def explode(_alert: Alert) -> AlertResult:
        raise RuntimeError("bus broke")

    alert = dmc.build_alert(boot_id=BOOT, checked_at_utc="x")
    result = dmc.safe_emit(alert, explode)
    assert result.ok is False and result.reason == "EMIT_EXCEPTION:RuntimeError"


def test_raising_emitter_counts_as_a_failed_attempt_and_never_crashes(env: dict) -> None:
    calls: list[int] = []

    def explode(_alert: Alert) -> AlertResult:
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("boom")
        return OK

    status, code = _run(env, mounted=False, emit=explode)
    assert code == 0 and status.attempts == 2 and status.alerted


def test_missing_topic_retries_until_the_deadline_and_keeps_the_reason(env: dict) -> None:
    clock = FakeClock()
    emitter = ScriptedEmitter([NO_TOPIC], clock=clock)
    status, code = _run(env, mounted=False, emit=emitter, clock=clock)
    assert code == 1
    assert len(emitter.calls) > 1
    assert status.last_reason == "NTFY_MISSING_TOPIC" and status.decided
    assert dmc.read_status(env["status_path"]).last_reason == "NTFY_MISSING_TOPIC"


def test_real_bus_without_topic_or_writable_ledger_does_not_raise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R5: under the guard the ledger dir is unwritable; emit must still return."""
    monkeypatch.delenv("FELIX_ALERT_NTFY_TOPIC", raising=False)
    blocked = tmp_path / "blocked"
    blocked.mkdir(mode=0o500)
    monkeypatch.setenv("FELIX_ALERT_LEDGER_DIR", str(blocked / "ledger"))
    alert = dmc.build_alert(boot_id=BOOT, checked_at_utc="x")
    result = dmc.safe_emit(alert)
    assert result.ok is False and result.reason == "NTFY_MISSING_TOPIC"


def _files_under(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file())


@pytest.mark.parametrize("operator_ledger", ["unset", "under-mountpoint"])
def test_real_bus_ledger_never_lands_under_an_unmounted_mountpoint(
    env: dict, monkeypatch: pytest.MonkeyPatch, operator_ledger: str
) -> None:
    """Codex post-merge finding: the bus ledger must not write under the mountpoint.

    Real ``alert_bus.emit`` (no topic -> NTFY_MISSING_TOPIC) against a writable,
    not-mounted fake mountpoint. The ledger is routed beside the status file.
    """
    monkeypatch.delenv("FELIX_ALERT_NTFY_TOPIC", raising=False)
    mountpoint: Path = env["mountpoint"]
    if operator_ledger == "unset":
        monkeypatch.delenv("FELIX_ALERT_LEDGER_DIR", raising=False)
        before = None
    else:
        before = str(mountpoint / "services" / "alert-bus" / "ledger")
        monkeypatch.setenv("FELIX_ALERT_LEDGER_DIR", before)

    status, code = _run(env, mounted=False, emit=None, deadline_s=60.0)

    assert code == 1 and status.last_reason == "NTFY_MISSING_TOPIC"
    assert list(mountpoint.rglob("*")) == []
    ledger = env["status_path"].parent / dmc.LEDGER_SUBDIR
    written = _files_under(ledger)
    assert written and all(p.suffix == ".jsonl" for p in written)
    assert os.environ.get("FELIX_ALERT_LEDGER_DIR") == before


def test_real_bus_respects_an_operator_ledger_outside_the_mountpoint(
    env: dict, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("FELIX_ALERT_NTFY_TOPIC", raising=False)
    operator = tmp_path / "operator-ledger"
    monkeypatch.setenv("FELIX_ALERT_LEDGER_DIR", str(operator))

    _run(env, mounted=False, emit=None, deadline_s=60.0)

    assert _files_under(operator)
    assert not (env["status_path"].parent / dmc.LEDGER_SUBDIR).exists()
    assert list(env["mountpoint"].rglob("*")) == []
    assert os.environ["FELIX_ALERT_LEDGER_DIR"] == str(operator)


def test_delivery_attempt_bound_is_within_the_attempt_timeout() -> None:
    """T002 step 5: the bus's own subprocess bound is the per-attempt bound."""
    from scripts.common.alert_bus import delivery

    assert delivery._SUBPROCESS_TIMEOUT <= dmc.DEFAULT_ATTEMPT_TIMEOUT_S
    assert delivery._CURL_MAX_TIME <= delivery._SUBPROCESS_TIMEOUT


# ----------------------------------------------------------- T004: report


def _policy(tmp_path: Path) -> Path:
    p = tmp_path / "policy.json"
    p.write_text(
        json.dumps(
            {
                "hold": ["felix-canary", "felix-deployer"],
                "stand_down": ["felix-canary-onfailure"],
                "exempt": ["felix-data-mount-check"],
                "dropins": {"openclaw-gateway": "scripts/office2/x.conf"},
                "not_user_units": [],
            }
        )
    )
    return p


class FakeRunner:
    def __init__(self, docker_props: str, rc: int = 0) -> None:
        self.docker_props = docker_props
        self.rc = rc
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str]) -> tuple[int, str, str]:
        self.calls.append(argv)
        if "--user" in argv:
            unit = argv[argv.index("show") + 1]
            return (
                0,
                (
                    "ActiveState=failed\nSubState=failed\nResult=exit-code\n"
                    f"ExecMainStatus=1\nNRestarts=0\nId={unit}.service\n"
                ),
                "",
            )
        return self.rc, self.docker_props, "" if self.rc == 0 else "no bus"


GUARDED = (
    "ActiveState=inactive\nSubState=dead\nResult=success\n"
    "BindsTo=data.mount\nRequiresMountsFor=/data /var/lib/docker\n"
)
UNGUARDED = "ActiveState=active\nSubState=running\nResult=success\nBindsTo=\nRequiresMountsFor=\n"


def _report(env: dict, tmp_path: Path, runner: FakeRunner, *, mounted=False, policy=None):
    # The report only reads; the real /data path keeps the docker guard check honest.
    return dmc.build_report(
        mountpoint=Path("/data"),
        status_path=env["status_path"],
        policy_path=policy if policy is not None else _policy(tmp_path),
        run=runner,
        is_mount=lambda _p: mounted,
        mount_source=lambda _p: "/dev/sdb1" if mounted else None,
    )


def test_report_lists_every_held_unit_including_dropins(env: dict, tmp_path: Path) -> None:
    runner = FakeRunner(GUARDED)
    report = _report(env, tmp_path, runner)
    assert report["mountpoint"] == "/data"
    assert report["mounted"] is False and report["source"] is None
    names = [h["unit"] for h in report["held"]]
    assert names == ["felix-canary", "felix-deployer", "openclaw-gateway"]
    for held in report["held"]:
        assert held["held_by_data"] is True
        assert held["ActiveState"] == "failed" and held["NRestarts"] == "0"
    user_calls = [c for c in runner.calls if "--user" in c]
    assert len(user_calls) == 3
    for c in user_calls:
        assert c[:3] == ["systemctl", "--user", "show"]
        for prop in ("ActiveState", "SubState", "Result", "ExecMainStatus", "NRestarts"):
            assert prop in c
    assert report["status_file"] is None
    assert "NOT mounted" in report["summary"]
    assert "3 claude services" in report["summary"]
    assert "docs/runbooks/office2-os-maintenance.md" in report["summary"]


def test_report_docker_guarded_flag_true(env: dict, tmp_path: Path) -> None:
    report = _report(env, tmp_path, FakeRunner(GUARDED))
    assert report["docker"]["guarded"] is True
    assert report["docker"]["ActiveState"] == "inactive"


@pytest.mark.parametrize(
    "props",
    [
        UNGUARDED,
        "ActiveState=active\nBindsTo=data.mount\nRequiresMountsFor=\n",
        "ActiveState=active\nBindsTo=\nRequiresMountsFor=/data\n",
    ],
)
def test_report_docker_guarded_flag(env: dict, tmp_path: Path, props: str) -> None:
    expected = "data.mount" in props or "=/data" in props
    report = _report(env, tmp_path, FakeRunner(props))
    assert report["docker"]["guarded"] is expected


def test_report_docker_unguarded_is_called_out(env: dict, tmp_path: Path) -> None:
    report = _report(env, tmp_path, FakeRunner(UNGUARDED))
    assert report["docker"]["guarded"] is False
    assert "docker is NOT guarded" in report["summary"]


def test_report_docker_unavailable_is_not_reported_as_unguarded(env: dict, tmp_path: Path) -> None:
    report = _report(env, tmp_path, FakeRunner("", rc=1))
    assert report["docker"]["guarded"] is None
    assert "unavailable" in report["docker"]["error"]


@pytest.mark.parametrize("content", [None, "not json", "[]", '{"hold": "x"}'])
def test_report_degrades_when_policy_missing_or_malformed(
    env: dict, tmp_path: Path, content: str | None
) -> None:
    policy = tmp_path / "p.json"
    if content is not None:
        policy.write_text(content)
    report = _report(env, tmp_path, FakeRunner(GUARDED), policy=policy)
    assert report["policy"].startswith("unavailable: ")
    assert report["held"] == []
    assert report["mounted"] is False and report["docker"]["guarded"] is True
    assert "policy unavailable" in report["summary"]


def test_report_includes_the_status_file(env: dict, tmp_path: Path) -> None:
    dmc.write_status(env["status_path"], _status(), mountpoint=env["mountpoint"])
    report = _report(env, tmp_path, FakeRunner(GUARDED), mounted=True)
    assert report["status_file"] == json.loads(_status().to_json())
    assert "is mounted" in report["summary"]


def test_report_cli_never_emits_and_never_writes(
    env: dict, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def never(_alert: Alert) -> AlertResult:
        raise AssertionError("--report must not emit")

    code = dmc.main(
        [
            "--report",
            "--mountpoint",
            str(env["mountpoint"]),
            "--status-file",
            str(env["status_path"]),
            "--policy",
            str(_policy(tmp_path)),
        ],
        emit=never,
        run=FakeRunner(GUARDED),
        is_mount=lambda _p: False,
    )
    assert code == 0
    assert not env["status_path"].exists()
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and json.loads(out[0])["mounted"] is False


def test_parse_show_handles_values_with_equals_and_blank_lines() -> None:
    assert dmc.parse_show("A=1\n\nB=x=y\nC=\n") == {"A": "1", "B": "x=y", "C": ""}


def test_default_policy_path_sits_next_to_the_module() -> None:
    assert dmc.DEFAULT_POLICY_PATH == OFFICE2 / "data_mount_policy.json"


# --------------------------------------------------------------- CLI/main


def test_main_check_prints_one_json_line_and_returns_exit_code(
    env: dict, capsys: pytest.CaptureFixture[str]
) -> None:
    code = dmc.main(
        ["--mountpoint", str(env["mountpoint"]), "--status-file", str(env["status_path"])],
        emit=ScriptedEmitter([OK]),
        is_mount=lambda _p: False,
        boot_id=lambda: BOOT,
    )
    assert code == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and json.loads(out[0])["alerted"] is True


def test_main_reports_a_refused_status_path_and_exits_2(
    env: dict, capsys: pytest.CaptureFixture[str]
) -> None:
    code = dmc.main(
        [
            "--mountpoint",
            str(env["mountpoint"]),
            "--status-file",
            str(env["mountpoint"] / "s.json"),
        ],
        emit=ScriptedEmitter([OK]),
        is_mount=lambda _p: False,
        boot_id=lambda: BOOT,
    )
    assert code == 2
    assert "refusing" in capsys.readouterr().err


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("FELIX_ALERT_")}
    env.pop("PYTHONPATH", None)
    return subprocess.run(
        [sys.executable, "-m", "scripts.office2.data_mount_check", *args],
        check=False,
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_cli_dry_run_prints_one_json_line_and_writes_nothing(tmp_path: Path) -> None:
    mp = tmp_path / "data"
    mp.mkdir()
    status_file = tmp_path / "s.json"
    proc = _cli("--dry-run", "--mountpoint", str(mp), "--status-file", str(status_file))
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["mounted"] is False and record["dry_run"] is True
    assert record["would_alert"] is True
    assert not status_file.exists()


def test_cli_help_resolves_the_module() -> None:
    proc = _cli("--help")
    assert proc.returncode == 0
    assert "--report" in proc.stdout and "--ignore-boot-record" in proc.stdout


# ------------------------------------------------------- T005: unit files


def _parse_unit(path: Path) -> dict[str, list[tuple[str, str]]]:
    sections: dict[str, list[tuple[str, str]]] = {}
    current = None
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1]
            sections.setdefault(current, [])
            continue
        key, _, value = line.partition("=")
        assert current is not None, f"directive outside a section: {line}"
        sections[current].append((key.strip(), value.strip()))
    return sections


def test_service_unit_directives() -> None:
    unit = _parse_unit(OFFICE2 / "felix-data-mount-check.service")
    service = unit["Service"]
    assert ("Type", "oneshot") in service
    assert ("ExecStart", "/usr/bin/python3 -m scripts.office2.data_mount_check") in service
    assert ("Environment", "HOME=/home/claude") in service
    assert ("Environment", "PYTHONPATH=/home/claude/kg-automation") in service
    assert ("WorkingDirectory", "/home/claude/kg-automation") in service
    assert ("EnvironmentFile", "-/home/claude/.config/felix/alert-bus/env") in service
    assert ("TimeoutStartSec", "600") in service
    assert any(k == "Description" for k, _ in unit["Unit"])


def test_service_unit_has_no_data_directives_or_onfailure() -> None:
    unit = _parse_unit(OFFICE2 / "felix-data-mount-check.service")
    keys = {k for section in unit.values() for k, _ in section}
    for forbidden in (
        "ExecStartPre",
        "ConditionPathIsMountPoint",
        "RequiresMountsFor",
        "OnFailure",
        "AssertPathIsMountPoint",
    ):
        assert forbidden not in keys


def test_timer_unit_directives() -> None:
    unit = _parse_unit(OFFICE2 / "felix-data-mount-check.timer")
    timer = unit["Timer"]
    assert ("OnStartupSec", "60s") in timer
    assert ("AccuracySec", "1s") in timer
    keys = {k for k, _ in timer}
    assert "Persistent" not in keys and "OnCalendar" not in keys
    assert ("WantedBy", "timers.target") in unit["Install"]
