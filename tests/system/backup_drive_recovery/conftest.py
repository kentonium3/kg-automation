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
import os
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

# The kernel's reaction, run on every `sleep` (sourced; $1 is the duration).
#   FAKE_CURE: none | A_usbreset (usbreset alone cures) | A (needs the authorized
#     cycle too) | B (needs the port cycle) | B_usb2 (port cycle; back on USB2)
#     | late (the drive recovers by itself on the 2nd sleep, before any reset).
#   FAKE_VANISH=N: after usbreset, sdc is unregistered for N sleeps, then back.
#   FAKE_MOUNT_LATE=1: on the 2nd sleep something mounts /dev/sdc1.
#   FAKE_KILL_AT: auth | ports | ports_restore_fail — SIGTERM the script while
#     the drive is deauthorized / its ports are off (restore_fail also makes
#     the peer's disable attribute unwritable first).
#   FAKE_P4 / FAKE_P3: the SuperSpeed port and its peer, relative to the root.
# Every sleep appends "<seconds>:<port disable><peer disable>" to sleep-states.
SLEEP_HOOK = r"""
R=$BDR_ROOT
P4="$R/${FAKE_P4:-sys/devices/pci0000:00/0000:00:14.0/usb4/4-0:1.0/usb4-port3}"
P3="$R/${FAKE_P3:-sys/devices/pci0000:00/0000:00:14.0/usb3/3-0:1.0/usb3-port10}"
AUTH="$R/sys/devices/pci0000:00/0000:00:14.0/usb4/4-3/authorized"
n=$(( $(cat "$FAKE_STATE/sleeps" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$FAKE_STATE/sleeps"
d4=$(cat "$P4/disable" 2>/dev/null); d3=$(cat "$P3/disable" 2>/dev/null)
echo "$1:$d4$d3" >> "$FAKE_STATE/sleep-states"
[[ $d4 == 1 ]] && touch "$FAKE_STATE/port-cycled"
if [[ -f $AUTH && $(cat "$AUTH") == 0 ]]; then
  touch "$FAKE_STATE/auth-cycled"
  [[ -L $R/sys/block/sdc ]] || touch "$FAKE_STATE/violation-auth-while-unregistered"
fi
# FAKE_PEER_STUCK=1: the peer's disable attribute becomes unwritable while
# the ports are off (restoring it fails, but the drive still comes back).
[[ ${FAKE_PEER_STUCK:-} == 1 && $d4 == 1 ]] && chmod 0444 "$P3/disable"
# FAKE_IOREQ_TICK=1: the disk keeps completing commands (iorequest_cnt moves).
if [[ ${FAKE_IOREQ_TICK:-} == 1 ]]; then
  for f in "$R"/sys/devices/pci0000:00/0000:00:14.0/usb4/4-3/*/host*/target*/*/iorequest_cnt; do
    [[ -f $f ]] && printf '0x%x\n' $(( $(cat "$f") + 1 )) > "$f"
  done
fi
# FAKE_HOST_RECOVERY_AFTER_RESET=1: after usbreset the SCSI host is in error recovery.
if [[ ${FAKE_HOST_RECOVERY_AFTER_RESET:-} == 1 ]] && grep -q '^usbreset ' "$FAKE_LOG"; then
  for f in "$R"/sys/class/scsi_host/host*/state; do echo recovery > "$f"; done
fi
case ${FAKE_KILL_AT:-} in
  auth) [[ -f $AUTH && $(cat "$AUTH") == 0 ]] && kill -TERM "$PPID" ;;
  ports) [[ $d4 == 1 ]] && kill -TERM "$PPID" ;;
  ports_restore_fail) [[ $d4 == 1 ]] && { chmod 0444 "$P3/disable"; kill -TERM "$PPID"; } ;;
esac
# FAKE_VANISH_FROM_SLEEP=N: the disk is unregistered from the Nth sleep on,
# whether or not usbreset ran.
if [[ -n ${FAKE_VANISH_FROM_SLEEP:-} ]] && (( n >= FAKE_VANISH_FROM_SLEEP )); then
  "$FAKE_PYTHON" "$FAKE_SYSFS" unregister "$R"
fi
if [[ -n ${FAKE_VANISH:-} ]] && grep -q '^usbreset ' "$FAKE_LOG"; then
  left=$(cat "$FAKE_STATE/vanish-left" 2>/dev/null || echo "$FAKE_VANISH")
  if (( left > 0 )); then
    "$FAKE_PYTHON" "$FAKE_SYSFS" unregister "$R"; echo $((left - 1)) > "$FAKE_STATE/vanish-left"
  else
    "$FAKE_PYTHON" "$FAKE_SYSFS" reregister "$R"
  fi
fi
if [[ ${FAKE_MOUNT_LATE:-} == 1 && $n -ge 2 ]]; then
  grep -q sdc1 "$R/proc/mounts" || echo "/dev/sdc1 /media/other ext4 rw 0 0" >> "$R/proc/mounts"
  for f in "$R"/sys/block/sdc/inflight; do echo "       0        0" > "$f"; done
fi
cure=0
case ${FAKE_CURE:-none} in
  A_usbreset) grep -q '^usbreset ' "$FAKE_LOG" && cure=1 ;;
  A) grep -q '^usbreset ' "$FAKE_LOG" && [[ -f $FAKE_STATE/auth-cycled ]] && cure=1 ;;
  B|B_usb2) [[ -f $FAKE_STATE/port-cycled && $d4 == 0 ]] && cure=1 ;;
  late) (( n >= 2 )) && cure=1 ;;
esac
if [[ $cure == 1 && ! -e $FAKE_STATE/cured ]]; then
  touch "$FAKE_STATE/cured"
  "$FAKE_PYTHON" "$FAKE_SYSFS" reregister "$R"
  mode=$FAKE_CURE; [[ $mode == late ]] && mode=A
  "$FAKE_PYTHON" "$FAKE_SYSFS" cure "$R" "$mode"
  for f in "$R"/sys/block/sdc/inflight; do [[ -e $f ]] && echo "       0        0" > "$f"; done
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
    # Models systemd's job queue (#1242): the recover service's own start job is
    # in it, so is-system-running reads `starting` for as long as it runs, and
    # `list-jobs` shows that job (FAKE_NO_OWN_JOB=1 removes it). Other queued
    # jobs: FAKE_OTHER_JOBS (space-separated units, always), or FAKE_JOBS_UNTIL=N
    # (one docker.service job for the first N list-jobs calls).
    # FAKE_JOBS_LEGEND=1 adds the legend lines and a footer. is-active: the units
    # named in FAKE_INACTIVE_UNITS are inactive, all others active;
    # FAKE_ISACTIVE_SLEEP=N makes every is-active take N real seconds.
    "systemctl": r"""
if [[ $1 == is-system-running ]]; then
  if [[ ${FAKE_NO_OWN_JOB:-} == 1 && -z ${FAKE_OTHER_JOBS:-} ]]; then echo running; exit 0; fi
  echo starting; exit 1
fi
if [[ $1 == list-jobs ]]; then
  n=$(( $(cat "$FAKE_STATE/jobs-n" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$FAKE_STATE/jobs-n"
  [[ ${FAKE_JOBS_LEGEND:-} == 1 ]] && echo "JOB UNIT                     TYPE  STATE"
  [[ ${FAKE_NO_OWN_JOB:-} == 1 ]] || echo "  17 backup-drive-recover.service    start running"
  for u in ${FAKE_OTHER_JOBS:-}; do echo "   9 $u start waiting"; done
  if [[ -n ${FAKE_JOBS_UNTIL:-} && $n -le $FAKE_JOBS_UNTIL ]]; then echo "   9 docker.service start waiting"; fi
  [[ ${FAKE_JOBS_LEGEND:-} == 1 ]] && echo "2 jobs listed."
  exit 0
fi
if [[ $1 == is-active ]]; then
  [[ -n ${FAKE_ISACTIVE_SLEEP:-} ]] && /bin/sleep "$FAKE_ISACTIVE_SLEEP"
  for a in "$@"; do [[ " ${FAKE_INACTIVE_UNITS:-} " == *" $a "* ]] && exit 3; done
  exit 0
fi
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
    "udevadm": r"""exit 0""",
    # Passes through (the real one only bounds the time), and with
    # FAKE_QUIRK_MANGLE=1 corrupts the quirks parameter after a write to it,
    # as a kernel that stored something other than what was written would.
    "timeout": r"""
shift
"$@"; rc=$?
if [[ ${FAKE_QUIRK_MANGLE:-} == 1 && "$*" == *parameters/quirks* ]]; then
  printf 'mangled' >> "$BDR_ROOT/sys/module/usb_storage/parameters/quirks"
fi
exit $rc
""",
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
    #: The setup script under test (a copied checkout; see copy_checkout).
    script: Path | None = None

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
    "sleep": r"""exit 0""",
    # getent group NAME -> no members unless FAKE_GROUP_MEMBERS; getent passwd
    # -> only the accounts in FAKE_PASSWD_EXTRA (the owner is never listed, and
    # the script skips the owner anyway).
    "getent": r"""
case $1 in
  group) echo "$2:x:4242:${FAKE_GROUP_MEMBERS:-}"; exit 0;;
  passwd) [[ -n ${FAKE_PASSWD_EXTRA:-} ]] && printf '%s\n' "$FAKE_PASSWD_EXTRA"; exit 0;;
esac
exit 2
""",
    # Regenerates <root>/boot/grub/grub.cfg from <root>/etc/default/grub{,.d}.
    # FAKE_GRUB_MODE: notoken | droplast | partial (half a file, rc 1) |
    # fail (rc 1, file untouched) | kill (SIGTERMs the installer mid-run).
    "update-grub": r"""
[[ ${FAKE_GRUB_MODE:-} == fail ]] && { echo "update-grub: error" >&2; exit 1; }
[[ ${FAKE_GRUB_MODE:-} == kill ]] && { kill -TERM "$PPID"; sleep 1; exit 1; }
"$FAKE_PYTHON" "$FAKE_SYSFS" grub "$BDR_ROOT" "${FAKE_GRUB_MODE:-}"
""",
    "grub-mkconfig": r"""exit 0""",
    "usbreset": r"""exit 0""",
    "smartctl": r"""exit 0""",
    "lsusb": r"""exit 0""",
    "udevadm": r"""exit 0""",
    # `findmnt --verify --tab-file F` in util-linux 2.39's two output forms:
    # "Success, no errors or warnings detected" (rc 0) when clean, otherwise
    # "N parse errors, M errors, K warnings" (rc 1 when there are errors).
    # FAKE_VERIFY_ERRORS sets the error count; verify-fail-after-edit adds one
    # while the automount line is present; FAKE_VERIFY_GARBLED drops the summary.
    "findmnt": r"""
if [[ " $* " == *" --verify "* ]]; then
  [[ ${LC_ALL:-} == C ]] || { echo "findmnt fake: LC_ALL=C expected" >&2; exit 99; }
  e=${FAKE_VERIFY_ERRORS:-0}
  if [[ -f $FAKE_STATE/verify-fail-after-edit ]] && grep -q 'x-systemd.automount' "$BDR_ROOT/etc/fstab"; then
    e=$((e + 1)); echo "/mnt/backups"; echo "   [E] unsupported option"
  fi
  [[ -n ${FAKE_VERIFY_GARBLED:-} ]] && { echo "something else"; exit 1; }
  if [[ $e == 0 ]]; then echo "Success, no errors or warnings detected"; exit 0; fi
  echo "0 parse errors, $e errors, 0 warnings"; exit 1
fi
exit 1
""",
    # FAKE_STATE/service-active: the recovery service is running. It is
    # Type=oneshot, so while ExecStart runs systemd reports it `activating`
    # (is-active exits non-zero). A stop ends it unless FAKE_SERVICE_STUCK=1.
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
  is-active)
    q=0; for a in "$@"; do [[ $a == --quiet || $a == -q ]] && q=1; done
    for a in "$@"; do
      if [[ $a == backup-drive-recover.service ]]; then
        if [[ -f $FAKE_STATE/service-active ]]; then [[ $q == 1 ]] || echo activating; exit 3; fi
        [[ $q == 1 ]] || echo inactive; exit 3
      fi
    done
    [[ -f $FAKE_STATE/timer-enabled ]]; exit;;
  enable) touch "$FAKE_STATE/timer-enabled"; exit 0;;
  disable) /bin/rm -f "$FAKE_STATE/timer-enabled"; exit 0;;
  stop) [[ ${FAKE_SERVICE_STUCK:-} == 1 ]] || /bin/rm -f "$FAKE_STATE/service-active"; exit 0;;
esac
exit 0
""",
}

#: Commands that change host state. A second, idempotent run must record none.
SETUP_MUTATING = {"install", "cp", "mv", "rm", "update-grub"}
SETUP_MUTATING_SYSTEMCTL = {"daemon-reload", "enable", "disable", "start", "stop", "restart"}

#: Everything the setup script and the fakes need besides the fakes: the
#: setup tests run with PATH = fakebin + this sandbox only, so a tool missing
#: from the fakes is really missing.
SANDBOX_TOOLS = ("bash", "env", "awk", "cmp", "sha256sum", "stat", "mktemp", "sed", "cat",
                 "dirname", "basename", "grep", "chmod", "mkdir", "timeout", "head", "tr", "tail", "cut", "sh",
                 "readlink", "realpath", "printf", "true", "false", "wc", "sort", "ls", "seq", "touch", "date", "id", "ln")

# A stand-in for the live pre-change backup.sh. Its hash is handed to the
# setup script through BDR_PRE_HASH (honoured only with BDR_TEST_MODE=1).
FAKE_OLD_BACKUP = "#!/bin/bash\n# the pre-#1181 backup.sh\nmountpoint -q /mnt/backups || exit 1\n"


def sha256(text: str | bytes) -> str:
    data = text.encode() if isinstance(text, str) else text
    return hashlib.sha256(data).hexdigest()


def _sandbox(tmp_path: Path) -> Path:
    sb = tmp_path / "sandbox"
    sb.mkdir()
    for tool in SANDBOX_TOOLS:
        real = shutil.which(tool, path="/usr/bin:/bin")
        if real:
            (sb / tool).symlink_to(real)
    return sb


@pytest.fixture
def setup_host(tmp_path: Path) -> Iterator[FakeEnv]:
    """An office2 root before the #1181 install: old fstab, old backup.sh."""
    fe = make_fake_env(tmp_path, SETUP_FAKES)
    fe.env["PATH"] = f"{tmp_path / 'fakebin'}:{_sandbox(tmp_path)}"
    fe.env["BDR_TEST_MODE"] = "1"
    # The GRUB trust checks want root-owned inputs; tests run unprivileged.
    fe.env["BDR_GRUB_OWNER"] = pwd.getpwuid(os.getuid()).pw_name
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
    # The GRUB side (#1242): office2's defaults, an empty drop-in directory,
    # modprobe.d, the usb-storage quirks parameter, and the grub.cfg that
    # update-grub last generated.
    (etc / "default/grub.d").mkdir(parents=True)
    (etc / "default/grub").write_text(
        "GRUB_DEFAULT=0\n"
        'GRUB_CMDLINE_LINUX_DEFAULT="nvidia-drm.modeset=1 nvidia-drm.fbdev=1"\n'
        'GRUB_CMDLINE_LINUX=""\n')
    (etc / "grub.d").mkdir()
    for gen in ("00_header", "10_linux"):
        (etc / "grub.d" / gen).write_text("#!/bin/sh\nexit 0\n")
        (etc / "grub.d" / gen).chmod(0o755)
    (etc / "grub.d/README").write_text("not a generator\n")
    (etc / "modprobe.d").mkdir()
    (etc / "modprobe.d/blacklist.conf").write_text("blacklist nouveau\n")
    (fe.root / "sys/module/usb_storage/parameters").mkdir(parents=True)
    (fe.root / "sys/module/usb_storage/parameters/quirks").write_text("\n")
    fake_sysfs.gen_grub_cfg(fe.root)
    (etc / "default/grub").chmod(0o644)   # whatever the runner's umask
    live = fe.root / "data/services/backup/scripts/backup.sh"
    live.parent.mkdir(parents=True)
    live.write_text(FAKE_OLD_BACKUP)
    live.chmod(0o750)
    fe.env["BDR_PRE_HASH"] = sha256(FAKE_OLD_BACKUP)
    # The repo checkout is owned by whoever runs the tests; as the "sudo user"
    # that owner is trusted, exactly as kgale's own clone is on office2.
    # The setup script runs from a copy of the checkout under tmp_path, so the
    # trust checks see a known tree whatever the CI runner's home looks like.
    # The GRUB trust checks walk every directory up to /: keep the test's own
    # directories closed whatever the runner's umask.
    for d in (tmp_path, fe.root, tmp_path / "fakebin", tmp_path / "sandbox"):
        d.chmod(0o755)
    for d in (fe.root / "etc").rglob("*"):
        if d.is_dir():
            d.chmod(0o755)
    (fe.root / "etc").chmod(0o755)
    fe.script = copy_checkout(tmp_path / "checkout")
    fe.env["SUDO_USER"] = pwd.getpwuid(fe.script.stat().st_uid).pw_name
    yield fe


def copy_checkout(dest: Path) -> Path:
    """The files the setup script reads, copied into a tree under DEST, so
    their modes and ownership can be changed. Returns the copied setup script."""
    rel = [p.relative_to(REPO_ROOT) for p in
           (SETUP_SCRIPT, RECOVER_SCRIPT, SERVICE_UNIT, TIMER_UNIT, RESTIC_SCRIPT)]
    for r in rel:
        (dest / r).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / r, dest / r)
    for d in [dest, *[p for p in dest.rglob("*") if p.is_dir()]]:
        d.chmod(0o755)
    return dest / SETUP_SCRIPT.relative_to(REPO_ROOT)


def setup_mutations(fe: FakeEnv) -> list[list[str]]:
    out = []
    for c in fe.calls():
        if c[0] in SETUP_MUTATING:
            out.append(c)
        elif c[0] == "systemctl" and len(c) > 1 and c[1] in SETUP_MUTATING_SYSTEMCTL:
            out.append(c)
    return out


def sleep_states(fe: FakeEnv) -> list[str]:
    f = fe.state / "sleep-states"
    return f.read_text().split() if f.exists() else []
