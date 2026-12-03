"""Fake-command harness for the office4 backup producer (WP01, contract rev 2).

The real ``scripts/office4/backup/office4-backup.sh`` runs under ``bash`` with
fake ``restic``, ``sftp`` and ``date`` executables first on PATH. Nothing here
touches a real host: the fake ``sftp`` serves a jail directory under
``tmp_path``, the fake ``restic`` keeps its "repository" as a JSON file of
snapshots under ``tmp_path``, and every state path is redirected there.

Fixture API (WP02's reconciliation harness imports this; keep it stable):

- ``producer`` -> :class:`ProducerHarness`. Call ``producer.run(**env)`` to run
  the script once; keyword arguments override the fake-command environment
  (``FAKE_*``) or the script's own variables. It returns a :class:`RunResult`
  carrying the exit code, stdout, stderr, the local record (``None`` when none
  was written), every recorded restic argv, and every sftp batch.
- ``RECORD_KEYS``: the data-model rev 2 key set (18 keys; ``unreadable_count``
  added by the post-merge fix F1).

Fake-command knobs (all optional):

``FAKE_RESTIC_CAT_RC``      rc of ``restic cat config`` (preflight open)
``FAKE_RESTIC_BACKUP_RC``   rc of ``restic backup``; a summary is printed only
                            for 0 and 3, as restic does
``FAKE_RESTIC_ERRORS``      count of ``--json`` ``error`` messages ``restic backup``
                            prints to stderr (restic 0.16 prints them there),
                            one per unreadable file
``FAKE_RESTIC_FORGET_RC``   rc of ``restic forget --prune``
``FAKE_RESTIC_CHECK_RC``    rc of ``restic check``
``FAKE_RESTIC_UNLOCK_RC``   rc of ``restic unlock``
``FAKE_RESTIC_STATS_FAIL``  non-empty: ``restic stats`` fails
``FAKE_RESTIC_SNAPSHOTS_FAIL`` non-empty: every ``restic snapshots`` fails
``FAKE_SNAPSHOT_TIME``      restic-local time of the snapshot this run creates
``FAKE_SNAPSHOT_ID``        id of the snapshot this run creates
``FAKE_FILES``              ``new,changed,unmodified`` for the summary
``FAKE_SNAPSHOT_PATHS``     comma list recorded as the new snapshot's paths
                            (default: the source argument)
``FAKE_RESTIC_STALE_LOCK``  path of a lock marker: while it exists, locking
                            restic commands fail; ``unlock`` removes it
``FAKE_RESTIC_NO_SUMMARY``  non-empty: backup exits 0/3 with no summary line
``FAKE_SFTP_FAIL_CHMOD`` / ``FAKE_SFTP_FAIL_RENAME``  that batch step fails
``FAKE_KILL_ON``            restic subcommand on which to SIGTERM the script
``FAKE_SFTP_UNREACHABLE``   non-empty: every sftp connection fails (rc 255)
``FAKE_SFTP_FAIL_PUT``      non-empty: ``put`` fails (rc 1, batch aborts)
``FAKE_SFTP_DF_FAIL``       non-empty: ``df`` fails
``FAKE_DOW`` / ``FAKE_ISO_WEEK``  what ``date +%u`` / ``date +%V`` print
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "office4" / "backup" / "office4-backup.sh"
EXCLUDES = REPO_ROOT / "scripts" / "office4" / "backup" / "excludes.txt"

#: data-model.md rev 2, "Entity: backup record": adjudicated + diagnostic_only.
RECORD_KEYS = frozenset({
    "producer", "schema_version", "restic_exit_code", "prune_exit_code",
    "integrity_check_passed", "last_integrity_check_utc", "snapshot_timestamp_utc",
    "snapshot_count", "files_processed", "source_roots_present", "repo_fs_free_bytes",
    "snapshot_id", "repo_size_bytes", "script_finished_at_utc", "integrity_check_run",
    "failure_reason", "upload_ok", "unreadable_count",
})

#: The closed failure_reason vocabulary (data-model.md "cause codes").
FAILURE_REASON_CODES = frozenset({
    "password_unreadable", "repo_unreachable", "repo_inaccessible", "backup_failed",
    "backup_incomplete", "unclassified",
})

#: The password the fake password file holds; a test asserts it never leaks.
FAKE_PASSWORD = "fake-pw-7c1e9b2d-NEVER-PRINT"

#: A real OpenSSH 9.6 ``sftp`` ``df`` capture from office2 (1 KiB blocks),
#: supplied by the mission lead on 2026-12-02. Avail is the third column.
SFTP_DF_CAPTURE = (
    "        Size         Used        Avail       (root)    %Capacity\n"
    "   960270360     17299152    894118472    942971208           1%\n"
)
SFTP_DF_AVAIL_BYTES = 894118472 * 1024

#: The interim snapshot already in the office4 repository: host Office4, a
#: different path set from the scheduled run (contract P1/P3).
INTERIM_SNAPSHOT = {
    "id": "dcea691c" + "0" * 56,
    "short_id": "dcea691c",
    "time": "2026-11-30T14:02:11.5-05:00",
    "hostname": "Office4",
    "paths": ["/home/kgale/repos", "/home/kgale/.claude"],
}

_REAL_DATE = shutil.which("date") or "/usr/bin/date"

_FAKE_RESTIC = r'''#!/usr/bin/env python3
"""Fake restic: records argv, serves a JSON-file "repository"."""
import json, os, sys

args = sys.argv[1:]
with open(os.environ["FAKE_RESTIC_LOG"], "a") as log:
    log.write(json.dumps(args) + "\n")
store = os.environ["FAKE_RESTIC_STORE"]

def load():
    with open(store) as f:
        return json.load(f)

def rc(name, default="0"):
    return int(os.environ.get(name, default) or default)

cmd = next((a for a in args if not a.startswith("-")), "")
# A stale exclusive lock (interrupted prune/check): every locking command
# fails, as restic 0.16.4 does, until `unlock` removes it (review cycle 1).
lock_marker = os.environ.get("FAKE_RESTIC_STALE_LOCK", "")
if cmd == "unlock" and lock_marker and os.path.exists(lock_marker) and \
        not os.environ.get("FAKE_RESTIC_UNLOCK_RC"):
    os.unlink(lock_marker)
elif lock_marker and os.path.exists(lock_marker) and "--no-lock" not in args and \
        cmd in ("cat", "backup", "forget", "check", "snapshots", "stats"):
    print("unable to create lock in backend: repository is already locked exclusively "
          "by PID 4242 on office4", file=sys.stderr)
    sys.exit(1)
if os.environ.get("FAKE_KILL_ON") == cmd:
    import signal, time
    os.kill(os.getppid(), signal.SIGTERM)  # the script's own bash, as systemd stop would
    time.sleep(1)
if cmd == "cat":
    sys.exit(rc("FAKE_RESTIC_CAT_RC"))
if cmd == "unlock":
    sys.exit(rc("FAKE_RESTIC_UNLOCK_RC"))
if cmd == "backup":
    code = rc("FAKE_RESTIC_BACKUP_RC")
    print(json.dumps({"message_type": "status", "percent_done": 0.5}))
    for i in range(int(os.environ.get("FAKE_RESTIC_ERRORS", "0") or 0)):
        print(json.dumps({"message_type": "error",
                          "error": {"message": "open /home/kgale/f%d: permission denied" % i},
                          "during": "archival", "item": "/home/kgale/f%d" % i}),
              file=sys.stderr)
    if code in (0, 3) and not os.environ.get("FAKE_RESTIC_NO_SUMMARY"):
        snaps = load()
        # Unique per run by default, like restic: ids never repeat across runs.
        sid = os.environ.get("FAKE_SNAPSHOT_ID") or "a1b2c3d4" * 7 + format(len(snaps), "08x")
        source = args[args.index("backup") + 1]
        snaps.append({"id": sid, "short_id": sid[:8], "hostname": "Office4",
                      "time": os.environ.get("FAKE_SNAPSHOT_TIME",
                                             "2026-12-03T03:31:07.123-05:00"),
                      "paths": (os.environ["FAKE_SNAPSHOT_PATHS"].split(",")
                                if os.environ.get("FAKE_SNAPSHOT_PATHS") else [source])})
        with open(store, "w") as f:
            json.dump(snaps, f)
        new, changed, unmod = (int(x) for x in
                               os.environ.get("FAKE_FILES", "10,5,1000").split(","))
        print(json.dumps({"message_type": "summary", "files_new": new,
                          "files_changed": changed, "files_unmodified": unmod,
                          "total_files_processed": new + changed + unmod,
                          "snapshot_id": sid}))
    elif code not in (0, 3):
        print("Fatal: unable to save snapshot", file=sys.stderr)
    sys.exit(code)
if cmd == "snapshots":
    if os.environ.get("FAKE_RESTIC_SNAPSHOTS_FAIL"):
        sys.exit(1)
    snaps = load()
    positional = [a for a in args[args.index("snapshots") + 1:] if not a.startswith("-")]
    if "--host" in args:
        host = args[args.index("--host") + 1]
        positional = [p for p in positional if p != host]
        snaps = [s for s in snaps if s["hostname"] == host]
    if positional:
        snaps = [s for s in snaps if s["id"] in positional or s["short_id"] in positional]
    print(json.dumps(snaps))
    sys.exit(0)
if cmd == "forget":
    sys.exit(rc("FAKE_RESTIC_FORGET_RC"))
if cmd == "check":
    sys.exit(rc("FAKE_RESTIC_CHECK_RC"))
if cmd == "stats":
    if os.environ.get("FAKE_RESTIC_STATS_FAIL"):
        sys.exit(1)
    print(json.dumps({"total_size": 123456789, "total_file_count": 42}))
    sys.exit(0)
sys.exit(0)
'''

_FAKE_SFTP = r'''#!/usr/bin/env python3
"""Fake sftp: records each batch, serves a jail directory like OpenSSH 9.6."""
import json, os, shlex, shutil, sys

args = sys.argv[1:]
batch = sys.stdin.read() if "-b" in args and args[args.index("-b") + 1] == "-" else ""
with open(os.environ["FAKE_SFTP_LOG"], "a") as log:
    log.write(json.dumps({"argv": args, "batch": batch}) + "\n")
if os.environ.get("FAKE_SFTP_UNREACHABLE"):
    print("ssh: connect to host office2-backup port 22: No route to host", file=sys.stderr)
    print("Connection closed", file=sys.stderr)
    sys.exit(255)
root = os.environ["FAKE_SFTP_ROOT"]

def jail(p):
    return os.path.join(root, p.lstrip("/"))

for line in batch.splitlines():
    if not line.strip():
        continue
    print("sftp> " + line)
    words = shlex.split(line)
    op, rest = words[0], words[1:]
    if op == "df":
        if os.environ.get("FAKE_SFTP_DF_FAIL"):
            sys.exit(1)
        sys.stdout.write(os.environ["FAKE_SFTP_DF_OUTPUT"])
    elif op == "ls":
        if not os.path.exists(jail(rest[-1])):
            sys.exit(1)
        print("  ".join(sorted(os.listdir(jail(rest[-1])))))
    elif op == "put":
        if os.environ.get("FAKE_SFTP_FAIL_PUT"):
            print("remote open: Permission denied", file=sys.stderr)
            sys.exit(1)
        shutil.copyfile(rest[0], jail(rest[1]))
    elif op == "chmod":
        if os.environ.get("FAKE_SFTP_FAIL_CHMOD"):
            print("Couldn't setstat on remote file: Permission denied", file=sys.stderr)
            sys.exit(1)
        os.chmod(jail(rest[1]), int(rest[0], 8))
    elif op == "rename":
        if os.environ.get("FAKE_SFTP_FAIL_RENAME"):
            # A server without posix-rename refuses to replace an existing target.
            print("Couldn't rename file: Failure", file=sys.stderr)
            sys.exit(1)
        os.replace(jail(rest[0]), jail(rest[1]))  # posix-rename: atomic replace
    else:
        print("Invalid command.", file=sys.stderr)
        sys.exit(1)
sys.exit(0)
'''

_FAKE_DATE = f'''#!/usr/bin/env bash
if [ "$#" -eq 1 ] && [ "$1" = "+%u" ] && [ -n "${{FAKE_DOW:-}}" ]; then echo "$FAKE_DOW"; exit 0; fi
if [ "$#" -eq 1 ] && [ "$1" = "+%V" ] && [ -n "${{FAKE_ISO_WEEK:-}}" ]; then echo "$FAKE_ISO_WEEK"; exit 0; fi
exec {_REAL_DATE} "$@"
'''


@dataclass
class RunResult:
    returncode: int
    stdout: str
    stderr: str
    record: dict[str, Any] | None
    restic_calls: list[list[str]]
    sftp_batches: list[str]
    remote_record: dict[str, Any] | None
    remote_mode: int | None = None
    raw_record: str = field(default="", repr=False)

    def restic(self, sub: str) -> list[list[str]]:
        """The recorded argv of every ``restic <sub>`` call."""
        return [c for c in self.restic_calls
                if next((a for a in c if not a.startswith("-")), None) == sub]


class ProducerHarness:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.bin = tmp_path / "bin"
        self.state = tmp_path / "state"
        self.jail = tmp_path / "jail"
        self.store = tmp_path / "restic-store.json"
        self.password_file = tmp_path / "office4-password"
        for d in (self.bin, self.jail / "repo", self.jail / "state"):
            d.mkdir(parents=True)
        for name, body in (("restic", _FAKE_RESTIC), ("sftp", _FAKE_SFTP), ("date", _FAKE_DATE)):
            p = self.bin / name
            p.write_text(body)
            p.chmod(0o755)
        self.password_file.write_text(FAKE_PASSWORD + "\n")
        self.password_file.chmod(0o600)
        self.set_snapshots([INTERIM_SNAPSHOT])

    def leave_stale_lock(self) -> dict[str, str]:
        """Simulate an interrupted prune/check; returns the env knob to pass."""
        marker = self.tmp / "restic-stale-lock"
        marker.write_text("pid 4242\n")
        return {"FAKE_RESTIC_STALE_LOCK": str(marker)}

    @property
    def record_path(self) -> Path:
        return self.state / "last-backup.json"

    @property
    def remote_record_path(self) -> Path:
        return self.jail / "state" / "last-backup.json"

    def set_snapshots(self, snapshots: list[dict[str, Any]]) -> None:
        self.store.write_text(json.dumps(snapshots))

    def write_previous_record(self, **fields: Any) -> None:
        """Seed the previous local record the integrity carry reads."""
        self.state.mkdir(parents=True, exist_ok=True)
        self.record_path.write_text(json.dumps(fields))

    def env(self, **overrides: object) -> dict[str, str]:
        e = {k: v for k, v in os.environ.items()
             if not k.startswith(("RESTIC_", "OFFICE4_BACKUP_", "FAKE_"))}
        e.update({
            "PATH": f"{self.bin}:{e.get('PATH', '/usr/bin:/bin')}",
            "HOME": str(self.tmp / "home"),
            "RESTIC_REPOSITORY": "sftp:office2-backup:/repo",
            "RESTIC_PASSWORD_FILE": str(self.password_file),
            "OFFICE4_BACKUP_STATE_DIR": str(self.state),
            "OFFICE4_BACKUP_SOURCE": "/home/kgale",
            "FAKE_RESTIC_LOG": str(self.tmp / "restic-calls.jsonl"),
            "FAKE_RESTIC_STORE": str(self.store),
            "FAKE_SFTP_LOG": str(self.tmp / "sftp-calls.jsonl"),
            "FAKE_SFTP_ROOT": str(self.jail),
            "FAKE_SFTP_DF_OUTPUT": SFTP_DF_CAPTURE,
            # Monday, ISO week 49, by default: no test depends on the real calendar.
            "FAKE_DOW": "1",
            "FAKE_ISO_WEEK": "49",
        })
        for k, v in overrides.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = str(v)
        return e

    def run(self, **overrides: object) -> RunResult:
        for log in ("restic-calls.jsonl", "sftp-calls.jsonl"):
            (self.tmp / log).unlink(missing_ok=True)
        proc = subprocess.run(["bash", str(SCRIPT)], env=self.env(**overrides),
                              capture_output=True, text=True, check=False, timeout=60)
        raw = self.record_path.read_text() if self.record_path.exists() else ""
        remote = self.remote_record_path
        return RunResult(
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            record=json.loads(raw) if raw else None,
            raw_record=raw,
            restic_calls=_jsonl(self.tmp / "restic-calls.jsonl"),
            sftp_batches=[c["batch"] for c in _jsonl(self.tmp / "sftp-calls.jsonl")],
            remote_record=json.loads(remote.read_text()) if remote.exists() else None,
            remote_mode=(remote.stat().st_mode & 0o777) if remote.exists() else None,
        )


def _jsonl(path: Path) -> list[Any]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


@pytest.fixture
def producer(tmp_path: Path) -> ProducerHarness:
    return ProducerHarness(tmp_path)
