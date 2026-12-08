"""Ratchet: every repo ``*.service`` is classified by the /data unit policy (#1196, WP02).

Contract: kitty-specs/data-mount-guard-01M99713/contracts/unit-policy.md.
Policy file: scripts/office2/data_mount_policy.json (data-model.md § UnitPolicy).

On systemd 255 a failed ``Assert…=`` leaves the unit inactive/Result=success (not in
``--failed``, no ``OnFailure=``), whereas a failing ``ExecStartPre=`` marks it failed.
So held units carry the start guard as their FIRST ``ExecStartPre=``; the alert
emitters carry ``ConditionPathIsMountPoint=/data`` so they stand down silently.

Known limitation (recorded, deliberately not fixed here): a unit whose
``EnvironmentFile=`` (no leading ``-``) points under /data fails at environment
loading *before* ``ExecStartPre=`` runs ("Failed to load environment files",
result ``resources``). It is still held and still ``failed``; the reason just does
not name /data. Today that is the OpenClaw gateway's host-side ``env.conf`` drop-in
(``EnvironmentFile=/data/services/openclaw/secrets/openclaw-gateway.env``). The
repo's felix-health-check.service uses ``EnvironmentFile=-/data/...`` (optional), so
its guard runs and names /data. Adding ``-`` to a required secrets file would let a
unit start without its secrets — out of scope.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = REPO_ROOT / "scripts" / "office2" / "data_mount_policy.json"
GUARD_REL = "scripts/office2/require-data-mount"
DEPLOY_ROOT = "/home/claude/kg-automation"
MOUNT_CONDITION = ("ConditionPathIsMountPoint", "/data")

Sections = dict[str, list[tuple[str, str]]]


# ------------------------------------------------------------------ parsing


def parse_unit(text: str) -> Sections:
    """Parse a systemd unit/drop-in into section -> ordered (key, value) pairs.

    Tolerates repeated keys (systemd allows them; configparser does not),
    ``#``/``;`` comments and trailing-backslash continuation lines.
    """
    sections: Sections = {}
    current: str | None = None
    pending = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not pending and (not line or line[0] in "#;"):
            continue
        if line.endswith("\\"):
            pending += line[:-1] + " "
            continue
        line = pending + line
        pending = ""
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1]
            sections.setdefault(current, [])
            continue
        if current is None or "=" not in line:
            continue
        key, value = line.split("=", 1)
        sections[current].append((key.strip(), value.strip()))
    return sections


def _values(sections: Sections, section: str, key: str) -> list[str]:
    return [v for k, v in sections.get(section, []) if k == key]


def _first_exec_start_pre(sections: Sections) -> str | None:
    pres = _values(sections, "Service", "ExecStartPre")
    return pres[0] if pres else None


def _has_mount_condition(sections: Sections) -> bool:
    return MOUNT_CONDITION[1] in _values(sections, "Unit", MOUNT_CONDITION[0])


def _carries_guard(sections: Sections, guard: str) -> bool:
    return any(
        guard in v or "require-data-mount" in v
        for v in _values(sections, "Service", "ExecStartPre")
    )


# ------------------------------------------------------------------ checker


def check_policy(root: Path, unit_paths: Iterable[str], policy: Mapping[str, Any]) -> list[str]:
    """Return every policy violation for the unit files under ``root`` (empty = clean)."""
    errors: list[str] = []
    paths = sorted(set(unit_paths))
    hold = list(policy.get("hold", []))
    stand_down = list(policy.get("stand_down", []))
    exempt = dict(policy.get("exempt", {}))
    dropins = dict(policy.get("dropins", {}))
    not_user = dict(policy.get("not_user_units", {}))
    guard = str(policy.get("guard", ""))

    # Guard path must be the deployed location of the repo guard script.
    if guard != f"{DEPLOY_ROOT}/{GUARD_REL}":
        errors.append(f"guard {guard!r} is not {DEPLOY_ROOT}/{GUARD_REL}")
    if not (root / GUARD_REL).is_file():
        errors.append(f"guard script {GUARD_REL} missing from the repo")

    by_name = {
        "hold": set(hold),
        "stand_down": set(stand_down),
        "exempt": set(exempt),
        "dropins": set(dropins),
    }
    for label, names in by_name.items():
        source = {"hold": hold, "stand_down": stand_down}.get(label)
        if source is not None and len(source) != len(names):
            errors.append(f"{label}: duplicate entries")

    # Exactly-one classification.
    basenames: dict[str, str] = {}
    for path in paths:
        name = Path(path).name
        homes = [label for label, names in by_name.items() if name in names]
        if path in not_user:
            homes.append("not_user_units")
        if not homes:
            errors.append(f"{path}: unclassified (add it to data_mount_policy.json)")
        elif len(homes) > 1:
            errors.append(f"{path}: classified more than once ({', '.join(homes)})")
        if name in basenames and path not in not_user:
            errors.append(f"{path}: basename collides with {basenames[name]}")
        basenames.setdefault(name, path)

    # Stale entries.
    for label, names in by_name.items():
        for name in sorted(names - set(basenames)):
            errors.append(f"{label}: {name} names no unit in the repo (stale)")
    for path in sorted(set(not_user) - set(paths)):
        errors.append(f"not_user_units: {path} names no unit in the repo (stale)")

    parsed = {
        Path(p).name: parse_unit((root / p).read_text())
        for p in paths
        if p not in not_user
    }

    for name in hold:
        sections = parsed.get(name)
        if sections is None:
            continue
        first = _first_exec_start_pre(sections)
        if first != guard:
            errors.append(f"hold {name}: first ExecStartPre= is {first!r}, not the guard")
        for value in _values(sections, "Unit", "OnFailure"):
            for target in value.split():
                if target not in stand_down:
                    errors.append(f"hold {name}: OnFailure={target} is not a stand_down emitter")

    for name in stand_down:
        sections = parsed.get(name)
        if sections is not None and not _has_mount_condition(sections):
            errors.append(f"stand_down {name}: lacks ConditionPathIsMountPoint=/data in [Unit]")

    for name in exempt:
        sections = parsed.get(name)
        if sections is None:
            continue
        if _carries_guard(sections, guard) or _has_mount_condition(sections):
            errors.append(f"exempt {name}: carries a /data directive")

    for name, rel in dropins.items():
        dropin = root / rel
        if not dropin.is_file():
            errors.append(f"dropins {name}: {rel} does not exist")
            continue
        if Path(rel).parent.name != f"{name}.d":
            errors.append(f"dropins {name}: {rel} is not under {name}.d/")
        first = _first_exec_start_pre(parse_unit(dropin.read_text()))
        if first != guard:
            errors.append(f"dropins {name}: first ExecStartPre= is {first!r}, not the guard")

    return errors


# ------------------------------------------------------------------ real repo


def _repo_units() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "--", "*.service"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [p for p in out.splitlines() if (REPO_ROOT / p).is_file()]


@pytest.fixture(scope="module")
def policy() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(POLICY_PATH.read_text())
    return data


def test_policy_shape(policy: dict[str, Any]) -> None:
    assert policy["schema_version"] == 1
    assert policy["issue"] == "kentonium3/kg-automation#1196"
    assert isinstance(policy["hold"], list)
    assert isinstance(policy["stand_down"], list)
    assert isinstance(policy["exempt"], dict)
    assert isinstance(policy["dropins"], dict)
    assert isinstance(policy["not_user_units"], dict)
    for reason in [*policy["exempt"].values(), *policy["not_user_units"].values()]:
        assert isinstance(reason, str) and reason.strip()


def test_repo_units_satisfy_policy(policy: dict[str, Any]) -> None:
    units = _repo_units()
    assert units, "git ls-files found no *.service files"
    assert check_policy(REPO_ROOT, units, policy) == []


def test_live_user_unit_count(policy: dict[str, Any]) -> None:
    """office2 had 21 claude user units on 2026-12-07: 17 held + 3 emitters + gateway."""
    assert len(policy["hold"]) == 17
    assert len(policy["stand_down"]) == 3
    assert set(policy["dropins"]) == {"openclaw-gateway.service"}
    assert set(policy["exempt"]) == {"felix-data-mount-check.service"}


def test_boot_check_report_reads_policy(policy: dict[str, Any]) -> None:
    """WP01's --report loader accepts this file and lists every held unit."""
    from scripts.office2 import data_mount_check as dmc

    units, problem = dmc._load_policy(POLICY_PATH)
    assert problem is None
    assert units is not None
    assert set(units) == set(policy["hold"]) | set(policy["dropins"])


# ------------------------------------------------------------------ fixtures

GUARD = f"{DEPLOY_ROOT}/{GUARD_REL}"
HELD = f"[Unit]\nDescription=x\nOnFailure=emit.service\n\n[Service]\nExecStartPre={GUARD}\nExecStart=/bin/true\n"
EMITTER = "[Unit]\nDescription=e\nConditionPathIsMountPoint=/data\n\n[Service]\nExecStart=/bin/true\n"
EXEMPT = "[Unit]\nDescription=b\n\n[Service]\nExecStart=/bin/true\n"
GW = "[Service]\nExecStart=/bin/true\n"
DROPIN = f"[Service]\nExecStartPre={GUARD}\n"
SYSTEM = "[Unit]\nRequires=docker.service\n\n[Service]\nExecStart=/bin/true\n"


def _write(root: Path, files: Mapping[str, str]) -> None:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def _good(root: Path) -> tuple[dict[str, str], dict[str, Any]]:
    files = {
        "u/held.service": HELD,
        "u/emit.service": EMITTER,
        "u/boot.service": EXEMPT,
        "u/gw.service": GW,
        "u/gw.service.d/data-mount.conf": DROPIN,
        "sys/system.service": SYSTEM,
        GUARD_REL: "#!/bin/sh\n",
    }
    policy: dict[str, Any] = {
        "schema_version": 1,
        "guard": GUARD,
        "hold": ["held.service"],
        "stand_down": ["emit.service"],
        "exempt": {"boot.service": "it is the alert"},
        "dropins": {"gw.service": "u/gw.service.d/data-mount.conf"},
        "not_user_units": {"sys/system.service": "system unit"},
    }
    _write(root, files)
    return files, policy


def _units(files: Mapping[str, str]) -> list[str]:
    return [p for p in files if p.endswith(".service")]


def test_good_fixture_passes(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    assert check_policy(tmp_path, _units(files), policy) == []


def test_unclassified_unit_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    _write(tmp_path, {"new/new.service": EXEMPT})
    errors = check_policy(tmp_path, [*_units(files), "new/new.service"], policy)
    assert any("unclassified" in e for e in errors)


def test_double_classification_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    policy["exempt"]["held.service"] = "oops"
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("more than once" in e for e in errors)


def test_stale_entry_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    policy["hold"].append("gone.service")
    policy["not_user_units"]["sys/gone.service"] = "x"
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("gone.service names no unit" in e and e.startswith("hold") for e in errors)
    assert any("sys/gone.service names no unit" in e for e in errors)


def test_held_unit_without_guard_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    _write(tmp_path, {"u/held.service": HELD.replace(f"ExecStartPre={GUARD}\n", "")})
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("hold held.service: first ExecStartPre=" in e for e in errors)


def test_guard_not_first_exec_start_pre_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    text = HELD.replace("[Service]\n", "[Service]\nExecStartPre=/bin/mkdir -p /data/x\n")
    _write(tmp_path, {"u/held.service": text})
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("hold held.service: first ExecStartPre=" in e for e in errors)


def test_emitter_without_condition_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    _write(tmp_path, {"u/emit.service": EMITTER.replace("ConditionPathIsMountPoint=/data\n", "")})
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("stand_down emit.service" in e for e in errors)


def test_condition_in_wrong_section_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    text = EMITTER.replace("ConditionPathIsMountPoint=/data\n", "") + "ConditionPathIsMountPoint=/data\n"
    _write(tmp_path, {"u/emit.service": text})
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("stand_down emit.service" in e for e in errors)


@pytest.mark.parametrize(
    "text",
    [
        EXEMPT.replace("[Service]\n", f"[Service]\nExecStartPre={GUARD}\n"),
        EXEMPT.replace("Description=b\n", "Description=b\nConditionPathIsMountPoint=/data\n"),
    ],
)
def test_exempt_unit_with_directive_fails(tmp_path: Path, text: str) -> None:
    files, policy = _good(tmp_path)
    _write(tmp_path, {"u/boot.service": text})
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("exempt boot.service" in e for e in errors)


def test_dropin_without_guard_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    _write(tmp_path, {"u/gw.service.d/data-mount.conf": "[Service]\nExecStartPre=/bin/true\n"})
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("dropins gw.service: first ExecStartPre=" in e for e in errors)


def test_missing_dropin_file_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    (tmp_path / "u/gw.service.d/data-mount.conf").unlink()
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("does not exist" in e for e in errors)


def test_onfailure_target_not_stand_down_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    _write(tmp_path, {"u/held.service": HELD.replace("OnFailure=emit.service", "OnFailure=other.service")})
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("OnFailure=other.service" in e for e in errors)


def test_wrong_guard_path_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    policy["guard"] = "/usr/local/bin/require-data-mount"
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("is not /home/claude/kg-automation/scripts/office2/require-data-mount" in e for e in errors)


def test_missing_guard_script_fails(tmp_path: Path) -> None:
    files, policy = _good(tmp_path)
    (tmp_path / GUARD_REL).unlink()
    errors = check_policy(tmp_path, _units(files), policy)
    assert any("guard script" in e for e in errors)


def test_parser_keeps_repeated_keys_and_continuations() -> None:
    sections = parse_unit(
        "[Service]\n# c\nExecStartPre=/a\nExecStartPre=/b \\\n  --flag\n; c2\nEnvironmentFile=-/x\n"
    )
    assert _values(sections, "Service", "ExecStartPre") == ["/a", "/b  --flag"]
