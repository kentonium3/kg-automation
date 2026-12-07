"""Shared fakes for the #1181 backup-drive recovery scripts.

Both scripts are Tier 0 on office2 (a root-run startup job that resets a USB
device, and a sudo setup script that edits /etc/fstab and installs system
units). The test suite never touches a real host: every command they call is
shadowed by a fake on ``PATH`` that records its argv to a log, and every path
is re-rooted under ``tmp_path`` with ``BDR_ROOT``. Pattern:
tests/office2/office4_backup_access/conftest.py.

The runtime fakes simulate the kernel side through ``sleep``: each call to the
fake runs a hook that watches what the script wrote (``usbreset`` in the call
log, the ports' ``disable`` files) and, per ``FAKE_CURE``, makes the drive's
capacity and label appear the way they do after a successful reset.
"""

from __future__ import annotations

import hashlib
import pwd
import json
import shlex
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from . import fake_sysfs

REPO_ROOT = Path(__file__).resolve().parents[3]
BDR_DIR = REPO_ROOT / "scripts" / "system" / "backup-drive-recovery"
RECOVER_SCRIPT = BDR_DIR / "backup-drive-recover.sh"
SETUP_SCRIPT = BDR_DIR / "setup-backup-drive-recovery.sh"
SERVICE_UNIT = BDR_DIR / "backup-drive-recover.service"
TIMER_UNIT = BDR_DIR / "backup-drive-recover.timer"
RESTIC_SCRIPT = REPO_ROOT / "scripts" / "office2" / "restic-backup.sh"
FAKE_SYSFS = Path(fake_sysfs.__file__)

OLD_FSTAB_LINE = "LABEL=backups /mnt/backups ext4 defaults,nofail 0 2"
NEW_FSTAB_LINE = ("LABEL=backups /mnt/backups ext4 "
                  "defaults,nofail,x-systemd.automount,x-systemd.device-timeout=10s 0 2")

REAL_BASH = shutil.which("bash") or "/bin/bash"

_PRELUDE = r"""#!/usr/bin/env bash
_name=$(basename "$0")
{ printf '%s' "$_name"; for _a in "$@"; do printf ' %q' "$_a"; done; printf '\n'; } >> "$FAKE_LOG"
"""

# The kernel's reaction, run on every `sleep`.
# FAKE_CURE: none | A_usbreset (usbreset alone cures) | A (needs the authorized
# cycle too) | B (needs the port cycle) | B_usb2 (port cycle; comes back on USB2).
SLEEP_HOOK = r"""
R=$BDR_ROOT
P4="$R/sys/devices/pci0000:00/0000:00:14.0/usb4/4-0:1.0/usb4-port3"
AUTH="$R/sys/bus/usb/devices/4-3/authorized"
[[ -f $P4/disable && $(cat "$P4/disable") == 1 ]] && touch "$FAKE_STATE/port-cycled"
[[ -f $AUTH && $(cat "$AUTH") == 0 ]] && touch "$FAKE_STATE/auth-cycled"
cure=0
case ${FAKE_CURE:-none} in
  A_usbreset) grep -q '^usbreset ' "$FAKE_LOG" && cure=1 ;;
  A) grep -q '^usbreset ' "$FAKE_LOG" && [[ -f $FAKE_STATE/auth-cycled ]] && cure=1 ;;
  B|B_usb2) [[ -f $FAKE_STATE/port-cycled && $(cat "$P4/disable") == 0 ]] && cure=1 ;;
esac
if [[ $cure == 1 && ! -e $FAKE_STATE/cured ]]; then
  touch "$FAKE_STATE/cured"
  "$FAKE_PYTHON" "$FAKE_SYSFS" cure "$R" "$FAKE_CURE"
fi
"""

RUNTIME_FAKES: dict[str, str] = {
    "id": r"""
if [[ $1 == -u ]]; then echo "${FAKE_UID:-1000}"; exit 0; fi
exit 0
""",
    "stat": r"""exit 0""",
    # Only `findmnt -n -t TYPE --mountpoint PATH`. $FAKE_STATE/mounted holds the
    # fstype mounted at /mnt/backups ("ext4", or "autofs" for a bare trigger).
    "findmnt": r"""
want=""; while [[ $# -gt 0 ]]; do [[ $1 == -t ]] && { want=$2; shift; }; shift; done
cur=$(cat "$FAKE_STATE/mounted" 2>/dev/null) || exit 1
[[ -z $want || $cur == "$want" ]] || exit 1
printf '/mnt/backups /dev/sdc1 %s rw\n' "$cur"
""",
    "systemctl": r"""
if [[ $1 == start && $2 == mnt-backups.mount ]]; then
  [[ ${FAKE_MOUNT_START_RC:-0} == 0 ]] || exit 1
  [[ -L $BDR_ROOT/dev/disk/by-label/backups ]] || exit 1
  echo ext4 > "$FAKE_STATE/mounted"
fi
exit 0
""",
    # Generated from the fake sysfs, in usbutils 017's zero-padded format.
    "lsusb": r"""
for d in "$BDR_ROOT"/sys/bus/usb/devices/[0-9]*-*; do
  [[ $d == *:* || ! -f $d/busnum ]] && continue
  printf '/:  Bus %03d.Port 001: Dev 001, Class=root_hub, Driver=xhci_hcd/10p, 10000M\n' "$(cat "$d/busnum")"
  printf '    |__ Port %03d: Dev %03d, If 0, Class=Mass Storage, Driver=uas, %sM\n' \
    "$(cat "$d/devpath")" "$(cat "$d/devnum")" "$(cat "$d/speed")"
done
""",
    "usbreset": r"""exit "${FAKE_USBRESET_RC:-0}" """,
    "smartctl": r"""
echo "smartctl 7.4 2023-08-01 r5530 [x86_64-linux-6.8.0] (local build)"
echo "SMART overall-health self-assessment test result: ${FAKE_SMART:-PASSED}"
""",
    "sleep": r"""
[[ -n ${FAKE_HOOK:-} ]] && source "$FAKE_HOOK"
exit 0
""",
}


@dataclass
class FakeEnv:
    """A tmp root with fakes on PATH; runs a script and reads the call log."""

    tmp: Path
    root: Path
    state: Path
    log: Path
    env: dict[str, str] = field(default_factory=dict)

    def run(self, script: Path, *args: str, **extra_env: str) -> subprocess.CompletedProcess[str]:
        env = {**self.env, **extra_env}
        return subprocess.run(
            [REAL_BASH, str(script), *args],
            check=False, env=env, capture_output=True, text=True, timeout=120,
            cwd=str(self.tmp),
        )

    def calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [shlex.split(line) for line in self.log.read_text().splitlines() if line]

    def calls_to(self, name: str) -> list[list[str]]:
        return [c[1:] for c in self.calls() if c[0] == name]

    def reset_log(self) -> None:
        self.log.write_text("")


def make_fake_env(tmp_path: Path, fakes: dict[str, str]) -> FakeEnv:
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir()
    state = tmp_path / "fakestate"
    state.mkdir()
    root = tmp_path / "root"
    root.mkdir()
    log = tmp_path / "calls.log"
    log.write_text("")
    for name, body in fakes.items():
        f = bin_dir / name
        f.write_text(_PRELUDE + body + "\n")
        f.chmod(0o755)
    hook = tmp_path / "sleep-hook.sh"
    hook.write_text(SLEEP_HOOK)
    (tmp_path / "home").mkdir()
    env = {
        "PATH": f"{bin_dir}:/usr/bin:/bin",
        "HOME": str(tmp_path / "home"),
        "LANG": "C.UTF-8",
        "FAKE_LOG": str(log),
        "FAKE_STATE": str(state),
        "FAKE_HOOK": str(hook),
        "FAKE_PYTHON": sys.executable,
        "FAKE_SYSFS": str(FAKE_SYSFS),
        "BDR_ROOT": str(root),
    }
    return FakeEnv(tmp=tmp_path, root=root, state=state, log=log, env=env)


@pytest.fixture
def office2(tmp_path: Path) -> Iterator[FakeEnv]:
    """office2 after a failed boot: drive enumerated at 0 bytes, not mounted."""
    fe = make_fake_env(tmp_path, RUNTIME_FAKES)
    fake_sysfs.build_base(fe.root)
    fake_sysfs.add_drive(fe.root)
    yield fe


@pytest.fixture
def office2_bare(tmp_path: Path) -> Iterator[FakeEnv]:
    """office2 with ports and hubs but no backup drive attached."""
    fe = make_fake_env(tmp_path, RUNTIME_FAKES)
    fake_sysfs.build_base(fe.root)
    yield fe


def status(fe: FakeEnv) -> dict:
    return json.loads((fe.root / "var/lib/backup-drive-recover/last.json").read_text())


# --- setup script -----------------------------------------------------------

# Real coreutils do the file work inside the tmp root; these wrappers only log
# them so a re-run can be shown to change nothing. `install` drops -o/-g
# (the test runs unprivileged) but applies -m.
SETUP_FAKES: dict[str, str] = {
    "id": r"""
if [[ $1 == -u ]]; then echo "${FAKE_UID:-0}"; exit 0; fi
exit 0
""",
    "install": r"""
d=0; m=""
while [[ $1 == -* ]]; do
  case $1 in -d) d=1; shift;; -o|-g) shift 2;; -m) m=$2; shift 2;; *) shift;; esac
done
if [[ $d == 1 ]]; then mkdir -p "$@"; [[ -n $m ]] && chmod "$m" "$@"; exit 0; fi
src=$1; dst=$2; [[ -d $dst ]] && dst="${dst%/}/$(basename "$src")"
rm -f -- "$dst"; /bin/cp -- "$src" "$dst"; [[ -n $m ]] && chmod "$m" "$dst"
exit 0
""",
    "cp": r"""exec /bin/cp "$@" """,
    "mv": r"""exec /bin/mv "$@" """,
    "rm": r"""exec /bin/rm "$@" """,
    # `findmnt --verify --tab-file F` in util-linux 2.39's format. FAKE_VERIFY_ERRORS
    # sets the error count; verify-fail-after-edit adds one when the automount
    # line is present; FAKE_VERIFY_GARBLED drops the summary line.
    "findmnt": r"""
if [[ " $* " == *" --verify "* ]]; then
  e=${FAKE_VERIFY_ERRORS:-0}
  if [[ -f $FAKE_STATE/verify-fail-after-edit ]] && grep -q 'x-systemd.automount' "$BDR_ROOT/etc/fstab"; then
    e=$((e + 1)); echo "/mnt/backups"; echo "   [E] unsupported option"
  fi
  [[ -n ${FAKE_VERIFY_GARBLED:-} ]] && { echo "something else"; exit 1; }
  echo "0 parse errors, $e errors, 0 warnings"
  [[ $e == 0 ]]; exit
fi
exit 1
""",
    "systemctl": r"""
case $1 in
  cat)
    if [[ $2 == mnt-backups.automount ]]; then
      [[ ${FAKE_AUTOMOUNT_RC:-0} == 0 ]] || exit 1
      grep -q '^LABEL=backups .*x-systemd.automount' "$BDR_ROOT/etc/fstab" || exit 1
      [[ -f $FAKE_STATE/reloaded ]] || exit 1
    fi
    exit 0;;
  daemon-reload) touch "$FAKE_STATE/reloaded"; exit 0;;
  is-enabled) [[ -f $FAKE_STATE/timer-enabled ]]; exit;;
  is-active) [[ -f $FAKE_STATE/timer-enabled ]]; exit;;
  enable) touch "$FAKE_STATE/timer-enabled"; exit 0;;
  disable) rm -f "$FAKE_STATE/timer-enabled"; exit 0;;
esac
exit 0
""",
}

#: Commands that change host state. A second, idempotent run must record none.
SETUP_MUTATING = {"install", "cp", "mv", "rm"}
SETUP_MUTATING_SYSTEMCTL = {"daemon-reload", "enable", "disable", "start", "stop", "restart"}

# A stand-in for the live pre-change backup.sh. Its hash is handed to the
# setup script through BDR_PRE_HASH (honoured only when re-rooted).
FAKE_OLD_BACKUP = "#!/bin/bash\n# the pre-#1181 backup.sh\nmountpoint -q /mnt/backups || exit 1\n"


def sha256(text: str | bytes) -> str:
    data = text.encode() if isinstance(text, str) else text
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def setup_host(tmp_path: Path) -> Iterator[FakeEnv]:
    """An office2 root before the #1181 install: old fstab, old backup.sh."""
    fe = make_fake_env(tmp_path, SETUP_FAKES)
    etc = fe.root / "etc"
    (etc / "systemd/system").mkdir(parents=True)
    (etc / "fstab").write_text(
        "# /etc/fstab: static file system information.\n"
        "UUID=1111-2222 / ext4 errors=remount-ro 0 1\n"
        f"{OLD_FSTAB_LINE}\n"
        "/swap.img\tnone\tswap\tsw\t0\t0\n"
    )
    (fe.root / "usr/local/sbin").mkdir(parents=True)
    (fe.root / "var/lib").mkdir(parents=True)
    live = fe.root / "data/services/backup/scripts/backup.sh"
    live.parent.mkdir(parents=True)
    live.write_text(FAKE_OLD_BACKUP)
    live.chmod(0o750)
    fe.env["BDR_PRE_HASH"] = sha256(FAKE_OLD_BACKUP)
    # The repo checkout is owned by whoever runs the tests; as the "sudo user"
    # that owner is trusted, exactly as kgale's own clone is on office2.
    fe.env["SUDO_USER"] = pwd.getpwuid(SETUP_SCRIPT.stat().st_uid).pw_name
    yield fe


def setup_mutations(fe: FakeEnv) -> list[list[str]]:
    out = []
    for c in fe.calls():
        if c[0] in SETUP_MUTATING:
            out.append(c)
        elif c[0] == "systemctl" and len(c) > 1 and c[1] in SETUP_MUTATING_SYSTEMCTL:
            out.append(c)
    return out
