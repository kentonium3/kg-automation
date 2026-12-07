"""Shared fakes for the office4 backup access scripts (WP03).

None of these scripts may ever touch a real host from the test suite: they are
Tier 0 (office2 account + sshd) or change kgale's office4 SSH config. Every
system command they call is shadowed by a fake on ``PATH`` that records its
argv to a log, and every filesystem path is rooted under ``tmp_path``.

The fakes keep a tiny ownership/mode store (``meta/``) so that the scripts'
state guards (``stat``, ``find``, ``id``) see the effect of earlier ``chown``,
``chmod``, ``install`` and ``useradd`` calls. That is what lets an idempotency
test assert the second run records no mutation.
"""

from __future__ import annotations

import shlex
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
ACCESS_DIR = REPO_ROOT / "scripts" / "office2" / "office4-backup-access"
DROPIN = ACCESS_DIR / "20-office4-backup.conf"
SETUP_SCRIPT = ACCESS_DIR / "setup-office4-backup-account.sh"
VERIFY_SCRIPT = ACCESS_DIR / "verify-office4-backup-access.sh"
INSTALL_SCRIPT = REPO_ROOT / "scripts" / "office4" / "backup" / "install-office4-backup.sh"

REAL_BASH = shutil.which("bash") or "/bin/bash"
#: The real OpenSSH client, used ONLY for ``ssh -G -F <tmp config>``, which
#: prints the effective client config and never connects (installer, F5).
REAL_SSH = shutil.which("ssh")

# A syntactically valid ed25519 public key line (68 base64 chars, ed25519 blob
# prefix). Generated once for the fixtures; it grants nothing anywhere.
VALID_KEY = (
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFZZ0Ln8Y1Yh0n1Qm0yQxJ3d7pS5cJm8k0p9r2s3t4u5"
    " office4-backup"
)

# Shared prelude: every fake logs `name argv…` (shell-quoted) to $FAKE_LOG.
_PRELUDE = r"""#!/usr/bin/env bash
_name=$(basename "$0")
{ printf '%s' "$_name"; for _a in "$@"; do printf ' %q' "$_a"; done; printf '\n'; } >> "$FAKE_LOG"
_meta_key() { printf '%s' "$1" | sed 's#/#%#g'; }
_meta_get() { local f="$FAKE_META/$(_meta_key "$1")"; [[ -f $f ]] && cat "$f"; }
_meta_set() {  # path owner group mode ("-" keeps the old value)
  local cur o g m; cur=$(_meta_get "$1"); read -r o g m <<<"${cur:-? ? ?}"
  [[ $2 != - ]] && o=$2; [[ $3 != - ]] && g=$3; [[ $4 != - ]] && m=$4
  printf '%s %s %s\n' "$o" "$g" "$m" > "$FAKE_META/$(_meta_key "$1")"
}
"""

# Fakes for the office2 setup script.
SETUP_FAKES: dict[str, str] = {
    "id": r"""
if [[ $1 == -u ]]; then echo "${FAKE_UID:-0}"; exit 0; fi
[[ -f "$FAKE_STATE/user-$1" ]] && { echo "uid=999($1)"; exit 0; }
echo "id: '$1': no such user" >&2; exit 1
""",
    "useradd": r"""
user=${*: -1}; home=""
while [[ $# -gt 0 ]]; do [[ $1 == --home-dir ]] && home=$2; shift; done
touch "$FAKE_STATE/user-$user"
if [[ -n $home ]]; then mkdir -p "$home"; _meta_set "$home" "$user" "$user" 750; fi
exit 0
""",
    # #1181: the mount check is `findmnt -n -t ext4 --mountpoint PATH`.
    # FAKE_MOUNT_RC != 0: nothing mounted. FAKE_MOUNT_FSTYPE: what is mounted
    # ("autofs" models a bare x-systemd.automount trigger).
    "findmnt": r"""
[[ ${FAKE_MOUNT_RC:-0} == 0 ]] || exit 1
want=""; while [[ $# -gt 0 ]]; do [[ $1 == -t ]] && { want=$2; shift; }; shift; done
have=${FAKE_MOUNT_FSTYPE:-ext4}
[[ -z $want || $want == "$have" ]] || exit 1
echo "/mnt/backups /dev/sdc1 $have rw"
""",
    "chown": r"""
rec=0; [[ $1 == -R ]] && { rec=1; shift; }
spec=$1; shift; o=${spec%%:*}; g=-; [[ $spec == *:* ]] && g=${spec#*:}
for p in "$@"; do _meta_set "$p" "$o" "$g" -; if [[ $rec == 1 ]]; then touch "$FAKE_STATE/chownR-$(_meta_key "$p")"; fi; done
exit 0
""",
    "chmod": r"""
m=$1; shift; for p in "$@"; do _meta_set "$p" - - "${m#0}"; done
""",
    "install": r"""
d=0; o=-; g=-; m=-
while [[ $1 == -* ]]; do
  case $1 in -d) d=1; shift;; -o) o=$2; shift 2;; -g) g=$2; shift 2;; -m) m=${2#0}; shift 2;; *) shift;; esac
done
if [[ $d == 1 ]]; then for p in "$@"; do mkdir -p "$p"; _meta_set "$p" "$o" "$g" "$m"; done; exit 0; fi
src=$1; dst=$2; [[ -d $dst ]] && dst="${dst%/}/$(basename "$src")"
cp "$src" "$dst"; _meta_set "$dst" "$o" "$g" "$m"
""",
    "stat": r"""
# Only the form the scripts use: stat -c '%U:%G %a' PATH
p=${*: -1}; cur=$(_meta_get "$p"); [[ -e $p ]] || exit 1
read -r o g m <<<"${cur:-unknown unknown 0}"; printf '%s:%s %s\n' "$o" "$g" "$m"
""",
    "find": r"""
# Only: find PATH ( ! -user U -o ! -group G ) -print -quit — report the top path
# until a `chown -R` has been recorded for it.
p=$1; [[ -f "$FAKE_STATE/chownR-$(_meta_key "$p")" ]] || printf '%s\n' "$p"
""",
    "mv": r"""exec /bin/mv "$@" """,
    "sshd": r"""
if [[ $1 == -t ]]; then exit "${FAKE_SSHD_T_RC:-0}"; fi
if [[ $1 == -T ]]; then
  if [[ -n ${FAKE_SSHD_TT_OUT:-} ]]; then printf '%s\n' "$FAKE_SSHD_TT_OUT"
  else printf 'permittty no\nchrootdirectory /mnt/backups/office4\nforcecommand internal-sftp -u 0027\n'; fi
  exit 0
fi
exit 0
""",
    "systemctl": r"""
[[ $1 == is-active ]] && exit "${FAKE_SSH_ACTIVE_RC:-0}"
exit 0
""",
}

# Fakes for the office4-side verifier: office2's jail is simulated under
# $FAKE_STATE/remote ({repo,state}). FAKE_FAIL_CHECK=N makes check N's
# security property break the way a misconfigured server would.
VERIFY_FAKES: dict[str, str] = {
    "sftp": r"""
R="$FAKE_STATE/remote"; host=""; batch=-
while [[ $# -gt 0 ]]; do case $1 in -b) batch=$2; shift 2;; -o) shift 2;; -*) shift;; *) host=$1; shift;; esac; done
[[ ${FAKE_UNREACHABLE:-0} == 1 ]] && { echo "ssh: connect to host $host port 22: No route to host" >&2; exit 255; }
fail=${FAKE_FAIL_CHECK:-0}
[[ $batch == - ]] && batch=/dev/stdin
while IFS= read -r line; do
  [[ -z $line ]] && continue
  echo "sftp> $line"; tol=0; [[ $line == -* ]] && { tol=1; line=${line#-}; }
  set -- $line; rc=0
  case $1 in
    pwd) if [[ $fail == 4 ]]; then echo "Remote working directory: /mnt/backups"; else echo "Remote working directory: /"; fi;;
    cd) ;;
    ls)
      shift; [[ $1 == -1 ]] && shift; t=${1:-/}
      if [[ $t == / ]]; then ls -1 "$R"; [[ $fail == 1 ]] && echo lost+found
      elif [[ $t == /mnt ]]; then if [[ $fail == 5 ]]; then echo backups; else echo "Can't ls: \"/mnt\" not found" >&2; rc=1; fi
      elif [[ -e $R$t ]]; then echo "$t"; else echo "Can't ls: \"$t\" not found" >&2; rc=1; fi;;
    put) cp "$2" "$R$3"; if [[ $fail == 7 ]]; then echo 644 > "$R$3.mode"; else echo 640 > "$R$3.mode"; fi;;
    rm) if [[ -e $R$2 ]]; then rm -f "$R$2" "$R$2.mode"; else echo "rm: $2 not found" >&2; rc=1; fi;;
    *) rc=1;;
  esac
  [[ $rc != 0 && $tol == 0 ]] && exit 1
done < "$batch"
exit 0
""",
    "ssh": r"""
R="$FAKE_STATE/remote"; host=""; tt=0; W=""
while [[ $# -gt 0 && -z $host ]]; do
  case $1 in -o|-i|-p|-l) shift 2;; -W) W=$2; shift 2;; -tt|-t) tt=1; shift;; -*) shift;; *) host=$1; shift;; esac
done
cmd="$*"; fail=${FAKE_FAIL_CHECK:-0}
if [[ $host == "${O4B_SFTP_HOST:-office2-backup}" ]]; then
  if [[ -n $W ]]; then
    if [[ $fail == 6 ]]; then echo "SSH-2.0-OpenSSH_9.6"; exit 0; fi
    case ${FAKE_FORWARD_MODE:-prohibited} in
      refused) echo "channel 0: open failed: connect failed: Connection refused" >&2
               echo "stdio forwarding failed" >&2; exit 255;;
      auth) echo "office4-backup@192.168.1.158: Permission denied (publickey)." >&2; exit 255;;
      transport) echo "ssh: connect to host 192.168.1.158 port 22: Connection timed out" >&2; exit 255;;
    esac
    echo "channel 0: open failed: administratively prohibited: open failed" >&2; exit 255
  fi
  if [[ $tt == 1 ]]; then
    if [[ $fail == 3 ]]; then bash 2>&1; exit 0; fi
    cat >/dev/null; echo "PTY allocation request failed on channel 0" >&2; exit 1
  fi
  if [[ $fail == 2 ]]; then set -- $cmd; [[ $1 == touch ]] && touch "$R$2"; exit 0; fi
  # 2u: commands run, but OUTSIDE the chroot: only the real path exists.
  if [[ $fail == 2u ]]; then
    set -- $cmd; [[ $1 == touch ]] || exit 1
    p=${2#/mnt/backups/office4}; [[ $p != "$2" ]] || exit 1
    touch "$R$p"; exit 0
  fi
  cat >/dev/null 2>&1 || true; exit 1
fi
# The agent account: a real shell, so map the jail's absolute path.
set -- $cmd
map() { local p=$1; p=${p#/mnt/backups/office4}; printf '%s' "$R$p"; }
case $1 in
  cat) cat "$(map "$2")";;
  stat) cat "$(map "${*: -1}").mode";;
  test)
    if [[ $3 == /mnt/backups/restic-repo ]]; then [[ $fail == 8 ]] && exit 1; exit 0; fi
    [[ -e $(map "$3") ]];;
  ssh-keygen) printf '%s\n' "${FAKE_REMOTE_FP_LINE:-}"; [[ -n ${FAKE_REMOTE_FP_LINE:-} ]];;
  *) exit 127;;
esac
""",
}

# Fakes for the office4 installer (kgale, no sudo).
INSTALL_FAKES: dict[str, str] = {
    # `ssh -G` is delegated to the real client (it only parses the -F config,
    # first match wins) unless FAKE_SSH_G_OUT forces a mismatching answer;
    # every other ssh call is the verifier fake.
    "ssh": r"""
for _a in "$@"; do
  if [[ $_a == -G ]]; then
    if [[ -n ${FAKE_SSH_G_OUT:-} ]]; then printf '%s\n' "$FAKE_SSH_G_OUT"; exit 0; fi
    [[ -n ${REAL_SSH:-} ]] || { echo "fake ssh: no real ssh for -G" >&2; exit 127; }
    exec "$REAL_SSH" "$@"
  fi
done
""" + VERIFY_FAKES["ssh"],
    "id": r"""
if [[ $1 == -u ]]; then echo "${FAKE_UID:-1000}"; exit 0; fi
exit 0
""",
    "ssh-keygen": r"""
if [[ $1 == -F ]]; then printf '%s\n' "${FAKE_LOCAL_FP_OUT:-}"; [[ -n ${FAKE_LOCAL_FP_OUT:-} ]]; exit; fi
out=""; while [[ $# -gt 0 ]]; do [[ $1 == -f ]] && out=$2; shift; done
printf 'FAKE-PRIVATE\n' > "$out"; chmod 600 "$out"
printf 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5FAKEFAKEFAKE office4-backup\n' > "$out.pub"
""",
    "systemctl": r"""exit 0""",
}

# Commands that change host state. A second, idempotent run must record none.
MUTATING = {"useradd", "chown", "chmod", "install", "mv"}


@dataclass
class FakeEnv:
    """A tmp root with fakes on PATH; runs a script and reads the call log."""

    tmp: Path
    bin_dir: Path
    log: Path
    env: dict[str, str] = field(default_factory=dict)

    def run(self, script: Path, *args: str, stdin: str | None = None,
            **extra_env: str) -> subprocess.CompletedProcess[str]:
        env = {**self.env, **extra_env}
        return subprocess.run(
            [REAL_BASH, str(script), *args],
            check=False, env=env, input=stdin, capture_output=True, text=True, timeout=60,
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
    meta = state / "meta"
    meta.mkdir(parents=True)
    log = tmp_path / "calls.log"
    log.write_text("")
    for name, body in fakes.items():
        f = bin_dir / name
        f.write_text(_PRELUDE + body + "\n")
        f.chmod(0o755)
    env = {
        "PATH": f"{bin_dir}:/usr/bin:/bin",
        "HOME": str(tmp_path / "home"),
        "LANG": "C.UTF-8",
        "FAKE_LOG": str(log),
        "FAKE_STATE": str(state),
        "FAKE_META": str(meta),
        "REAL_SSH": REAL_SSH or "",
    }
    (tmp_path / "home").mkdir()
    return FakeEnv(tmp=tmp_path, bin_dir=bin_dir, log=log, env=env)


@pytest.fixture
def office2(tmp_path: Path) -> Iterator[FakeEnv]:
    """An office2-shaped tmp root for the setup script, with fakes on PATH."""
    root = tmp_path / "root"
    (root / "mnt" / "backups").mkdir(parents=True)
    (root / "etc" / "ssh" / "sshd_config.d").mkdir(parents=True)
    (root / "home").mkdir()
    fe = make_fake_env(tmp_path, SETUP_FAKES)
    fe.env["O4B_ROOT"] = str(root)
    yield fe


@pytest.fixture
def office4_verify(tmp_path: Path) -> Iterator[FakeEnv]:
    """office4 with fake ssh/sftp reaching a simulated office2 jail."""
    fe = make_fake_env(tmp_path, VERIFY_FAKES)
    remote = tmp_path / "fakestate" / "remote"
    (remote / "repo").mkdir(parents=True)
    (remote / "state").mkdir()
    yield fe


def mutations(fe: FakeEnv) -> list[list[str]]:
    return [c for c in fe.calls() if c[0] in MUTATING]

