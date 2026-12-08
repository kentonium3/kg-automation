"""Deploy entrypoint for the #1196 /data mount guard user units (WP03).

Pins, through injected effects only (``run``, ``sleep``, ``monotonic``,
``is_mount``, ``boot_id``, a temp unit dir and status file):

* sources come from ``scripts/office2/data_mount_policy.json``, not a second list;
* services and the gateway drop-in are installed with action ``none``; only the
  new timer gets ``enable --now``; nothing is ever restarted (asserted on argv);
* the LOADED config is verified: guard as first ExecStartPre, NeedDaemonReload=no,
  the gateway drop-in loaded, the emitter Condition in the loaded fragment;
* the boot-check status file proves the check ran with /data mounted, and a
  ``mounted: false`` record fails the deploy loudly;
* /data not mounted, or the wrong user, refuses before anything is installed.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import pwd
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

_ROOT = Path(__file__).resolve().parents[2]
_PATH = _ROOT / "scripts" / "deploy" / "deploy-data-mount-guard-units.py"
_spec = importlib.util.spec_from_file_location("deploy_data_mount_guard_units", _PATH)
mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = mod
_spec.loader.exec_module(mod)

POLICY = json.loads((_ROOT / "scripts/office2/data_mount_policy.json").read_text())
GUARD = POLICY["guard"]
BOOT = "11111111-2222-3333-4444-555555555555"
GATEWAY = "openclaw-gateway.service"


# --------------------------------------------------------------------- fakes


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0
        self.slept = 0.0

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.t += seconds
        self.slept += seconds


def _status(**over: Any) -> dict[str, Any]:
    rec = {"boot_id": BOOT, "checked_at_utc": "2026-12-08T00:00:00Z", "mounted": True,
           "source": "/dev/sdb1", "alerted": False, "attempts": 0, "last_reason": None,
           "recovered": False, "decided": True, "schema_version": 1}
    rec.update(over)
    return rec


class FakeSystemd:
    """Records every argv. ``show`` answers from the files actually installed in
    ``unit_dir`` (so the loaded state tracks what the deploy wrote), unless a
    test overrides a property. ``enable --now`` on the timer writes the status
    record (the timer fires at once on a long-running host) unless
    ``timer_fires`` is False; ``start`` of the check service writes it too."""

    def __init__(self, unit_dir: Path, status_path: Path, *, timer_fires: bool = True,
                 record: dict[str, Any] | None = None,
                 override: dict[str, dict[str, str]] | None = None,
                 exec_start_pre: dict[str, str] | None = None,
                 gateway_pid_after: str = "1631") -> None:
        self.unit_dir = unit_dir
        self.status_path = status_path
        self.timer_fires = timer_fires
        self.record = record if record is not None else _status()
        self.override = override or {}
        self.exec_start_pre = exec_start_pre or {}
        self.gateway_pid_after = gateway_pid_after
        self.reloaded = False
        self.calls: list[list[str]] = []
        self.timeouts: dict[str, float | None] = {}

    def _write_record(self) -> None:
        self.status_path.parent.mkdir(parents=True, exist_ok=True)
        self.status_path.write_text(json.dumps(self.record, sort_keys=True))

    def _loaded(self, unit: str) -> dict[str, str]:
        frag = self.unit_dir / unit
        dropdir = self.unit_dir / f"{unit}.d"
        dropins = sorted(dropdir.glob("*.conf")) if dropdir.is_dir() else []
        texts = [frag.read_text()] if frag.is_file() else []
        texts += [d.read_text() for d in dropins]
        pres = [v for t in texts for s, k, v in mod.directives(t) if s == "Service" and k == "ExecStartPre"]
        props = {
            "FragmentPath": str(frag),
            "DropInPaths": " ".join(str(d) for d in dropins),
            "NeedDaemonReload": "no" if self.reloaded else "yes",
            "UnitFileState": "enabled" if unit.endswith(".timer") else "static",
            "ActiveState": "active" if unit in (GATEWAY,) or unit.endswith(".timer") else "inactive",
            "SubState": "running" if unit == GATEWAY else "dead",
            "MainPID": "1631" if unit == GATEWAY else "0",
        }
        if unit == GATEWAY and any(c[2] == "daemon-reload" for c in self.calls):
            props["MainPID"] = self.gateway_pid_after
        if unit in self.exec_start_pre:
            props["ExecStartPre"] = self.exec_start_pre[unit]
        elif pres:
            props["ExecStartPre"] = "\n".join(
                f"{{ path={p.split()[0]} ; argv[]={p} ; ignore_errors=no }}" for p in pres)
        props.update(self.override.get(unit, {}))
        return props

    def __call__(self, argv: list[str], *, timeout_s: float | None = None) -> tuple[int, str, str]:
        self.calls.append(list(argv))
        verb = argv[2]
        self.timeouts[" ".join(argv[2:])] = timeout_s
        if verb == "daemon-reload":
            self.reloaded = True
        elif verb == "enable" and argv[3:] == ["--now", "felix-data-mount-check.timer"]:
            if self.timer_fires:
                self._write_record()
        elif verb == "start" and argv[3] == "felix-data-mount-check.service":
            self._write_record()
        elif verb == "show":
            unit = argv[3]
            wanted = [a[2:] if a.startswith("-p") and len(a) > 2 else None for a in argv[4:]]
            props = self._loaded(unit)
            lines = []
            for key in (w for w in wanted if w):
                val = props.get(key, "")
                if key == "ExecStartPre":
                    lines += [f"ExecStartPre={v}" for v in val.splitlines()] if val else []
                else:
                    lines.append(f"{key}={val}")
            return 0, "\n".join(lines), ""
        return 0, "", ""

    def verbs(self) -> list[list[str]]:
        return [c[2:] for c in self.calls]


@pytest.fixture
def office2(tmp_path, monkeypatch):
    unit_dir = tmp_path / "systemd-user"
    status_path = tmp_path / "state" / "last.json"
    monkeypatch.setattr(mod, "UNIT_DIR", unit_dir)
    monkeypatch.setattr(mod, "status_path", lambda: status_path)
    monkeypatch.setattr(pwd, "getpwuid", lambda _uid: type("P", (), {"pw_name": "claude"})())
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: Path("/home/claude")))
    clock = Clock()
    return unit_dir, status_path, clock


def _apply(office2, sd: FakeSystemd, *, mounted: bool = True) -> int:
    _unit_dir, _status_path, clock = office2
    return mod._apply(run=sd, sleep=clock.sleep, monotonic=clock.monotonic,
                      is_mount=lambda _p: mounted, boot_id=lambda: BOOT)


def _sd(office2, **kw: Any) -> FakeSystemd:
    unit_dir, status_path, _clock = office2
    return FakeSystemd(unit_dir, status_path, **kw)


# --------------------------------------------------------------- source sets


def test_sources_are_derived_from_the_policy():
    plan = mod.load_plan()
    names = {p.name for p in plan.services}
    assert names == set(POLICY["hold"]) | set(POLICY["stand_down"]) | {"felix-data-mount-check.service"}
    assert plan.held == tuple(POLICY["hold"])
    assert plan.stand_down == tuple(POLICY["stand_down"])
    assert [(u, p.relative_to(_ROOT).as_posix()) for u, p in plan.dropins] == list(POLICY["dropins"].items())
    assert plan.timer.name == "felix-data-mount-check.timer"
    assert plan.guard == GUARD
    for src in plan.services:
        assert src.is_file() and src.is_relative_to(_ROOT)


def _fake_repo(tmp_path: Path, extra_hold: list[str] | None = None,
               extra_files: dict[str, str] | None = None,
               not_user: dict[str, str] | None = None) -> tuple[Path, list[str]]:
    repo = tmp_path / "repo"
    policy = json.loads(json.dumps(POLICY))
    policy["hold"] += extra_hold or []
    policy["not_user_units"] = not_user if not_user is not None else policy["not_user_units"]
    (repo / "scripts/office2").mkdir(parents=True)
    (repo / "scripts/office2/data_mount_policy.json").write_text(json.dumps(policy))
    tracked = []
    for rel in mod._tracked_services(_ROOT):
        if rel in POLICY["not_user_units"]:
            continue
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(_ROOT / rel, repo / rel)
        tracked.append(rel)
    for rel in [*POLICY["dropins"].values(), "scripts/office2/felix-data-mount-check.timer"]:
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(_ROOT / rel, repo / rel)
    for rel, text in (extra_files or {}).items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
        tracked.append(rel)
    return repo, tracked


HELD_TEXT = f"[Unit]\nDescription=x\n\n[Service]\nType=oneshot\nExecStartPre={GUARD}\nExecStart=/bin/true\n"


def test_adding_a_hold_entry_adds_a_source(tmp_path):
    repo, tracked = _fake_repo(tmp_path, extra_hold=["felix-new.service"],
                               extra_files={"scripts/office2/felix-new.service": HELD_TEXT})
    plan = mod.load_plan(repo / "scripts/office2/data_mount_policy.json", repo,
                         ls_files=lambda _root: tracked)
    assert repo / "scripts/office2/felix-new.service" in plan.services
    assert "felix-new.service" in plan.held


def test_hold_entry_with_no_repo_unit_fails(tmp_path):
    repo, tracked = _fake_repo(tmp_path, extra_hold=["felix-gone.service"])
    with pytest.raises(mod.PlanError, match="felix-gone.service.*0 tracked"):
        mod.load_plan(repo / "scripts/office2/data_mount_policy.json", repo, ls_files=lambda _r: tracked)


def test_hold_entry_with_two_repo_units_fails(tmp_path):
    repo, tracked = _fake_repo(tmp_path, extra_files={"elsewhere/felix-canary.service": HELD_TEXT})
    with pytest.raises(mod.PlanError, match="felix-canary.service.*2 tracked"):
        mod.load_plan(repo / "scripts/office2/data_mount_policy.json", repo, ls_files=lambda _r: tracked)


def test_not_user_unit_basename_clash_is_ignored(tmp_path):
    """A system/kgale unit sharing a basename is listed in not_user_units and
    must never be picked as the user-unit source."""
    clash = "scripts/system/felix-canary.service"
    repo, tracked = _fake_repo(tmp_path, extra_files={clash: "[Service]\nExecStart=/bin/false\n"},
                               not_user={clash: "system unit"})
    plan = mod.load_plan(repo / "scripts/office2/data_mount_policy.json", repo, ls_files=lambda _r: tracked)
    assert repo / "scripts/office2/felix-canary.service" in plan.services
    assert repo / clash not in plan.services


def test_source_validation_rejects_a_held_unit_without_the_guard(tmp_path):
    repo, tracked = _fake_repo(tmp_path)
    canary = repo / "scripts/office2/felix-canary.service"
    canary.write_text(canary.read_text().replace(f"ExecStartPre={GUARD}\n", ""))
    plan = mod.load_plan(repo / "scripts/office2/data_mount_policy.json", repo, ls_files=lambda _r: tracked)
    problems = mod.source_problems(plan)
    assert any("felix-canary.service" in p and "ExecStartPre" in p for p in problems)


def test_source_validation_rejects_an_emitter_without_the_condition(tmp_path):
    repo, tracked = _fake_repo(tmp_path)
    emit = repo / "scripts/office2/felix-canary-onfailure.service"
    emit.write_text(emit.read_text().replace("ConditionPathIsMountPoint=/data\n", ""))
    plan = mod.load_plan(repo / "scripts/office2/data_mount_policy.json", repo, ls_files=lambda _r: tracked)
    assert any("felix-canary-onfailure.service" in p for p in mod.source_problems(plan))


def test_real_sources_are_valid():
    assert mod.source_problems(mod.load_plan()) == []


# --------------------------------------------------------------------- apply


def test_happy_path_installs_and_verifies(office2):
    unit_dir, status_path, _clock = office2
    sd = _sd(office2)
    assert _apply(office2, sd) == 0
    plan = mod.load_plan()
    for src in plan.services:
        assert (unit_dir / src.name).read_bytes() == src.read_bytes()
    for unit, src in plan.dropins:
        assert (unit_dir / f"{unit}.d" / src.name).read_bytes() == src.read_bytes()
    assert (unit_dir / plan.timer.name).read_bytes() == plan.timer.read_bytes()
    assert json.loads(status_path.read_text())["mounted"] is True


def test_only_the_timer_is_acted_on_and_nothing_is_restarted(office2):
    sd = _sd(office2)
    assert _apply(office2, sd) == 0
    mutating = [v for v in sd.verbs() if v[0] not in {"show", "daemon-reload"}]
    assert mutating == [["enable", "--now", "felix-data-mount-check.timer"]]
    flat = [" ".join(c) for c in sd.calls]
    assert not any(" restart" in c or " stop" in c or " kill" in c or "reload-or" in c for c in flat)
    assert not any(GATEWAY in c and " show " not in c for c in flat)
    assert not any("felix-deployer" in c and " show " not in c for c in flat)


def test_apply_calls_apply_units_with_none_for_services_and_dropin(office2, monkeypatch):
    seen: list[tuple[list[str], str, str]] = []
    real = mod.userunits.apply_units

    def spy(sources, unit_dir, *, action, run, progress=None):
        seen.append(([Path(s).name for s in sources], str(unit_dir), action))
        return real(sources, unit_dir, action=action, run=run, progress=progress or (lambda *a, **k: None))

    monkeypatch.setattr(mod.userunits, "apply_units", spy)
    sd = _sd(office2)
    assert _apply(office2, sd) == 0
    unit_dir = office2[0]
    assert [s[2] for s in seen] == ["none", "none", "enable-now"]
    assert "felix-deployer.service" in seen[0][0] and "felix-data-mount-check.service" in seen[0][0]
    assert seen[1] == (["data-mount.conf"], str(unit_dir / "openclaw-gateway.service.d"), "none")
    assert seen[2] == (["felix-data-mount-check.timer"], str(unit_dir), "enable-now")


def test_wrong_user_refuses_and_runs_nothing(office2, monkeypatch):
    monkeypatch.setattr(pwd, "getpwuid", lambda _uid: type("P", (), {"pw_name": "kgale"})())
    sd = _sd(office2)
    assert _apply(office2, sd) == 1
    assert sd.calls == []
    assert not office2[0].exists()


def test_data_not_mounted_refuses_before_installing(office2):
    """A deploy must never cause a page: enabling the timer with /data absent would."""
    sd = _sd(office2)
    assert _apply(office2, sd, mounted=False) == 1
    assert sd.calls == []
    assert not office2[0].exists()


def test_invalid_source_refuses_before_installing(office2, monkeypatch):
    monkeypatch.setattr(mod, "source_problems", lambda _plan: ["felix-canary.service: bad"])
    sd = _sd(office2)
    assert _apply(office2, sd) == 1
    assert sd.calls == []


# --------------------------------------------------------------- verification


def test_loaded_exec_start_pre_without_the_guard_fails(office2):
    sd = _sd(office2, exec_start_pre={"felix-canary.service": "{ path=/bin/true ; argv[]=/bin/true }"})
    assert _apply(office2, sd) == 1


def test_guard_not_first_loaded_exec_start_pre_fails(office2):
    sd = _sd(office2, exec_start_pre={
        "felix-canary.service": f"{{ path=/bin/true ; argv[]=/bin/true }}\n{{ path={GUARD} ; argv[]={GUARD} }}"})
    assert _apply(office2, sd) == 1


def test_need_daemon_reload_yes_fails(office2):
    sd = _sd(office2, override={"felix-trust-scan.service": {"NeedDaemonReload": "yes"}})
    assert _apply(office2, sd) == 1


def test_gateway_without_the_dropin_loaded_fails(office2):
    sd = _sd(office2, override={GATEWAY: {"DropInPaths": "/x/env.conf"}})
    assert _apply(office2, sd) == 1


def test_gateway_restarted_during_deploy_fails(office2):
    sd = _sd(office2, gateway_pid_after="9999")
    assert _apply(office2, sd) == 1


def test_emitter_without_loaded_condition_fails(office2, tmp_path):
    """The loaded fragment is what systemd uses; a stale one must fail."""
    unit_dir = office2[0]

    class Stale(FakeSystemd):
        def __call__(self, argv):
            if argv[2] == "daemon-reload":
                f = unit_dir / "felix-canary-onfailure.service"
                if f.is_file():
                    f.write_text(f.read_text().replace("ConditionPathIsMountPoint=/data\n", ""))
            return super().__call__(argv)

    sd = Stale(unit_dir, office2[1])
    assert _apply(office2, sd) == 1


def test_timer_not_enabled_fails(office2):
    sd = _sd(office2, override={"felix-data-mount-check.timer": {"UnitFileState": "disabled"}})
    assert _apply(office2, sd) == 1


def test_status_mounted_false_fails_loudly(office2, capsys):
    sd = _sd(office2, record=_status(mounted=False, alerted=True, attempts=1))
    assert _apply(office2, sd) == 1
    out = capsys.readouterr().out
    assert "DATA_NOT_MOUNTED" in out


def test_status_from_another_boot_does_not_pass(office2):
    sd = _sd(office2, record=_status(boot_id="old-boot"))
    assert _apply(office2, sd) == 1


def test_timer_did_not_fire_starts_the_service_once(office2):
    sd = _sd(office2, timer_fires=False)
    assert _apply(office2, sd) == 0
    starts = [v for v in sd.verbs() if v[0] == "start"]
    assert starts == [["start", "felix-data-mount-check.service"]]
    assert not any(v[0] == "restart" for v in sd.verbs())


def test_fallback_start_is_bounded_by_a_timeout(office2):
    sd = _sd(office2, timer_fires=False)
    assert _apply(office2, sd) == 0
    assert sd.timeouts["start felix-data-mount-check.service"] == mod.FALLBACK_START_TIMEOUT_S
    assert 0 < mod.FALLBACK_START_TIMEOUT_S <= 300


def test_fallback_start_timeout_is_a_clear_deploy_failure(office2, capsys):
    unit_dir, status_path, _clock = office2

    class Hangs(FakeSystemd):
        def __call__(self, argv, *, timeout_s=None):
            if argv[2] == "start":
                self.calls.append(list(argv))
                return mod.RC_TIMEOUT, "", f"timed out after {timeout_s}s"
            return super().__call__(argv, timeout_s=timeout_s)

    sd = Hangs(unit_dir, status_path, timer_fires=False)
    assert _apply(office2, sd) == 1
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    timed_out = [e for e in events if e["event"] == "fallback_start_timeout"]
    assert len(timed_out) == 1
    assert timed_out[0]["timeout_s"] == mod.FALLBACK_START_TIMEOUT_S
    failed = [e for e in events if e["event"] == "verify_failed" and e["unit"] == "boot-check-status"]
    assert failed and "timed out" in failed[0]["problems"][0]


def test_run_turns_a_subprocess_timeout_into_a_result(tmp_path):
    rc, _out, err = mod._run([sys.executable, "-c", "import time; time.sleep(10)"], timeout_s=0.3)
    assert rc == mod.RC_TIMEOUT and "timed out" in err
    assert mod._run([sys.executable, "-c", "print('ok')"]) == (0, "ok", "")


def test_status_poll_is_bounded(office2):
    unit_dir, status_path, clock = office2

    class Never(FakeSystemd):
        def _write_record(self):
            return None

    sd = Never(unit_dir, status_path)
    assert _apply(office2, sd) == 1
    assert clock.slept <= mod.STATUS_WAIT_S + 10


def test_fallback_start_rechecks_the_mount(office2):
    """If /data vanished between preflight and the fallback start, do not start the check."""
    unit_dir, status_path, clock = office2
    sd = FakeSystemd(unit_dir, status_path, timer_fires=False)
    answers = iter([True])
    rc = mod._apply(run=sd, sleep=clock.sleep, monotonic=clock.monotonic,
                    is_mount=lambda _p: next(answers, False), boot_id=lambda: BOOT)
    assert rc == 1
    assert not any(v[0] == "start" for v in sd.verbs())


# ------------------------------------------------------------------- dry-run


def test_dry_run_changes_nothing_and_lists_the_sets(office2, capsys):
    unit_dir, status_path, _clock = office2
    calls: list[list[str]] = []
    rc = mod._dry_run(is_mount=lambda _p: True, run=lambda a: calls.append(a) or (0, "", ""))
    assert rc == 0
    assert calls == []
    assert not unit_dir.exists() and not status_path.exists()
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    sets = {e["set"] for e in events if e["event"] == "would_install"}
    assert sets == {"services", "gateway-dropin", "timer"}
    runs = [e["argv"] for e in events if e["event"] == "would_run"]
    assert ["systemctl", "--user", "enable", "--now", "felix-data-mount-check.timer"] in runs
    assert not any("restart" in a for a in runs)
    never = next(e for e in events if e["event"] == "never_restarted")
    assert GATEWAY in never["units"] and "felix-deployer.service" in never["units"]


def test_dry_run_wrong_user_exits_1_cleanly(office2, monkeypatch, capsys):
    monkeypatch.setattr(pwd, "getpwuid", lambda _uid: type("P", (), {"pw_name": "kgale"})())
    assert mod._dry_run(is_mount=lambda _p: True) == 1
    assert "preflight_failed" in capsys.readouterr().out


def test_usage_error_exits_2():
    with pytest.raises(SystemExit) as exc:
        mod.main([])
    assert exc.value.code == 2


# ------------------------------------------------------------------ manifest


def _manifest_path():
    """The queued manifest before deploy, its applied copy after.

    felix-deployer moves ``deploys/queued/data-mount-guard-units.yaml`` to
    ``deploys/applied/<NNNN>-data-mount-guard-units.yaml`` once applied (0051,
    2026-12-08), so the manifest lives in exactly one of the two directories.
    Same resolution as tests/deploy/test_deploy_felix_canary.py.
    """
    queued = _ROOT / "deploys/queued/data-mount-guard-units.yaml"
    if queued.exists():
        return queued
    applied = sorted((_ROOT / "deploys/applied").glob("*-data-mount-guard-units.yaml"))
    assert applied, "manifest is neither queued nor applied"
    return applied[-1]


def test_manifest_is_valid_and_points_at_this_entrypoint():
    from scripts.deploy.lib.manifest import validate_manifest_file

    path = _manifest_path()
    res = validate_manifest_file(path)
    assert res.ok, res.details
    data = yaml.safe_load(path.read_text())
    assert data["entrypoint"] == "scripts/deploy/deploy-data-mount-guard-units.py"
    assert data["tier"] == 3 and data["audited_surface"] is True
    assert data["issue"] == "kentonium3/kg-automation#1196"
    assert "expected_baselines" not in data
    assert "Rebaseline: automatic" in data["notes"]
    assert data["verification"]["pre"] == ["scripts/deploy/deploy-data-mount-guard-units.py --dry-run"]
    assert not any("restart" in c for c in data["verification"]["post"])


def test_entrypoint_is_executable():
    import os
    import subprocess

    assert os.access(_PATH, os.X_OK)
    mode = subprocess.run(["git", "ls-files", "-s", str(_PATH)], cwd=_ROOT,
                          capture_output=True, text=True, check=True).stdout.split()
    if mode:  # tracked: the index mode is what felix-deployer checks out
        assert mode[0] == "100755"
