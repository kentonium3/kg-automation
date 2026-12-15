"""Tests for scripts/deploy/deploy-felix-email-foundations.py + its manifest (WP08).

Covers: gate order and halt-on-error, dry-run with zero side effects, venv
idempotence (including the wrong-interpreter halt), state directory modes,
pins recorded identically in the script and the runbook, the script never
opening secret paths, and manifest validity. All subprocess and lib primitives
are mocked: no network, no office2 access.
"""

from __future__ import annotations

import builtins
import importlib.util
import json
import os
import pathlib
import sys

import pytest

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
_ENTRYPOINT_PATH = _REPO_ROOT / "scripts" / "deploy" / "deploy-felix-email-foundations.py"
_RUNBOOK = _REPO_ROOT / "docs" / "runbooks" / "gmail-helper-ops.md"


def _resolve_manifest_path() -> pathlib.Path:
    """Queued copy before deploy, applied copy after felix-deployer relocates it."""
    queued = sorted((_REPO_ROOT / "deploys" / "queued").glob("*felix-email-foundations.yaml"))
    if queued:
        return queued[-1]
    applied = sorted((_REPO_ROOT / "deploys" / "applied").glob("*-felix-email-foundations.yaml"))
    return applied[-1] if applied else _REPO_ROOT / "deploys/queued/felix-email-foundations.yaml"


_MANIFEST_PATH = _resolve_manifest_path()
_MANIFEST_IS_QUEUED = _MANIFEST_PATH.parent.name == "queued"


def _load_entrypoint():
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    spec = importlib.util.spec_from_file_location("deploy_felix_email_foundations", _ENTRYPOINT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_mod = _load_entrypoint()


class _Result:
    def __init__(self, ok: bool, summary: str = "", details: dict | None = None):
        self.ok = ok
        self.summary = summary
        self.details = details or {}


class _Run:
    """Scripted _run: records calls; answers the version probes realistically."""

    def __init__(self, fail_on: str | None = None, python_version: str = "3.12"):
        self.calls: list[dict] = []
        self.fail_on = fail_on
        self.python_version = python_version

    def __call__(self, argv, cwd=None):
        self.calls.append({"argv": list(argv), "cwd": cwd})
        joined = " ".join(argv)
        if self.fail_on and self.fail_on in joined:
            return (1, "", "boom")
        if "sys.version_info" in joined:
            return (0, self.python_version + "\n", "")
        if "importlib.metadata" in joined:
            return (0, json.dumps(dict(_mod.PINS)) + "\n", "")
        return (0, "SUMMARY: functions=3 providers=2\n", "")

    @property
    def argvs(self) -> list[list[str]]:
        return [c["argv"] for c in self.calls]


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Patch every external dependency so a full --apply succeeds in tmp_path."""
    venv = tmp_path / "venv"
    state = tmp_path / "state" / "inference"
    monkeypatch.setattr(_mod, "_VENV_DIR", venv)
    monkeypatch.setattr(_mod, "_VENV_PYTHON", venv / "bin" / "python")
    monkeypatch.setattr(_mod, "_STATE_DIR", state)
    monkeypatch.setattr(
        _mod.snapshot_lib, "verify_restic_recent", lambda max_age_hours=24: _Result(True, "ok")
    )
    run = _Run()
    monkeypatch.setattr(_mod, "_run", run)
    return run, venv, state


def test_usage_errors():
    assert _mod.main([]) == 2
    assert _mod.main(["--frobnicate"]) == 2


def test_dry_run_has_no_side_effects(monkeypatch, env, capsys):
    run, venv, state = env

    def _boom(*a, **k):
        raise AssertionError("dry-run must not call this")

    monkeypatch.setattr(_mod.snapshot_lib, "verify_restic_recent", _boom)
    assert _mod.main(["--dry-run"]) == 0
    assert run.calls == []
    assert not venv.exists() and not state.exists()
    assert "credentials are NOT checked" in capsys.readouterr().out


def test_apply_gate_order(env):
    run, venv, state = env
    order: list[str] = []
    _mod.snapshot_lib.verify_restic_recent = lambda max_age_hours=24: (
        order.append("restic") or _Result(True)
    )
    assert _mod.main(["--apply"]) == 0
    kinds = []
    for argv in run.argvs:
        j = " ".join(argv)
        if "venv" in argv and argv[0] == _mod._UV:
            kinds.append("venv")
        elif "pip" in argv:
            kinds.append("pip")
        elif "importlib.metadata" in j:
            kinds.append("imports")
        elif "validate-config" in argv:
            kinds.append("validate")
    assert order == ["restic"]
    assert kinds == ["venv", "pip", "imports", "validate"]
    assert state.is_dir() and (state / "journal").is_dir() and (state / "alerts").is_dir()


def test_state_dir_modes_and_idempotence(env):
    run, venv, state = env
    assert _mod.main(["--apply"]) == 0
    for d in (state, state / "journal", state / "alerts"):
        assert (d.stat().st_mode & 0o777) == 0o750
    os.chmod(state / "journal", 0o700)  # drift is repaired on re-run
    assert _mod.main(["--apply"]) == 0
    assert ((state / "journal").stat().st_mode & 0o777) == 0o750


def test_halt_on_restic_failure(monkeypatch, env):
    run, venv, state = env
    monkeypatch.setattr(
        _mod.snapshot_lib, "verify_restic_recent", lambda max_age_hours=24: _Result(False, "stale")
    )
    assert _mod.main(["--apply"]) == 1
    assert run.calls == [] and not state.exists()


def test_backup_confirmed_skips_restic(monkeypatch, env):
    def _boom(max_age_hours=24):
        raise AssertionError("restic must be skipped")

    monkeypatch.setattr(_mod.snapshot_lib, "verify_restic_recent", _boom)
    assert _mod.main(["--apply", "--backup-confirmed"]) == 0


def test_halt_on_pip_failure_skips_later_gates(monkeypatch, env):
    run, venv, state = env
    failing = _Run(fail_on="pip")
    monkeypatch.setattr(_mod, "_run", failing)
    assert _mod.main(["--apply"]) == 1
    assert not state.exists()
    assert not any("validate-config" in a for a in failing.argvs)


def test_venv_creation_skipped_when_present_and_version_matches(env):
    run, venv, state = env
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").write_text("")
    assert _mod.main(["--apply"]) == 0
    assert not any(a[0] == _mod._UV and "venv" in a for a in run.argvs)
    assert any(a[0] == _mod._UV and "pip" in a for a in run.argvs)


def test_existing_venv_with_wrong_python_halts_without_deleting(monkeypatch, env):
    run, venv, state = env
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").write_text("")
    monkeypatch.setattr(_mod, "_run", _Run(python_version="3.11"))
    assert _mod.main(["--apply"]) == 1
    assert (venv / "bin" / "python").exists()


def test_version_mismatch_fails_import_gate(monkeypatch, env):
    class Drift(_Run):
        def __call__(self, argv, cwd=None):
            if "importlib.metadata" in " ".join(argv):
                bad = dict(_mod.PINS)
                bad["anthropic"] = "0.1.0"
                return (0, json.dumps(bad), "")
            return super().__call__(argv, cwd)

    monkeypatch.setattr(_mod, "_run", Drift())
    assert _mod.main(["--apply"]) == 1


def test_validate_config_runs_from_checkout_with_venv_python(env):
    run, venv, state = env
    assert _mod.main(["--apply"]) == 0
    call = next(c for c in run.calls if "validate-config" in c["argv"])
    assert call["argv"][0] == str(venv / "bin" / "python")
    assert call["argv"][1:3] == ["-m", "scripts.common.inference"]
    assert call["cwd"] == _mod._REPO_ROOT


def test_pins_are_exact_and_in_runbook():
    assert all("==" in spec for spec in _mod._PIN_SPECS)
    runbook = _RUNBOOK.read_text(encoding="utf-8")
    for name, version in _mod.PINS:
        assert f"`{name}=={version}`" in runbook, f"runbook missing pin {name}=={version}"


_SECRET_MARKERS = ("/secrets/", ".config/felix/google", "anthropic-email", "gmail-token")


def _is_secret(path) -> bool:
    text = os.fspath(path) if not isinstance(path, int) else ""
    return any(marker in text for marker in _SECRET_MARKERS)


def _install_read_guard(monkeypatch) -> list[str]:
    """Record every file-open primitive that targets a secret-looking path.

    Covers builtins.open, io.open, os.open, Path.open, Path.read_text and
    Path.read_bytes. Returns the live list of offending paths.
    """
    import io

    offenders: list[str] = []

    def wrap(real):
        def guarded(file, *a, **k):
            if _is_secret(file):
                offenders.append(os.fspath(file))
            return real(file, *a, **k)

        return guarded

    monkeypatch.setattr(builtins, "open", wrap(builtins.open))
    monkeypatch.setattr(io, "open", wrap(io.open))
    monkeypatch.setattr(os, "open", wrap(os.open))

    real_path_open = pathlib.Path.open
    real_read_text = pathlib.Path.read_text
    real_read_bytes = pathlib.Path.read_bytes

    def path_open(self, *a, **k):
        if _is_secret(self):
            offenders.append(str(self))
        return real_path_open(self, *a, **k)

    def read_text(self, *a, **k):
        if _is_secret(self):
            offenders.append(str(self))
        return real_read_text(self, *a, **k)

    def read_bytes(self, *a, **k):
        if _is_secret(self):
            offenders.append(str(self))
        return real_read_bytes(self, *a, **k)

    monkeypatch.setattr(pathlib.Path, "open", path_open)
    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    monkeypatch.setattr(pathlib.Path, "read_bytes", read_bytes)
    return offenders


def _argv_secret_refs(argvs: list[list[str]]) -> list[str]:
    return [tok for argv in argvs for tok in argv if _is_secret(tok)]


@pytest.mark.parametrize("how", ["builtins", "io", "os", "path_open", "read_text", "read_bytes"])
def test_read_guard_positive_control(monkeypatch, tmp_path, how):
    """A planted read of a synthetic file under a secrets/ dir MUST trip the guard."""
    import io

    planted = tmp_path / "secrets" / "synthetic-not-a-real-secret"
    planted.parent.mkdir()
    planted.write_text("x")
    offenders = _install_read_guard(monkeypatch)
    if how == "builtins":
        builtins.open(planted).close()
    elif how == "io":
        io.open(planted).close()
    elif how == "os":
        os.close(os.open(planted, os.O_RDONLY))
    elif how == "path_open":
        planted.open().close()
    elif how == "read_text":
        planted.read_text()
    else:
        planted.read_bytes()
    assert offenders and str(planted) in offenders[0]


def test_argv_guard_positive_control():
    """A subprocess argv that references a secret path MUST be detected."""
    planted = ["cat", "/tmp/x/secrets/synthetic-not-a-real-secret"]
    assert _argv_secret_refs([["ls", "/tmp"], planted]) == [planted[1]]
    assert _argv_secret_refs([["ls", "/tmp"]]) == []


def test_script_never_reads_secret_paths_or_passes_them_to_subprocesses(monkeypatch, env):
    """Whole apply path (and dry-run): no secret-path read primitive, no secret in argv."""
    offenders = _install_read_guard(monkeypatch)
    real_subprocess_run = _mod.subprocess.run
    sub_argvs: list[list[str]] = []

    def spy_run(argv, *a, **k):
        sub_argvs.append(list(argv))
        raise AssertionError("subprocess.run must not be reached: _run is mocked")

    monkeypatch.setattr(_mod.subprocess, "run", spy_run)
    assert _mod.main(["--dry-run"]) == 0
    assert _mod.main(["--apply"]) == 0
    monkeypatch.setattr(_mod.subprocess, "run", real_subprocess_run)
    assert offenders == []
    assert sub_argvs == []
    assert _argv_secret_refs(env[0].argvs) == []


def test_script_is_executable_with_shebang():
    assert os.access(_ENTRYPOINT_PATH, os.X_OK)
    assert _ENTRYPOINT_PATH.read_text(encoding="utf-8").startswith("#!/usr/bin/env python3")


def test_manifest_validates_and_declares_fields():
    from scripts.deploy.lib import manifest as manifest_mod

    result = manifest_mod.validate_manifest_file(_MANIFEST_PATH)
    assert result.ok, f"manifest invalid: {result.summary} :: {result.details}"
    data = manifest_mod.load_manifest(_MANIFEST_PATH)
    assert data["name"] == "felix-email-foundations"
    assert data["mission_slug"] == "gmail-helper-inference-seam-01M9WC1X"
    assert data["tier"] == 2
    assert data["entrypoint"] == "scripts/deploy/deploy-felix-email-foundations.py"
    assert data["audited_surface"] is True
    assert "expected_baselines" not in data
    pre = " ".join(data["verification"]["pre"])
    assert "verify_restic_recent 24" in pre
    post = " ".join(data["verification"]["post"])
    assert "validate-config" in post and "felix-email/venv" in post
    assert "--self-check" not in post  # token does not exist at deploy time
    if _MANIFEST_IS_QUEUED:
        assert "applied_at" not in data
