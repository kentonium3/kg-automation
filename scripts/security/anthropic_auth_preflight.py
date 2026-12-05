#!/usr/bin/env python3
"""Owner-run Anthropic auth-location preflight; no credential rows are queried.

Hashes only two public installed files and reads one explicitly non-secret marker.
SQLite mode=ro may use WAL/shared-memory sidecars; zero filesystem effects are not
promised. No OpenClaw command, credential resolver, service action or network call.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import pwd
import sqlite3
import stat

ENTRY = Path("/home/claude/.local/bin/openclaw")
STATE_DB = Path("/home/claude/.openclaw/state/openclaw.sqlite")
EXPECTED = {
    "openclaw.mjs": "fca855a910792b669426b4a64e69743e5dd74f7df84f110df7c7e0881b530b3e",
    "dist/build-info.json": "d8e7e43b08943c1cdffaacd8944735f2024f94c6cac4d5c34b691ebbf5376c00",
}


def package_root(entry=ENTRY):
    try:
        return next((parent for parent in list(entry.resolve(strict=True).parents)[:6] if parent.name == "openclaw"), None)
    except (OSError, RuntimeError):
        return None


def artifact_match(path, expected, maximum=1048576):
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
                return "unverified"
            content = stream.read(maximum + 1)
        if len(content) <= maximum and hashlib.sha256(content).hexdigest() == expected:
            return "match"
    except OSError:
        pass
    return "unverified"


def auth_location(path=STATE_DB):
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            return "unverified"
        with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as connection:
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4096)
            connection.set_progress_handler(lambda: 1, 100000)
            rows = connection.execute("SELECT value_json FROM config_machine_state WHERE state_key = ? LIMIT 2", ("auth.sharedStore",)).fetchall()
        if not rows:
            return "legacy-main"
        if len(rows) == 1:
            marker = json.loads(rows[0][0], object_pairs_hook=lambda pairs: pairs)
            for location in ("state-db", "legacy-main"):
                if marker == [("location", location)]:
                    return location
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError):
        pass
    return "unverified"


def collect():
    root = package_root()
    return {
        "schema": "felix-anthropic-auth-preflight-v1",
        "public_artifacts": {name: artifact_match(root / name, digest) if root else "unverified" for name, digest in EXPECTED.items()},
        "auth_location": auth_location(),
        "limits": ["two_public_files_only_not_whole_package_verification", "live_gateway_package_binding_unverified", "auth_location_is_marker_state_not_credential_validation", "sqlite_read_only_may_use_wal_shared_memory"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="collect as the actual claude service owner")
    args = parser.parse_args()
    if not args.collect:
        parser.print_help()
        return 0
    try:
        owner = pwd.getpwuid(os.geteuid()).pw_name
    except KeyError:
        owner = None
    if owner != "claude":
        print(json.dumps({"status": "refused", "reason": "claude_service_owner_required"}))
        return 1
    print(json.dumps(collect(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
