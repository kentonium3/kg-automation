"""Fakes for the #1196 Tier 0 data-mount guard installer.

The installer makes the bare root-fs /data directory immutable (through a
private bind mount of /) and installs a docker.service drop-in. It is Tier 0:
no test runs it against a real host. Every privileged command it calls is
shadowed by a fake on ``PATH`` that records its argv to a log and simulates
just enough state, and every path is re-rooted under ``tmp_path`` with
``DMG_ROOT`` (honoured only with ``DMG_TEST_MODE=1``).
Pattern: tests/system/backup_drive_recovery/conftest.py (#1181).

Simulated state, all under ``FAKE_STATE``:
  mounts       mounted paths, one per line; starts with ``$ROOT/data`` (the
               data disk is mounted). ``findmnt --mountpoint`` answers from it.
  underlying/  what the root fs holds under /data, i.e. what a bind of /
               shows at ``<bind>/data``. The ``mount`` fake copies it there.
  immutable    present while the underlying directory carries ``i``.
  loaded       present while systemd has loaded our drop-in (set by
               ``daemon-reload`` from the drop-in file's presence).
Device ids (``stat -c %d``): / is FAKE_DEV_ROOT, ``<bind>/data`` is
FAKE_DEV_BIND_DATA (defaults to the root device; set it apart to simulate a
bind that shows the data disk).
"""

from __future__ import annotations

import hashlib
import pwd
import shlex
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
DMG_DIR = REPO_ROOT / "scripts" / "system" / "data-mount-guard"
SETUP_SCRIPT = DMG_DIR / "setup-data-mount-guard.sh"
DROPIN_SRC = DMG_DIR / "docker-data-mount.conf"

DROPIN_REL = Path("etc/systemd/system/docker.service.d/10-data-mount.conf")
FSTAB_REL = Path("etc/fstab")
DISK_MARKER_REL = Path("data/services/on-the-data-disk")

REAL_BASH = shutil.which("bash") or "/bin/bash"
REAL_STAT = shutil.which("stat", path="/usr/bin:/bin") or "/usr/bin/stat"

_PRELUDE = r"""#!/usr/bin/env bash
_name=$(basename "$0")
{ printf '%s' "$_name"; for _a in "$@"; do printf ' %q' "$_a"; done; printf '\n'; } >> "$FAKE_LOG"
"""

FAKES: dict[str, str] = {
    "id": r"""
if [[ $1 == -u ]]; then echo "${FAKE_UID:-0}"; exit 0; fi
exit 0
""",
    # getent group NAME -> no members unless FAKE_GROUP_MEMBERS; getent passwd
    # -> only the accounts in FAKE_PASSWD_EXTRA.
    "getent": r"""
case $1 in
  group) echo "$2:x:4242:${FAKE_GROUP_MEMBERS:-}"; exit 0;;
  passwd) [[ -n ${FAKE_PASSWD_EXTRA:-} ]] && printf '%s\n' "$FAKE_PASSWD_EXTRA"; exit 0;;
esac
exit 2
""",
    # mount [opts] SRC DST: a bind of / shows the root fs only, so DST/data is
    # the underlying directory (a copy of FAKE_STATE/underlying).
    "mount": r"""
[[ ${FAKE_MOUNT_FAIL:-} == 1 ]] && { echo "mount: fake failure" >&2; exit 32; }
dst=${!#}
if [[ ${FAKE_BIND_DATA_SYMLINK:-} == 1 ]]; then
  ln -s "$FAKE_STATE/underlying" "$dst/data"
else
  mkdir -p "$dst/data"
  cp -a "$FAKE_STATE/underlying/." "$dst/data/"
fi
echo "$dst" >> "$FAKE_STATE/mounts"
exit 0
""",
    "umount": r"""
dst=${!#}
grep -Fxq -- "$dst" "$FAKE_STATE/mounts" || { echo "umount: $dst: not mounted" >&2; exit 32; }
grep -Fxv -- "$dst" "$FAKE_STATE/mounts" > "$FAKE_STATE/mounts.new" || true
mv "$FAKE_STATE/mounts.new" "$FAKE_STATE/mounts"
/bin/rm -rf -- "$dst/data"
exit 0
""",
    "findmnt": r"""
mp=""
while [[ $# -gt 0 ]]; do
  case $1 in --mountpoint|-M) mp=$2; shift 2;; *) shift;; esac
done
[[ -n $mp ]] || exit 1
mp=${mp%/}
grep -Fxq -- "$mp" "$FAKE_STATE/mounts"
""",
    "stat": r"""
if [[ $1 == -c && $2 == %d ]]; then
  p=$3; [[ $p == -- ]] && p=$4
  p=${p%/}
  if [[ $p == "${DMG_ROOT%/}" ]]; then echo "${FAKE_DEV_ROOT:-2049}"; exit 0; fi
  if [[ $p == "${DMG_ROOT%/}/data" ]]; then echo "${FAKE_DEV_DISK:-2065}"; exit 0; fi
  if [[ $p == */data ]] && grep -Fxq -- "${p%/data}" "$FAKE_STATE/mounts"; then
    echo "${FAKE_DEV_BIND_DATA:-${FAKE_DEV_ROOT:-2049}}"; exit 0
  fi
fi
exec "$FAKE_REAL_STAT" "$@"
""",
    # chattr +i/-i PATH. FAKE_CHATTR_FAIL: exit 1. FAKE_CHATTR_NOOP: succeed
    # without changing anything. FAKE_CHATTR_KILL: SIGTERM the installer.
    "chattr": r"""
[[ ${FAKE_CHATTR_KILL:-} == 1 ]] && kill -TERM "$PPID"
[[ ${FAKE_CHATTR_FAIL:-} == 1 ]] && { echo "chattr: fake failure" >&2; exit 1; }
[[ ${FAKE_CHATTR_NOOP:-} == 1 ]] && exit 0
case $1 in
  +i) touch "$FAKE_STATE/immutable";;
  -i) /bin/rm -f "$FAKE_STATE/immutable";;
  *) exit 1;;
esac
exit 0
""",
    "lsattr": r"""
p=${!#}
if [[ -f $FAKE_STATE/immutable ]]; then echo "----i---------e------- $p"
else echo "--------------e------- $p"; fi
exit 0
""",
    # install [-D] [-o U] [-g G] [-m M] SRC DST; -o/-g dropped (unprivileged).
    # FAKE_INSTALL_FAIL: exit 1 without writing anything.
    "install": r"""
[[ ${FAKE_INSTALL_FAIL:-} == 1 ]] && { echo "install: fake failure" >&2; exit 1; }
D=0; m=""
while [[ $1 == -* ]]; do
  case $1 in -D) D=1; shift;; -o|-g) shift 2;; -m) m=$2; shift 2;; *) shift;; esac
done
src=$1; dst=$2
[[ $D == 1 ]] && mkdir -p "$(dirname "$dst")"
/bin/rm -f -- "$dst"; cp -- "$src" "$dst"; [[ -n $m ]] && chmod "$m" "$dst"
exit 0
""",
    "rm": r"""exec /bin/rm "$@" """,
    # daemon-reload loads the drop-in if its file is present; show reports the
    # loaded state. FAKE_OTHER_DATA_DEP: another source also adds the deps.
    "systemctl": r"""
dropin="${DMG_ROOT%/}/etc/systemd/system/docker.service.d/10-data-mount.conf"
case $1 in
  daemon-reload)
    if [[ -f $dropin && ${FAKE_RELOAD_IGNORES_DROPIN:-} != 1 ]]; then touch "$FAKE_STATE/loaded"
    else /bin/rm -f "$FAKE_STATE/loaded"; fi
    exit 0;;
  show)
    rmf=""; bt=""; dp=""
    [[ -n ${FAKE_OTHER_DATA_DEP:-} ]] && { rmf="/data"; bt="data.mount"; }
    if [[ -f $FAKE_STATE/loaded ]]; then rmf="/data"; bt="data.mount"; dp="$dropin"; fi
    echo "RequiresMountsFor=$rmf"
    echo "BindsTo=$bt"
    echo "DropInPaths=$dp"
    exit 0;;
esac
exit 0
""",
}

#: Commands that change host state (the bind mount itself is temporary and
#: checked separately).
MUTATING = {"chattr", "install", "rm"}
MUTATING_SYSTEMCTL = {"daemon-reload", "enable", "disable", "start", "stop", "restart",
                      "reload", "try-restart", "reload-or-restart", "kill", "mask"}

#: Real tools the installer and the fakes need. PATH = fakebin + this sandbox
#: only, so a tool missing from the fakes is really missing.
SANDBOX_TOOLS = ("bash", "env", "awk", "cmp", "mktemp", "sed", "cat", "dirname", "basename",
                 "grep", "chmod", "mkdir", "rmdir", "head", "tr", "readlink", "realpath",
                 "printf", "true", "false", "wc", "sort", "ls", "touch", "find", "cp", "mv",
                 "ln", "kill", "sleep")


@dataclass
class FakeEnv:
    tmp: Path
    root: Path
    state: Path
    log: Path
    script: Path
    env: dict[str, str] = field(default_factory=dict)

    def run(self, *args: str, script: Path | None = None,
            **extra_env: str) -> subprocess.CompletedProcess[str]:
        env = {**self.env, **extra_env}
        return subprocess.run(
            [REAL_BASH, str(script or self.script), *args],
            check=False, env=env, capture_output=True, text=True, timeout=60,
            cwd=str(self.tmp),
        )

    def calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [shlex.split(line) for line in self.log.read_text().splitlines() if line]

    def calls_to(self, name: str) -> list[list[str]]:
        return [c[1:] for c in self.calls() if c[0] == name]

    def names(self) -> list[str]:
        return [c[0] for c in self.calls()]

    def reset_log(self) -> None:
        self.log.write_text("")

    def mutations(self) -> list[list[str]]:
        out = []
        for c in self.calls():
            if c[0] in MUTATING:
                out.append(c)
            elif c[0] == "systemctl" and len(c) > 1 and c[1] in MUTATING_SYSTEMCTL:
                out.append(c)
        return out

    @property
    def run_dir(self) -> Path:
        return self.root / "run"

    @property
    def underlying(self) -> Path:
        return self.state / "underlying"

    @property
    def dropin(self) -> Path:
        return self.root / DROPIN_REL

    def immutable(self) -> bool:
        return (self.state / "immutable").exists()

    def unmount_data(self) -> None:
        mounts = self.state / "mounts"
        lines = [ln for ln in mounts.read_text().splitlines() if ln != str(self.root / "data")]
        mounts.write_text("".join(f"{ln}\n" for ln in lines))

    def mounted(self) -> list[str]:
        return (self.state / "mounts").read_text().splitlines()


def _sandbox(tmp_path: Path) -> Path:
    sb = tmp_path / "sandbox"
    sb.mkdir()
    for tool in SANDBOX_TOOLS:
        real = shutil.which(tool, path="/usr/bin:/bin")
        if real:
            (sb / tool).symlink_to(real)
    return sb


def copy_checkout(dest: Path) -> Path:
    """The files the installer reads, copied into a tree under DEST so their
    modes and ownership can be changed. Returns the copied installer."""
    for src in (SETUP_SCRIPT, DROPIN_SRC):
        rel = src.relative_to(REPO_ROOT)
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest / rel)
    for d in [dest, *[p for p in dest.rglob("*") if p.is_dir()]]:
        d.chmod(0o755)
    return dest / SETUP_SCRIPT.relative_to(REPO_ROOT)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_never(fe: FakeEnv, fstab_hash: str, disk_hash: str) -> None:
    """The contract's "Never" list, checked after every test: no docker
    restart (no systemctl verb but daemon-reload/show), fstab untouched, the
    mounted data disk untouched, chattr only through a bind under /run, and no
    bind left behind."""
    for c in fe.calls_to("systemctl"):
        assert c and c[0] in {"daemon-reload", "show"}, f"unexpected systemctl call: {c}"
    assert sha256(fe.root / FSTAB_REL) == fstab_hash, "fstab was modified"
    assert sha256(fe.root / DISK_MARKER_REL) == disk_hash, "the mounted data disk was touched"
    for c in fe.calls_to("chattr"):
        assert c[-1].startswith(str(fe.run_dir / "data-mount-guard.")), f"chattr outside bind: {c}"
    for c in fe.calls_to("mount"):
        assert c[-1] != str(fe.root / "data"), f"mount over /data: {c}"
    assert list(fe.run_dir.glob("data-mount-guard.*")) == [], "bind directory left behind"
    assert not [m for m in fe.mounted() if m.startswith(str(fe.run_dir))], "bind left mounted"


@pytest.fixture
def host(tmp_path: Path) -> Iterator[FakeEnv]:
    """office2 with the data disk mounted at /data and an empty underlying
    directory: the state the installer expects."""
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir()
    for name, body in FAKES.items():
        f = bin_dir / name
        f.write_text(_PRELUDE + body + "\n")
        f.chmod(0o755)
    state = tmp_path / "fakestate"
    (state / "underlying").mkdir(parents=True)
    root = tmp_path / "root"
    (root / "run").mkdir(parents=True)
    (root / "etc/systemd/system").mkdir(parents=True)
    (root / FSTAB_REL).write_text("UUID=2debdf21-0000 /data ext4 defaults 0 2\n")
    (root / DISK_MARKER_REL).parent.mkdir(parents=True)
    (root / DISK_MARKER_REL).write_text("data disk content\n")
    (state / "mounts").write_text(f"{root / 'data'}\n")
    log = tmp_path / "calls.log"
    log.write_text("")
    (tmp_path / "home").mkdir()
    script = copy_checkout(tmp_path / "checkout")
    env = {
        "PATH": f"{bin_dir}:{_sandbox(tmp_path)}",
        "HOME": str(tmp_path / "home"),
        "LANG": "C.UTF-8",
        "FAKE_LOG": str(log),
        "FAKE_STATE": str(state),
        "FAKE_REAL_STAT": REAL_STAT,
        "DMG_TEST_MODE": "1",
        "DMG_ROOT": str(root),
        # The checkout's owner is the "sudo user", as kgale's clone is on office2.
        "SUDO_USER": pwd.getpwuid(script.stat().st_uid).pw_name,
    }
    fe = FakeEnv(tmp=tmp_path, root=root, state=state, log=log, script=script, env=env)
    fstab_hash = sha256(root / FSTAB_REL)
    disk_hash = sha256(root / DISK_MARKER_REL)
    yield fe
    assert_never(fe, fstab_hash, disk_hash)
