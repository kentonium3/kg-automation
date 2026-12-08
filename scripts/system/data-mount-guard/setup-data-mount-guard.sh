#!/usr/bin/env bash
# setup-data-mount-guard.sh — TIER 0 (kentonium3/kg-automation#1196).
# Kent runs this on office2 as kgale, from a checkout of this repo that only he
# can write (a fresh clone at the reviewed commit; never /home/claude/kg-automation),
# with the data disk mounted at /data:
#
#   sudo bash scripts/system/data-mount-guard/setup-data-mount-guard.sh [--dry-run]
#   sudo bash scripts/system/data-mount-guard/setup-data-mount-guard.sh --uninstall [--dry-run]
#
# Installs the data-mount guard:
#   - the write guard: `chattr +i` on the UNDERLYING root-fs /data directory,
#     the one the data disk is mounted over. While the disk is unmounted nothing,
#     root included, can create entries in it (EPERM); mounting over it is
#     unaffected. The directory is reached through a private, non-recursive
#     bind mount of / under /run (`mount --bind --make-private / <bind>`): a
#     non-recursive bind shows the root filesystem only, so <bind>/data is the
#     underlying directory even while the data disk is mounted. --make-private
#     stops later mount events under / (a data.mount start, say) propagating
#     into the bind. util-linux >= 2.23 applies the propagation flag with a
#     second mount(2) call after the bind. Before ANY attribute change it checks
#     that `stat -c %d <bind>/data` equals `stat -c %d /` and that <bind>/data
#     is a directory, not a symlink: otherwise it would be about to make the
#     data disk's own root immutable. The bind is always unmounted and its
#     directory removed (EXIT/INT/TERM trap), and as soon as the attribute step
#     is done;
#   - the docker hold: docker-data-mount.conf as
#     /etc/systemd/system/docker.service.d/10-data-mount.conf (root:root 0644):
#     RequiresMountsFor=/data and BindsTo=data.mount. Then daemon-reload
#     (always) and a read-back of `systemctl show docker.service`.
# Install also requires /data to be mounted now, and the underlying directory
# to be empty (otherwise it lists up to 10 entries and points at the
# 2026-12-07 cleanup in docs/runbooks/office2-os-maintenance.md).
# It never restarts docker, never edits fstab and never touches the mounted
# data disk. It ends by printing the manual security-baseline reset: this is an
# out-of-band change. If it fails after a change already succeeded (chattr done,
# install failed, say), the EXIT trap prints "partial install/uninstall", the
# rerun hint and the same baseline reset.
#
# --uninstall: works whether or not /data is mounted (the outage case).
# Opens and verifies the bind first (so a wrong bind stops it before anything
# changes), removes the drop-in, daemon-reload, checks docker.service's
# DropInPaths no longer lists it, then `chattr -i` through the verified bind and
# reads it back.
#
# Before anything changes it checks: root; the tools exist; the checkout is
# trusted (this script, the drop-in, and every directory up to /, owned by root
# or the sudo user, not world-writable unless a root-owned sticky directory,
# not group-writable unless the group is the owner's private group with no
# other members and no other account's primary group, no ACL naming another
# user or group when getfacl exists, sources not symlinks, not reached through
# a symlinked directory, not under /home/claude). Every change prints itself
# first and guards on current state, so a re-run changes nothing.
# --dry-run prints the steps and changes nothing (no bind either).
#
# Test seam: with DMG_TEST_MODE=1, DMG_ROOT re-roots every path (/, /data,
# /run, /etc/systemd/system). DMG_ROOT set without DMG_TEST_MODE=1 is refused.
# Agents never run this script: they author and test it against fakes
# (tests/system/data_mount_guard/).
set -euo pipefail

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }
say() { printf '==> %s\n' "$*"; }

if [[ ${DMG_TEST_MODE:-} != 1 && -n ${DMG_ROOT:-} ]]; then
  die "DMG_ROOT is a test seam and needs DMG_TEST_MODE=1; refusing to run with it set (unset it, and use plain sudo, which resets the environment)"
fi

ROOT=${DMG_ROOT:-/}
ROOT=${ROOT%/}
ROOT_FS=${ROOT:-/}

SELF=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)/$(basename "${BASH_SOURCE[0]}")
SCRIPT_DIR=${SELF%/*}
LOGICAL_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -L)
DROPIN_SRC="$SCRIPT_DIR/docker-data-mount.conf"
REQUIRED_TOOLS=(chattr lsattr findmnt mount umount stat systemctl install)

DATA="$ROOT/data"
RUN_DIR="$ROOT/run"
DROPIN="$ROOT/etc/systemd/system/docker.service.d/10-data-mount.conf"

DRY_RUN=0
UNINSTALL=0
CHANGED=0
BIND=""

usage() {
  cat <<EOF
usage: sudo bash $(basename "$0") [--dry-run]
       sudo bash $(basename "$0") --uninstall [--dry-run]
EOF
}

# Print a mutating command, then run it (or not, under --dry-run). CHANGED is
# set only once the command has succeeded (set -e exits before it otherwise),
# so the EXIT trap knows whether an out-of-band change is in place.
run() {
  if [[ $DRY_RUN == 1 ]]; then
    printf 'DRY-RUN: would run:'; printf ' %q' "$@"; printf '\n'
    return 0
  fi
  printf '+'; printf ' %q' "$@"; printf '\n'
  "$@"
  CHANGED=1
}

# --- checkout trust (copied from setup-backup-drive-recovery.sh, #1181) ----------

# True if GROUP (gid GID) is OWNER's private group: same name, no listed
# members, and no other account has it as its primary group.
private_group() {  # owner group gid
  local entry members others
  [[ $2 == "$1" ]] || return 1
  entry=$(getent group "$2" 2>/dev/null) || { PRIVATE_WHY="getent cannot look up group $2"; return 1; }
  members=${entry##*:}
  if [[ -n $members ]]; then PRIVATE_WHY="group $2 has other members ($members)"; return 1; fi
  others=$(getent passwd 2>/dev/null | awk -F: -v g="$3" -v o="$1" '$4 == g && $1 != o { printf "%s ", $1 }')
  if [[ -n $others ]]; then PRIVATE_WHY="group $2 is also the primary group of ${others% }"; return 1; fi
  return 0
}

ACL_NOTE_DONE=0
# Refuse PATH if an ACL grants a named user or group access. Without getfacl
# only the mode bits can be checked; say so once.
check_acl() {
  local out
  if ! command -v getfacl >/dev/null 2>&1; then
    if [[ $ACL_NOTE_DONE == 0 ]]; then
      say "getfacl not found (package acl): checking mode bits only, not ACLs"
      ACL_NOTE_DONE=1
    fi
    return 0
  fi
  out=$(getfacl -c -p --skip-base -- "$1" 2>/dev/null) || die "getfacl failed on $1"
  if grep -Eq '^(default:)?(user|group):[^:]+:' <<<"$out"; then
    die "$1 has an ACL granting a named user or group access; refusing to install from it"
  fi
}

# PATH must be safe for root to install from: owned by root or the sudo user;
# not world-writable (except a root-owned sticky directory such as /tmp); not
# group-writable unless the group is the owner's private group; no ACL naming
# another user or group.
check_trusted() {
  local path=$1 owner group gid mode trusted=${SUDO_USER:-root}
  read -r owner group gid mode < <(stat -c '%U %G %g %a' -- "$path") || die "cannot stat $path"
  [[ $owner == root || $owner == "$trusted" ]] \
    || die "$path is owned by $owner, not root or $trusted; install from a checkout only you can write (a fresh clone at the reviewed commit)"
  if (( (8#$mode & 8#002) != 0 )); then
    [[ -d $path && $owner == root && $(( 8#$mode & 8#1000 )) -ne 0 ]] \
      || die "$path is world-writable; refusing to install from it"
  fi
  if (( (8#$mode & 8#020) != 0 )) \
      && ! [[ -d $path && $owner == root && $(( 8#$mode & 8#1000 )) -ne 0 ]]; then
    PRIVATE_WHY="it is not $owner's private group"
    private_group "$owner" "$group" "$gid" \
      || die "$path is group-writable by group $group, and $PRIVATE_WHY; refusing to install from it"
  fi
  check_acl "$path"
}

check_checkout() {
  local f d p
  for p in "$LOGICAL_DIR" "$SCRIPT_DIR"; do
    case "$p/" in
      /home/claude/*|"$ROOT/home/claude/"*)
        die "$p is under /home/claude (claude's checkout); install from a checkout only you can write" ;;
    esac
  done
  d=$LOGICAL_DIR
  while [[ $d != / ]]; do
    [[ -L $d ]] && die "the checkout is reached through a symlink ($d); run it from the real path"
    d=$(dirname -- "$d")
  done
  for f in "$SELF" "$DROPIN_SRC"; do
    [[ -L $f ]] && die "$f is a symlink; refusing to install from it"
    [[ -f $f ]] || die "source missing: $f"
    check_trusted "$f"
  done
  d=$SCRIPT_DIR
  while :; do
    check_trusted "$d"
    [[ $d == / ]] && break
    d=$(dirname -- "$d")
  done
}

check_tools() {
  local t missing=()
  for t in "${REQUIRED_TOOLS[@]}"; do
    command -v "$t" >/dev/null 2>&1 || missing+=("$t")
  done
  if [[ ${#missing[@]} -gt 0 ]]; then
    die "required tool(s) not found: ${missing[*]} (chattr, lsattr: e2fsprogs; findmnt, mount, umount: util-linux; stat, install: coreutils; systemctl: systemd)"
  fi
}

# --- the bind of / -----------------------------------------------------------------

# Unmount the bind (if mounted) and remove its directory. Failures are
# reported, never fatal: the caller's exit status is what matters.
cleanup() {
  [[ -n $BIND ]] || return 0
  if findmnt --mountpoint "$BIND" >/dev/null 2>&1; then
    printf '+ umount %q\n' "$BIND"
    if ! umount "$BIND"; then
      warn "could not unmount the bind $BIND; unmount it by hand: umount $BIND && rmdir $BIND"
      BIND=""
      return 0
    fi
  fi
  rmdir -- "$BIND" 2>/dev/null || warn "could not remove the directory $BIND"
  BIND=""
}

# On a failed exit after something already changed, the out-of-band change is
# in place: say so, and print the MANUAL baseline reset (the success paths print
# it themselves and exit 0).
on_exit() {
  local rc=$?
  trap - EXIT
  cleanup
  if [[ $rc != 0 && $CHANGED == 1 ]]; then
    local what=install
    [[ $UNINSTALL == 1 ]] && what=uninstall
    {
      printf '\nERROR: partial %s: some changes were made before the failure above (exit %s).\n' "$what" "$rc"
      printf '    Fix the cause and rerun the same command; it only changes what is not yet done.\n'
      baseline_steps
    } >&2
  fi
  exit "$rc"
}
trap on_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Bind / privately under /run and prove <bind>/data is on the root filesystem.
open_bind() {
  local root_dev bind_dev
  if [[ $DRY_RUN == 1 ]]; then
    say "DRY-RUN: would run: mount --bind --make-private $ROOT_FS $RUN_DIR/data-mount-guard.XXXXXX"
    say "DRY-RUN: would check: <bind>/data is a directory, not a symlink, and stat -c %d <bind>/data equals stat -c %d $ROOT_FS"
    return 0
  fi
  BIND=$(mktemp -d "$RUN_DIR/data-mount-guard.XXXXXX")
  printf '+ mount --bind --make-private %q %q\n' "$ROOT_FS" "$BIND"
  mount --bind --make-private "$ROOT_FS" "$BIND"
  root_dev=$(stat -c %d -- "$ROOT_FS")
  [[ -L $BIND/data ]] && die "$BIND/data is a symlink; refusing to change any attribute through it"
  [[ -d $BIND/data ]] || die "$BIND/data is not a directory; refusing to continue"
  bind_dev=$(stat -c %d -- "$BIND/data")
  [[ $bind_dev == "$root_dev" ]] \
    || die "$BIND/data is on device $bind_dev, not the root filesystem's device $root_dev: the bind shows another filesystem (the data disk?); refusing to change any attribute"
  say "verified: $BIND/data is the underlying directory on the root filesystem (device $root_dev)"
}

is_immutable() {
  local out
  out=$(lsattr -d "$BIND/data") || die "lsattr -d $BIND/data failed"
  [[ ${out%% *} == *i* ]]
}

# --- systemd read-back ----------------------------------------------------------------

SHOW=""
read_docker() {
  printf '+ systemctl show docker.service -p RequiresMountsFor -p BindsTo -p DropInPaths\n'
  SHOW=$(systemctl show docker.service -p RequiresMountsFor -p BindsTo -p DropInPaths) \
    || die "systemctl show docker.service failed"
  printf '%s\n' "$SHOW" | sed 's/^/    /'
}
prop() { awk -v k="$1=" 'index($0, k) == 1 { print substr($0, length(k) + 1); exit }' <<<"$SHOW"; }
has_word() { [[ " $1 " == *" $2 "* ]]; }

baseline_steps() {
  cat <<EOF

==> MANUAL: reset the office2 security baselines.
    This was an out-of-band change (a docker.service drop-in and a file
    attribute on the root filesystem's /data directory).
    Follow docs/runbooks/security-baseline-ops.md: archive the current baselines
    FIRST (some are the only copy of the host state they fingerprint), then reset:
      ssh office2-claude 'rm /data/services/security-monitor/baselines/* && sg docker -c /data/services/security-monitor/scripts/audit.sh'
EOF
}

# --- arguments ------------------------------------------------------------------
for arg in "$@"; do
  case $arg in
    --dry-run) DRY_RUN=1 ;;
    --uninstall) UNINSTALL=1 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

# --- 1. root --------------------------------------------------------------------
say "step 1: require root"
[[ $(id -u) == 0 ]] || die "must run as root: sudo bash $0"
[[ $DRY_RUN == 1 ]] && say "DRY-RUN: no changes will be made"

# --- 2. checks, before anything changes -------------------------------------------
say "step 2: checks (nothing changes until all pass)"
check_tools
check_checkout

if [[ $UNINSTALL == 0 ]]; then
  findmnt --mountpoint "$DATA" >/dev/null 2>&1 \
    || die "$DATA is not a mount point (the data disk is not mounted); install needs it mounted. Mount it first (uninstall works without it)"
  say "$DATA is mounted"

  # --- 3. bind and verify ----------------------------------------------------------
  say "step 3: private bind of $ROOT_FS under $RUN_DIR, then verify the underlying $DATA"
  open_bind
  if [[ $DRY_RUN == 1 ]]; then
    say "DRY-RUN: would check: <bind>/data is empty"
  else
    mapfile -t entries < <(find "$BIND/data" -mindepth 1 -maxdepth 1 -printf '%f\n')
    if [[ ${#entries[@]} -gt 0 ]]; then
      {
        printf 'ERROR: the underlying %s directory (on the root filesystem, under the mount) is not empty: %d entries. Up to 10:\n' \
          "$DATA" "${#entries[@]}"
        printf '    %s\n' "${entries[@]:0:10}"
        printf 'Clean it up first: follow the 2026-12-07 cleanup procedure in docs/runbooks/office2-os-maintenance.md. Nothing was changed.\n'
      } >&2
      exit 1
    fi
    say "the underlying directory is empty"
  fi

  # --- 4. immutable attribute ----------------------------------------------------
  say "step 4: chattr +i on the underlying directory"
  if [[ $DRY_RUN == 1 ]]; then
    say "DRY-RUN: would check lsattr -d <bind>/data, and if i is not set run: chattr +i <bind>/data"
  elif is_immutable; then
    say "already immutable"
  else
    run chattr +i "$BIND/data"
    is_immutable || die "lsattr -d $BIND/data does not show i after chattr +i"
    say "read back: immutable"
  fi
  cleanup

  # --- 5. docker drop-in ------------------------------------------------------------
  say "step 5: $DROPIN"
  if [[ -f $DROPIN && ! -L $DROPIN ]] && cmp -s "$DROPIN_SRC" "$DROPIN" \
      && [[ $(stat -c '%a' -- "$DROPIN") == 644 ]]; then
    say "already current"
  else
    [[ -L $DROPIN ]] && run rm -f -- "$DROPIN"
    run install -D -o root -g root -m 0644 "$DROPIN_SRC" "$DROPIN"
  fi

  # --- 6. daemon-reload and read back ---------------------------------------------
  say "step 6: daemon-reload (always), read back docker.service (docker is NOT restarted)"
  changed_before_reload=$CHANGED
  run systemctl daemon-reload
  CHANGED=$changed_before_reload
  if [[ $DRY_RUN == 1 ]]; then
    say "DRY-RUN: would check: systemctl show docker.service lists /data in RequiresMountsFor and data.mount in BindsTo"
    say "DRY-RUN complete: nothing was changed"
    exit 0
  fi
  read_docker
  if ! has_word "$(prop RequiresMountsFor)" /data || ! has_word "$(prop BindsTo)" data.mount; then
    die "docker.service does not show RequiresMountsFor=/data and BindsTo=data.mount after daemon-reload"
  fi
  say "done. The guard holds from now on; docker picks up the hold at its next start."
  [[ $CHANGED == 1 ]] && baseline_steps
  exit 0
fi

# ================================ uninstall ===================================

# The bind is opened and verified first, so a bind that shows the wrong
# filesystem stops the uninstall before anything has changed.
say "step 3: private bind of $ROOT_FS under $RUN_DIR, then verify the underlying $DATA"
open_bind

say "step 4: remove $DROPIN"
if [[ -e $DROPIN || -L $DROPIN ]]; then
  run rm -f -- "$DROPIN"
else
  say "already absent"
fi

say "step 5: daemon-reload (always), read back docker.service (docker is NOT restarted)"
changed_before_reload=$CHANGED
run systemctl daemon-reload
CHANGED=$changed_before_reload
if [[ $DRY_RUN == 1 ]]; then
  say "DRY-RUN: would check: systemctl show docker.service no longer lists $DROPIN in DropInPaths"
else
  read_docker
  has_word "$(prop DropInPaths)" "$DROPIN" \
    && die "docker.service DropInPaths still lists $DROPIN after daemon-reload; the attribute was left as it is"
  if has_word "$(prop RequiresMountsFor)" /data || has_word "$(prop BindsTo)" data.mount; then
    say "note: docker.service still depends on /data, from another source (not this drop-in); left as it is"
  fi
fi

say "step 6: chattr -i on the underlying directory, through the verified bind"
if [[ $DRY_RUN == 1 ]]; then
  say "DRY-RUN: would check lsattr -d <bind>/data, and if i is set run: chattr -i <bind>/data"
  say "DRY-RUN complete: nothing was changed"
  exit 0
fi
if is_immutable; then
  run chattr -i "$BIND/data"
  is_immutable && die "lsattr -d $BIND/data still shows i after chattr -i"
  say "read back: not immutable"
else
  say "already not immutable"
fi
cleanup

say "uninstall done"
[[ $CHANGED == 1 ]] && baseline_steps
exit 0
