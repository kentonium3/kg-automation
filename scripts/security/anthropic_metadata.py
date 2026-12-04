#!/usr/bin/env python3
"""Operator-run, read-only metadata collector for the Anthropic migration.

No credential/config/auth/SQLite/cron contents or process arguments/environments
are read. The sole content read is bounded installed package.json metadata.
No OpenClaw command, provider resolver, network request or mutation is invoked.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess

HOME = Path("/home/claude")
PATHS = {
    "shared_anthropic_file": Path("/data/services/openclaw/secrets/anthropic"),
    "openclaw_config": HOME / ".openclaw/openclaw.json",
    "consolidated_auth_store": HOME / ".openclaw/state/openclaw.sqlite",
    "main_agent_auth_store": HOME / ".openclaw/agents/main/agent/openclaw-agent.sqlite",
    "main_legacy_auth": HOME / ".openclaw/agents/main/agent/auth-profiles.json",
    "gateway_unit": HOME / ".config/systemd/user/openclaw-gateway.service",
    "rotation_script": HOME / "kg-automation/scripts/security/anthropic-rotate.sh",
    "verifier_script": HOME / "kg-automation/scripts/security/anthropic-verify.sh",
    "doc_auditor_driver": HOME / "kg-automation/scripts/office2/deploy/felix-doc-auditor-driver.sh",
    "doc_auditor_config": HOME / "kg-automation/scripts/doc_audit/config.py",
    "habits_judgment": HOME / "kg-automation/scripts/habits/judgment/disambiguate_reply.py",
}
UNITS = ("openclaw-gateway.service", "felix-doc-auditor.service", "felix-doc-auditor.timer", "felix-heartbeat-gate.service", "felix-heartbeat-gate.timer")
EXECUTABLES = (HOME / ".local/bin/openclaw", HOME / ".npm-global/bin/openclaw", HOME / ".local/share/pnpm/openclaw", Path("/usr/local/bin/openclaw"), Path("/usr/bin/openclaw"))
SAFE_STATES = {
    "LoadState": ("load", {"loaded", "not-found", "error", "masked", "bad-setting", "merged", "stub"}),
    "ActiveState": ("active", {"active", "inactive", "failed", "activating", "deactivating", "reloading", "maintenance", "refreshing"}),
    "SubState": ("sub", {"running", "exited", "dead", "failed", "waiting", "elapsed", "start-pre", "start", "start-post", "stop", "stop-sigterm", "stop-sigkill", "stop-post", "auto-restart", "reload"}),
    "CanReload": ("can_reload", {"yes", "no"}),
}


def path_metadata(path):
    try:
        info = path.lstat()
        kind = "file" if stat.S_ISREG(info.st_mode) else "directory" if stat.S_ISDIR(info.st_mode) else "symlink" if stat.S_ISLNK(info.st_mode) else "other"
        return {"status": "present", "kind": kind, "mode": f"{stat.S_IMODE(info.st_mode):04o}", "uid": info.st_uid, "gid": info.st_gid, "readable_by_collector": os.access(path, os.R_OK)}
    except FileNotFoundError:
        return {"status": "absent"}
    except PermissionError:
        return {"status": "denied"}
    except OSError:
        return {"status": "unverified"}


def unit_metadata(unit, uid):
    command = ["/usr/bin/systemctl", "--user", "show", "--no-pager", "--property=" + ",".join(SAFE_STATES), unit]
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5, close_fds=True, env={"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": f"/run/user/{uid}"})
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return {"status": "unverified"}
    if result.returncode:
        return {"status": "unverified"}
    report = {"status": "observed"}
    for line in result.stdout.splitlines():
        key, _, value = line.partition("=")
        if key in SAFE_STATES:
            label, allowed = SAFE_STATES[key]
            report[label] = value if value in allowed else "unverified"
    return report


def package_metadata(executable):
    """Read package metadata only, never execute the discovered command."""
    try:
        resolved = executable.resolve(strict=True)
        for parent in list(resolved.parents)[:6]:
            if parent.name != "openclaw":
                continue
            # A package manifest symlink, device, FIFO or oversized file is not read.
            descriptor = os.open(parent / "package.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size > 262144:
                    return {"status": "unverified"}
                raw = stream.read(262145)
            if len(raw) > 262144:
                return {"status": "unverified"}
            data = json.loads(raw)
            if not isinstance(data, dict) or data.get("name") != "openclaw":
                return {"status": "unverified"}
            report = {"status": "declared_package_metadata", "runtime_binding": "unverified"}
            version, revision = data.get("version"), data.get("gitHead")
            if isinstance(version, str) and re.fullmatch(r"[0-9][0-9A-Za-z.+_-]{0,79}", version):
                report["version"] = version
            if isinstance(revision, str) and re.fullmatch(r"[0-9a-fA-F]{40}", revision):
                report["declared_git_head"] = revision.lower()
            return report
    except (OSError, RuntimeError, ValueError, UnicodeError):
        pass
    return {"status": "unverified"}


def collect(uid):
    return {
        "schema": "felix-anthropic-metadata-v1",
        "collector_uid": uid,
        "paths": {label: path_metadata(path) for label, path in PATHS.items()},
        "user_units": {unit: unit_metadata(unit, uid) for unit in UNITS},
        "package_candidates": {f"candidate_{index}": {"entry": path_metadata(path), "package": package_metadata(path)} for index, path in enumerate(EXECUTABLES, 1)},
        "limits": ["file_presence_does_not_establish_active_consumption", "consumer_set_not_exhaustive", "credential_values_and_references_not_inspected", "auth_store_schema_not_inspected", "runtime_to_package_binding_unverified", "package_git_head_is_declared_not_verified", "supported_references_and_reload_contract_unverified"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="emit metadata JSON; run manually as the claude service owner")
    args = parser.parse_args()
    if not args.collect:
        parser.print_help()
        return 0
    uid = os.geteuid()
    try:
        owner = pwd.getpwuid(uid).pw_name
    except KeyError:
        owner = None
    if owner != "claude":
        print(json.dumps({"status": "refused", "reason": "claude_service_owner_required"}))
        return 1
    print(json.dumps(collect(uid), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
