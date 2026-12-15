#!/usr/bin/env python3
"""Deploy entrypoint: Felix email foundations (Gmail helper + inference seam).

Mission: ``gmail-helper-inference-seam-01M9WC1X`` (WP08), kentonium3/kg-automation#1225.

Provisions the runtime for ``scripts/google/gmail_helper.py`` and
``scripts/common/inference/`` on office2. office2 has no pip and only ``uv`` at
``~/.local/bin/uv``, so both run under a dedicated uv venv at
``/data/services/openclaw/felix-email/venv`` (plan D3). The pins live HERE and in
``docs/runbooks/gmail-helper-ops.md``, never in ``requirements.txt``, so the
``python-dependencies`` baseline is untouched.

Unlike the calendar deploy this one has NO credential gate and NO self-check.
The Gmail token and the email Anthropic key do not exist at deploy time: Kent
provisions them afterwards (runbook). The script therefore never opens, reads,
copies or moves any file under ``secrets/`` or ``~/.config/felix/google``; it
only creates the directories it owns.

Strict, halt-on-error order. No auto-rollback; on failure recovery steps are
printed to stderr and the exit code is 1.

  1. **Restic Tier-2 gate**: ``snapshot.verify_restic_recent(max_age_hours=24)``
     (skippable with the operator ack ``--backup-confirmed``).
  2. **Provision the venv (idempotent)**: ``uv venv --python 3.12`` only when
     ``bin/python`` is absent (``uv venv`` errors on an existing dir). An existing
     venv with the wrong interpreter version halts the deploy; it is never
     deleted automatically. Then ``uv pip install --python <venv> <pins>``.
  3. **Verify imports and versions**: the venv imports every runtime module and
     each installed distribution version equals its pin.
  4. **State directories**: ``/data/services/openclaw/state/inference`` and its
     ``journal`` and ``alerts`` children, mode 0750 (created or re-chmodded).
  5. **validate-config**: ``<venv>/bin/python -m scripts.common.inference
     validate-config`` from the checkout, which proves the seam config loads.

Rebaseline: no hashed file changes (a venv under /data and state directories).
The manifest itself matches the ``deploy-pipeline`` surface, which has no
affected baselines, so felix-deployer reconciles with nothing expected.

CLI contract (docs/runbooks/deploy/discipline.md):

* ``--dry-run``: print each planned step, no side effects at all.
* ``--apply``: run every gate in order, halting at the first failure.
* ``--backup-confirmed``: operator ack that a recent Restic backup exists.

Exit codes: 0 dry-run printed or every gate passed; 1 a gate failed; 2 usage.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

# felix-deployer invokes the entrypoint by path, so put the repo root on sys.path
# for the ``scripts.deploy.lib`` imports.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.deploy.lib import snapshot as snapshot_lib  # noqa: E402

# --------------------------------------------------------------------------- #
# Constants. PINS is the single source of truth; the runbook table must match
# (tests/deploy/test_deploy_felix_email_foundations.py enforces it).
# --------------------------------------------------------------------------- #

_UV = str(Path.home() / ".local/bin/uv")

_VENV_DIR = Path("/data/services/openclaw/felix-email/venv")
_VENV_PYTHON = _VENV_DIR / "bin/python"
_VENV_PYTHON_VERSION = "3.12"

# (distribution, exact version). The google trio matches the calendar helper's
# pins. The rest were verified on PyPI on 2026-12-15 and are the versions the
# mission's test suite ran against (anthropic 0.125.0 is the newest 0.x release,
# inside requirements.txt's >=0.103,<1.0 range).
PINS: tuple[tuple[str, str], ...] = (
    ("google-api-python-client", "2.198.0"),
    ("google-auth", "2.55.2"),
    ("google-auth-oauthlib", "1.4.0"),
    ("anthropic", "0.125.0"),
    ("jsonschema", "4.26.0"),
    ("httpx", "0.28.1"),
    ("pyyaml", "6.0.3"),
)
_PIN_SPECS: tuple[str, ...] = tuple(f"{name}=={version}" for name, version in PINS)

# Top-level modules the helper and the seam import at runtime.
_IMPORT_MODULES: tuple[str, ...] = (
    "googleapiclient",
    "google.auth",
    "google_auth_oauthlib",
    "anthropic",
    "jsonschema",
    "httpx",
    "yaml",
)

_STATE_DIR = Path("/data/services/openclaw/state/inference")
_STATE_DIR_MODE = 0o750
_STATE_SUBDIRS: tuple[str, ...] = ("journal", "alerts")

_SEAM_MODULE = "scripts.common.inference"


def _print_line(prefix: str, summary: str, details: dict) -> None:
    sys.stdout.write(f"{prefix}: {summary}\n")
    sys.stdout.write(json.dumps(details, sort_keys=True) + "\n")


def _print_recovery(lines: list[str]) -> None:
    sys.stderr.write("RECOVERY (manual; this deploy does not roll back):\n")
    for line in lines:
        sys.stderr.write(f"  - {line}\n")


def _run(argv: list[str], cwd: Path | None = None) -> tuple[int, str, str]:
    """Run *argv*; a missing executable is rc=127, never an exception."""
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            check=False,
            cwd=str(cwd) if cwd is not None else None,
        )
    except FileNotFoundError as exc:
        return 127, "", str(exc)
    return proc.returncode, proc.stdout, proc.stderr


# --------------------------------------------------------------------------- #
# Gate 1: Restic Tier-2 snapshot recency.
# --------------------------------------------------------------------------- #


def _gate_restic(*, backup_confirmed: bool) -> tuple[bool, dict]:
    if backup_confirmed:
        return True, {"restic": "operator-acked via --backup-confirmed"}
    result = snapshot_lib.verify_restic_recent(max_age_hours=24)
    return result.ok, {"summary": result.summary, **dict(result.details)}


# --------------------------------------------------------------------------- #
# Gate 2: idempotent venv provisioning.
# --------------------------------------------------------------------------- #


def _venv_python_matches() -> tuple[bool, str]:
    """Return (matches, reported version) for an existing venv interpreter."""
    rc, stdout, _ = _run(
        [str(_VENV_PYTHON), "-c", "import sys; print('%d.%d' % sys.version_info[:2])"]
    )
    reported = stdout.strip()
    return rc == 0 and reported == _VENV_PYTHON_VERSION, reported


def _gate_provision_venv() -> tuple[bool, dict]:
    details: dict = {"venv": str(_VENV_DIR)}

    if _VENV_PYTHON.exists():
        matches, reported = _venv_python_matches()
        details["existing_python"] = reported or "unreadable"
        if not matches:
            details["venv_create"] = (
                f"halted: existing venv is not Python {_VENV_PYTHON_VERSION}"
            )
            return False, details
        details["venv_create_rc"] = 0
        details["venv_create"] = "skipped (already present, version matches)"
    else:
        rc, _, stderr = _run(
            [_UV, "venv", str(_VENV_DIR), "--python", _VENV_PYTHON_VERSION]
        )
        details["venv_create_rc"] = rc
        if rc != 0:
            details["venv_create_stderr"] = stderr[:400]
            return False, details

    rc, _, stderr = _run(
        [_UV, "pip", "install", "--python", str(_VENV_PYTHON), *_PIN_SPECS]
    )
    details["pip_install_rc"] = rc
    details["pinned_deps"] = list(_PIN_SPECS)
    if rc != 0:
        details["pip_install_stderr"] = stderr[:400]
        return False, details
    return True, details


# --------------------------------------------------------------------------- #
# Gate 3: imports and exact versions inside the venv.
# --------------------------------------------------------------------------- #

_VERSION_PROBE = (
    "import importlib, importlib.metadata as m, json, sys\n"
    "mods, dists = json.loads(sys.argv[1]), json.loads(sys.argv[2])\n"
    "for mod in mods:\n"
    "    importlib.import_module(mod)\n"
    "print(json.dumps({d: m.version(d) for d in dists}))\n"
)


def _gate_verify_imports() -> tuple[bool, dict]:
    rc, stdout, stderr = _run(
        [
            str(_VENV_PYTHON),
            "-c",
            _VERSION_PROBE,
            json.dumps(list(_IMPORT_MODULES)),
            json.dumps([name for name, _ in PINS]),
        ]
    )
    details: dict = {"import_check_rc": rc}
    if rc != 0:
        details["import_check_stderr"] = stderr[:400]
        return False, details
    try:
        installed = json.loads(stdout)
    except ValueError:
        details["import_check_stdout"] = stdout[:200]
        return False, details
    details["installed"] = installed
    mismatched = {
        name: {"pinned": version, "installed": installed.get(name)}
        for name, version in PINS
        if installed.get(name) != version
    }
    if mismatched:
        details["mismatched"] = mismatched
        return False, details
    return True, details


# --------------------------------------------------------------------------- #
# Gate 4: state directories (mode 0750).
# --------------------------------------------------------------------------- #


def _gate_state_dirs() -> tuple[bool, dict]:
    created: list[str] = []
    dirs = [_STATE_DIR, *(_STATE_DIR / sub for sub in _STATE_SUBDIRS)]
    details: dict = {"state_dir": str(_STATE_DIR)}
    try:
        for directory in dirs:
            if not directory.is_dir():
                directory.mkdir(parents=True, exist_ok=True)
                created.append(str(directory))
            os.chmod(directory, _STATE_DIR_MODE)
    except OSError as exc:
        details["error"] = f"{type(exc).__name__}: {exc.strerror or 'os error'}"
        return False, details
    modes = {str(d): oct(d.stat().st_mode & 0o777) for d in dirs}
    details["created"] = created
    details["modes"] = modes
    ok = all(m == oct(_STATE_DIR_MODE) for m in modes.values())
    return ok, details


# --------------------------------------------------------------------------- #
# Gate 5: seam config validates, run from the checkout with the venv python.
# --------------------------------------------------------------------------- #


def _gate_validate_config() -> tuple[bool, dict]:
    rc, stdout, stderr = _run(
        [str(_VENV_PYTHON), "-m", _SEAM_MODULE, "validate-config"], cwd=_REPO_ROOT
    )
    details = {
        "validate_config_rc": rc,
        "validate_config_stdout_excerpt": stdout[:400],
        "validate_config_stderr_excerpt": stderr[:400],
    }
    return rc == 0, details


# --------------------------------------------------------------------------- #
# dry-run / apply orchestration.
# --------------------------------------------------------------------------- #


def _dry_run(*, backup_confirmed: bool) -> int:
    _print_line(
        "DRY-RUN",
        "would verify Restic snapshot <=24h"
        + (" (SKIPPED: --backup-confirmed acked)" if backup_confirmed else ""),
        {"backup_confirmed": backup_confirmed},
    )
    _print_line(
        "DRY-RUN",
        f"would provision venv at {_VENV_DIR} via `{_UV} venv --python "
        f"{_VENV_PYTHON_VERSION}` (skipped if present with that version), then "
        f"`{_UV} pip install --python {_VENV_PYTHON}` with exact pins",
        {"pinned_deps": list(_PIN_SPECS)},
    )
    _print_line(
        "DRY-RUN",
        "would import every runtime module in the venv and compare each "
        "installed version to its pin",
        {"modules": list(_IMPORT_MODULES)},
    )
    _print_line(
        "DRY-RUN",
        f"would create {_STATE_DIR} and its children with mode "
        f"{oct(_STATE_DIR_MODE)}",
        {"dirs": [str(_STATE_DIR), *(str(_STATE_DIR / s) for s in _STATE_SUBDIRS)]},
    )
    _print_line(
        "DRY-RUN",
        f"would run `{_VENV_PYTHON} -m {_SEAM_MODULE} validate-config` "
        f"(cwd={_REPO_ROOT})",
        {},
    )
    _print_line(
        "DRY-RUN",
        "credentials are NOT checked or touched: Kent stages the Gmail token and "
        "the email key afterwards (docs/runbooks/gmail-helper-ops.md)",
        {},
    )
    return 0


def _apply(*, backup_confirmed: bool) -> int:
    ok, details = _gate_restic(backup_confirmed=backup_confirmed)
    _print_line("APPLY", "restic gate " + ("OK" if ok else "FAILED"), details)
    if not ok:
        _print_recovery(
            [
                "Trigger a Restic backup, then re-run this deploy.",
                "Or, if a recent backup exists, re-run with --backup-confirmed.",
            ]
        )
        return 1

    ok, details = _gate_provision_venv()
    _print_line("APPLY", "venv provision " + ("OK" if ok else "FAILED"), details)
    if not ok:
        _print_recovery(
            [
                f"Inspect the uv output above; ensure {_UV} exists on office2.",
                f"If the venv has the wrong Python, remove it deliberately: "
                f"rm -rf {_VENV_DIR.parent} (venv only; no secrets live there), "
                "then re-run.",
                f"Manually: {_UV} venv {_VENV_DIR} --python {_VENV_PYTHON_VERSION}",
                f"Then: {_UV} pip install --python {_VENV_PYTHON} "
                + " ".join(f'"{spec}"' for spec in _PIN_SPECS),
            ]
        )
        return 1

    ok, details = _gate_verify_imports()
    _print_line("APPLY", "import/version check " + ("OK" if ok else "FAILED"), details)
    if not ok:
        _print_recovery(
            [
                "A pinned distribution is missing or at another version.",
                f"Re-run: {_UV} pip install --python {_VENV_PYTHON} "
                + " ".join(f'"{spec}"' for spec in _PIN_SPECS),
            ]
        )
        return 1

    ok, details = _gate_state_dirs()
    _print_line("APPLY", "state directories " + ("OK" if ok else "FAILED"), details)
    if not ok:
        _print_recovery(
            [
                f"Check /data is mounted and writable by claude: ls -ld {_STATE_DIR.parent}",
                f"Manually: install -d -m 0750 {_STATE_DIR} "
                + " ".join(str(_STATE_DIR / s) for s in _STATE_SUBDIRS),
            ]
        )
        return 1

    ok, details = _gate_validate_config()
    _print_line("APPLY", "validate-config " + ("OK" if ok else "FAILED"), details)
    if not ok:
        _print_recovery(
            [
                "The seam config did not load. Inspect the excerpts above.",
                f"Reproduce: cd {_REPO_ROOT} && {_VENV_PYTHON} -m {_SEAM_MODULE} "
                "validate-config",
            ]
        )
        return 1

    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    backup_confirmed = False
    if "--backup-confirmed" in args:
        backup_confirmed = True
        args = [a for a in args if a != "--backup-confirmed"]

    if len(args) != 1 or args[0] not in ("--dry-run", "--apply"):
        sys.stderr.write(
            "usage: deploy-felix-email-foundations.py --dry-run|--apply "
            "[--backup-confirmed]\n"
        )
        return 2

    if args[0] == "--dry-run":
        return _dry_run(backup_confirmed=backup_confirmed)
    return _apply(backup_confirmed=backup_confirmed)


if __name__ == "__main__":  # pragma: no cover - module entry
    sys.exit(main())
