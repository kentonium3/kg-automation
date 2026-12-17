#!/usr/bin/env bash
# setup-backup-drive-recovery.sh — TIER 0 (kentonium3/kg-automation#1181).
# Kent runs this on office2 as kgale, from a checkout of this repo that only he
# can write (a fresh clone at the reviewed commit; never /home/claude/kg-automation),
# with the backup drive mounted:
#
#   sudo bash scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh [--dry-run]
#   sudo bash scripts/system/backup-drive-recovery/setup-backup-drive-recovery.sh --uninstall [--dry-run]
#
# Installs the backup-drive boot recovery:
#   - backup-drive-recover.sh as a root-owned COPY at /usr/local/sbin/backup-drive-recover
#     (never a symlink: root must not execute a file a non-root user can edit);
#   - backup-drive-recover.{service,timer} into /etc/systemd/system;
#   - the status directory /var/lib/backup-drive-recover;
#   - the updated backup.sh (scripts/office2/restic-backup.sh, whose mount check
#     now requires a real ext4 mount), only if the live copy is byte-for-byte
#     the pre-#1181 version; the previous copy is kept as backup.sh.pre-1181;
#   - the fstab change: one exact line gains x-systemd.automount and a 10 s
#     device timeout. A snapshot goes to /etc/fstab.pre-1181 (fallback only).
#     `findmnt --verify` must report no more errors after the edit than before;
#     otherwise the line is put back.
#     The automount is NOT activated over the live mount; it applies from the
#     next boot;
#   - daemon-reload (always), a check that mnt-backups.automount was generated, then
#     `enable --now` the timer (enable alone would leave tonight's 03:45 run
#     unarmed). On a host up for more than 5 minutes the OnStartupSec trigger
#     has already passed, so the service runs at once: with the drive mounted
#     that is the `already_mounted` no-op.
#   - (#1242) the boot quirk, a separately guarded section that runs LAST, after the
#     recover script is in place: /etc/default/grub.d/99-backup-drive-boot-quirk.cfg
#     appends usb-storage.quirks=1058:2625:ui to GRUB_CMDLINE_LINUX_DEFAULT, so
#     neither usb-storage nor uas binds the drive during the kernel boot (a wedged
#     scan at enumeration blocked pid 1 for minutes). The recover script's rung 0
#     releases it once userspace is up. The section is transactional: the drop-in
#     carries an ownership marker (a drop-in without it is refused); the old
#     drop-in and /boot/grub/grub.cfg are snapshotted (*.pre-1242); update-grub
#     runs; every non-recovery `linux` line of the new grub.cfg must carry the
#     token and keep the nvidia-drm.* parameters the old one had; if update-grub
#     or that check fails, or the run is interrupted, the drop-in and grub.cfg
#     are put back and the script exits non-zero. It refuses when any other
#     usb-storage quirks option exists (modprobe.d, /etc/default/grub, another
#     drop-in) or the quirks string would pass 128 bytes. Recovery-mode entries
#     do not get the token. The quirk takes effect at the next reboot.
#     Before either direction regenerates grub.cfg (and before any change) it
#     checks the root-executed GRUB inputs: /etc/default/grub, every file in
#     /etc/default/grub.d, every executable in /etc/grub.d, and the resolved
#     update-grub and grub-mkconfig. Each, after resolving symlinks, must be a
#     regular file (a symlink is refused outright) owned by root, not group- or
#     world-writable, with no ACL naming another user or group (getfacl
#     permitting), and so is every directory above its real path, up to /: update-grub sources and
#     runs them as root, and a rollback cannot undo that.
# It ends by printing the manual security-baseline reset: a new enabled system
# unit drifts enabled-services.txt, and this install is out-of-band. (The GRUB
# section alone adds no unit and prescribes no baseline reset.)
#
# --uninstall: a full uninstall: the recover script is removed too. The RUNNING
# kernel keeps usb-storage.quirks on its command line until the next reboot (a
# usb_storage reload in this boot would hold the drive again, and nothing would
# then release it): reboot after an uninstall. Uninstall clears the entry from the
# running quirks and re-probes the drive, which is what frees it for now.
# Order: first the GRUB section (remove the drop-in, update-grub, verify the
# token is gone from every linux line, roll back on failure), then clears our
# entry from the running usb-storage quirks and re-probes the drive's unbound
# interfaces; then disables the timer, always stops the recovery service (a
# running oneshot is `activating`) and waits up to 60 s for it to be inactive
# or failed, refusing otherwise, removes the units and the runtime script, puts the
# fstab line back (byte-exact check) and always runs daemon-reload. backup.sh
# is LEFT AS IT IS: its real-mount check is correct with or without the
# automount (backup.sh.pre-1181 is kept). An automount already active stays so
# until the next reboot. The status directory is kept.
#
# Before anything changes it checks: the tools the runtime script needs exist;
# the checkout is trusted (every source file, the script itself, and every
# directory up to /, owned by root or the sudo user, not world-writable unless
# a root-owned sticky directory, not group-writable unless the group is the
# owner's private group with no other members and no other account's primary
# group, no ACL naming another user or group when getfacl exists, source files
# not symlinks); the fstab line; the live
# backup.sh hash. Every change prints itself first and guards on current
# state, so a re-run changes nothing. --dry-run prints the steps and changes
# nothing.
#
# Test seam: with BDR_TEST_MODE=1, BDR_ROOT re-roots every path,
# BDR_PRE_HASH may stand in for the embedded hash below, and BDR_GRUB_OWNER for
# the account that must own the GRUB inputs (root). Either one set
# without BDR_TEST_MODE=1 is refused. Agents never run this script: they
# author and test it against fakes (tests/system/backup_drive_recovery/).
set -euo pipefail

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
say() { printf '==> %s\n' "$*"; }

if [[ ${BDR_TEST_MODE:-} != 1 && ( -n ${BDR_ROOT:-} || -n ${BDR_PRE_HASH:-} || -n ${BDR_GRUB_OWNER:-} ) ]]; then
  die "BDR_ROOT/BDR_PRE_HASH/BDR_GRUB_OWNER are test seams and need BDR_TEST_MODE=1; refusing to run with them set (unset them, and use plain sudo, which resets the environment)"
fi

# sha256 of scripts/office2/restic-backup.sh at main ac5eb5d78 (the commit
# #1181 was cut from), i.e. the backup.sh office2 runs today. Computed with
#   git show main:scripts/office2/restic-backup.sh | sha256sum
PRE_1181_BACKUP_SHA256=874ea65168dd8fcbc07f67ce2e74bf776f927e47e0b0b7197663bdbf203bf08e

ROOT=${BDR_ROOT:-/}
ROOT=${ROOT%/}
GRUB_OWNER=${BDR_GRUB_OWNER:-root}   # who must own the GRUB inputs (root; a test seam otherwise)
EXPECTED_PRE_HASH=${BDR_PRE_HASH:-$PRE_1181_BACKUP_SHA256}

SELF=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)/$(basename "${BASH_SOURCE[0]}")
SCRIPT_DIR=${SELF%/*}
REPO_DIR=$(cd "$SCRIPT_DIR/../../.." && pwd -P)
RUNTIME_SRC="$SCRIPT_DIR/backup-drive-recover.sh"
SERVICE=backup-drive-recover.service
TIMER=backup-drive-recover.timer
BACKUP_SRC="$REPO_DIR/scripts/office2/restic-backup.sh"
REQUIRED_TOOLS=(usbreset smartctl lsusb findmnt udevadm timeout update-grub)

RUNTIME_DEST="$ROOT/usr/local/sbin/backup-drive-recover"
UNIT_DIR="$ROOT/etc/systemd/system"
STATE_DIR="$ROOT/var/lib/backup-drive-recover"
LIVE_BACKUP="$ROOT/data/services/backup/scripts/backup.sh"
LIVE_BACKUP_PREV="$LIVE_BACKUP.pre-1181"
FSTAB="$ROOT/etc/fstab"
FSTAB_SNAPSHOT="$ROOT/etc/fstab.pre-1181"

GRUB_DROPIN="$ROOT/etc/default/grub.d/99-backup-drive-boot-quirk.cfg"
GRUB_DROPIN_PREV="$GRUB_DROPIN.pre-1242"
GRUB_CFG="$ROOT/boot/grub/grub.cfg"
GRUB_CFG_SNAP="$GRUB_CFG.pre-1242"
QUIRKS_PARAM="$ROOT/sys/module/usb_storage/parameters/quirks"
DRIVERS_PROBE="$ROOT/sys/bus/usb/drivers_probe"
USB_DEVICES="$ROOT/sys/bus/usb/devices"
QUIRK_ENTRY="1058:2625:ui"
QUIRK_TOKEN="usb-storage.quirks=$QUIRK_ENTRY"
QUIRK_PREFIX="1058:2625:"
DROPIN_MARKER="# kg-automation#1242 backup-drive boot quirk: managed by setup-backup-drive-recovery.sh; remove with --uninstall"

OLD_LINE="LABEL=backups /mnt/backups ext4 defaults,nofail 0 2"
NEW_LINE="LABEL=backups /mnt/backups ext4 defaults,nofail,x-systemd.automount,x-systemd.device-timeout=10s 0 2"

DRY_RUN=0
UNINSTALL=0
CHANGED=0

# Print a mutating command, then run it (or not, under --dry-run).
run() {
  CHANGED=1
  if [[ $DRY_RUN == 1 ]]; then
    printf 'DRY-RUN: would run:'; printf ' %q' "$@"; printf '\n'
    return 0
  fi
  printf '+'; printf ' %q' "$@"; printf '\n'
  "$@"
}

usage() {
  cat >&2 <<EOF
usage: sudo bash $(basename "$0") [--dry-run]
       sudo bash $(basename "$0") --uninstall [--dry-run]
EOF
  exit 2
}

# Number of lines in FILE exactly equal to LINE.
count_line() { awk -v l="$2" '$0 == l { n++ } END { print n + 0 }' "$1"; }

# Replace the single line FROM with TO in FILE, keeping every other byte and
# the file's mode. Written to a temp file beside it, then renamed into place.
replace_line() {
  local file=$1 from=$2 to=$3 tmp
  if [[ $DRY_RUN == 1 ]]; then
    printf 'DRY-RUN: would replace in %s:\n  - %s\n  + %s\n' "$file" "$from" "$to"
    CHANGED=1
    return 0
  fi
  tmp=$(mktemp "$file.1181.XXXXXX")
  run cp -p -- "$file" "$tmp"
  awk -v f="$from" -v t="$to" '$0 == f { print t; next } { print }' "$file" > "$tmp"
  printf '+ (line replaced in %s)\n  - %s\n  + %s\n' "$tmp" "$from" "$to"
  run mv -f -- "$tmp" "$file"
}

# Errors `findmnt --verify` reports for FILE. util-linux prints
# "Success, no errors or warnings detected" when clean (0), and otherwise a
# summary "N parse errors, M errors, K warnings" (N+M). It exits non-zero for
# conditions that are not ours (an absent source counts as an error even with
# nofail), so an edit is judged by whether it ADDS errors, not by the exit
# code. Prints "?" when neither form is found. LC_ALL=C pins the wording.
verify_errors() {
  local out
  printf '+ LC_ALL=C findmnt --verify --tab-file %s\n' "$1" >&2
  out=$(LC_ALL=C findmnt --verify --tab-file "$1" 2>&1) || true
  printf '%s\n' "$out" | sed 's/^/    /' >&2
  printf '%s\n' "$out" | awk '
    /^Success, no errors or warnings detected/ { print 0; found = 1; exit }
    /parse errors?, [0-9]+ errors?/ {
      for (i = 1; i <= NF; i++) if ($i ~ /^[0-9]+$/) n[++k] = $i
      print n[1] + n[2]; found = 1; exit
    }
    END { if (!found) print "?" }'
}

# Install SRC over DEST keeping DEST's current owner, group and mode.
install_keeping_mode() {
  local src=$1 dest=$2 o g m
  read -r o g m < <(stat -c '%U %G %a' -- "$dest")
  run install -o "$o" -g "$g" -m "$m" "$src" "$dest"
}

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
# not world-writable (except a root-owned sticky directory such as /tmp, whose
# entries others cannot replace); not group-writable unless the group is the
# owner's private group (see private_group); no ACL naming another user or
# group.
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
  local f d
  for f in "$SELF" "$RUNTIME_SRC" "$SCRIPT_DIR/$SERVICE" "$SCRIPT_DIR/$TIMER" "$BACKUP_SRC"; do
    [[ -L $f ]] && die "$f is a symlink; refusing to install from it"
    [[ -f $f ]] || die "source missing: $f"
    check_trusted "$f"
  done
  for d in "$SCRIPT_DIR" "$REPO_DIR/scripts/office2"; do
    while :; do
      check_trusted "$d"
      [[ $d == / ]] && break
      d=$(dirname -- "$d")
    done
  done
}

check_tools() {
  local t missing=()
  for t in "${REQUIRED_TOOLS[@]}"; do
    command -v "$t" >/dev/null 2>&1 || missing+=("$t")
  done
  if [[ ${#missing[@]} -gt 0 ]]; then
    die "required tool(s) not found: ${missing[*]} (usbreset and lsusb: usbutils; smartctl: smartmontools; findmnt: util-linux; udevadm: systemd/udev; timeout: coreutils)"
  fi
}

# --- the GRUB boot quirk (#1242) ----------------------------------------------------

# Like run, but a GRUB step is not a reason to print the security-baseline reset.
grun() {
  local keep=$CHANGED rc=0
  run "$@" || rc=$?
  CHANGED=$keep
  return "$rc"
}

dropin_content() {
  printf '%s\n' "$DROPIN_MARKER"
  printf 'GRUB_CMDLINE_LINUX_DEFAULT="${GRUB_CMDLINE_LINUX_DEFAULT} %s"\n' "$QUIRK_TOKEN"
}

# Ours = first line carries the marker.
dropin_is_ours() { [[ $(head -n 1 -- "$1" 2>/dev/null) == "# kg-automation#1242 "* ]]; }

# Files that may set a usb-storage quirks option other than ours.
quirk_option_files() {
  local d f
  for d in etc lib usr/lib run; do
    for f in "$ROOT/$d"/modprobe.d/*; do [[ -f $f ]] && printf '%s\n' "$f"; done
  done
  [[ -f $ROOT/etc/default/grub ]] && printf '%s\n' "$ROOT/etc/default/grub"
  for f in "$ROOT"/etc/default/grub.d/*.cfg; do
    [[ -f $f && $f != "$GRUB_DROPIN" ]] && printf '%s\n' "$f"
  done
  return 0
}

grub_checks() {
  local f cur
  if [[ -e $GRUB_DROPIN ]] && ! dropin_is_ours "$GRUB_DROPIN"; then
    die "$GRUB_DROPIN exists and was not created by this installer (no #1242 marker line); refusing to replace it"
  fi
  [[ -f $ROOT/etc/default/grub ]] || die "$ROOT/etc/default/grub missing"
  [[ -d $ROOT/etc/default/grub.d ]] || die "$ROOT/etc/default/grub.d missing"
  [[ -f $GRUB_CFG ]] || die "$GRUB_CFG missing"
  grub_trust_checks
  while read -r f; do
    if grep -Ev '^[[:space:]]*#' -- "$f" 2>/dev/null | grep -Eq 'usb[-_]storage(\.|[[:space:]]+[^#]*)quirks='; then
      die "$f already sets a usb-storage quirks option; refusing to add another (merge by hand: the released value would no longer be only ours)"
    fi
  done < <(quirk_option_files)
  cur=""
  [[ -r $QUIRKS_PARAM ]] && cur=$(tr -d '\n' < "$QUIRKS_PARAM")
  if (( ${#cur} + 1 + ${#QUIRK_ENTRY} > 127 )); then
    die "the running usb-storage quirks string (${#cur} bytes) plus our entry would not fit the 128-byte parameter"
  fi
}

# awk helpers shared by the grub.cfg checks. A BOOT ENTRY is a `linux` line
# of the main section whose kernel is /vmlinuz-*, and that is not a recovery or
# single-user entry: memtest86+ (also its serial variant), os-prober and the
# UEFI firmware entries are not.
GRUB_AWK_LIB='
  function has(line, w,   i, n, a) { n = split(line, a, /[ \t]+/); for (i = 1; i <= n; i++) if (a[i] == w) return 1; return 0 }
  /^### BEGIN / { sect = $3; next }
  /^### END /   { sect = ""; next }
  function is_linux() { return ($0 ~ /^[ \t]*linux(16|efi)?[ \t]/) }
  function is_boot(   k) { k = $2; return (sect !~ /memtest|os-prober|uefi-firmware/ && k ~ /\/vmlinuz-/ && !has($0, "recovery") && !has($0, "single")) }
'

# awk check of a grub.cfg. $1 file, $2 mode, $3 required extra words.
#   present: at least one boot entry; every boot entry carries the token and every
#            required word.
#   absent:  at least one boot entry; every boot entry carries every required
#            word; no linux line (recovery included) carries the token.
#   notoken: only that no linux line carries the token.
grub_cfg_ok() {
  awk -v mode="$2" -v tok="$QUIRK_TOKEN" -v req="$3" "$GRUB_AWK_LIB"'
    is_linux() {
      if (mode != "present" && has($0, tok)) bad = 1
      if (mode == "notoken" || !is_boot()) next
      boot++
      if (mode == "present" && !has($0, tok)) bad = 1
      n = split(req, r, " "); for (i = 1; i <= n; i++) if (!has($0, r[i])) bad = 1
    }
    END { if (mode != "notoken" && boot == 0) bad = 1; exit bad ? 1 : 0 }' "$1"
}

# The nvidia-drm.* words of the first boot entry of grub.cfg $1.
grub_required_words() {
  awk "$GRUB_AWK_LIB"'
    is_linux() && is_boot() {
      for (i = 1; i <= NF; i++) if ($i ~ /^nvidia-drm\./) printf "%s ", $i
      exit
    }' "$1"
}

# A directory above a GRUB input: owned by root (GRUB_OWNER in a test), not
# group- or world-writable unless it is a root-owned sticky directory, no ACL
# naming another user or group.
GRUB_DIRS_SEEN=" "
check_grub_dir() {
  local d=$1 owner mode
  [[ $GRUB_DIRS_SEEN == *" $d "* ]] && return 0
  GRUB_DIRS_SEEN+="$d "
  read -r owner mode < <(stat -c '%U %a' -- "$d") || die "cannot stat $d"
  [[ $owner == root || $owner == "$GRUB_OWNER" ]] \
    || die "directory $d is owned by $owner, not $GRUB_OWNER; refusing to run GRUB regeneration with files under it"
  if (( (8#$mode & 8#022) != 0 )) && ! [[ $owner == root && $(( 8#$mode & 8#1000 )) -ne 0 ]]; then
    die "directory $d is group- or world-writable (mode $mode); refusing to run GRUB regeneration with files under it"
  fi
  check_acl "$d"
}

# Every directory from the parent of $1 up to /.
check_grub_chain() {
  local d
  d=$(dirname -- "$1")
  while :; do
    check_grub_dir "$d"
    [[ $d == / || $d == . ]] && break
    d=$(dirname -- "$d")
  done
}

# A GRUB input that root will source or run: after resolving symlinks, a regular
# file owned by GRUB_OWNER (root), not group- or world-writable, with no ACL
# naming another user or group.
check_grub_input() {  # path [label]
  local path=$1 label=${2:-$1} real owner mode
  # A symlink hides hops that are never validated: refuse it outright.
  [[ -L $path ]] && die "$label ($path) is a symlink; replace it with a regular root-owned file, or investigate why it is one (symlinked GRUB inputs are refused: root would source or run whatever the chain points at)"
  real=$(readlink -f -- "$path") || die "cannot resolve $label"
  [[ -f $real ]] || die "$label ($real) is not a regular file; refusing to run GRUB regeneration with it"
  read -r owner mode < <(stat -c '%U %a' -- "$real") || die "cannot stat $real"
  [[ $owner == "$GRUB_OWNER" ]] || die "$label ($real) is owned by $owner, not $GRUB_OWNER; refusing to run GRUB regeneration with it"
  if (( (8#$mode & 8#022) != 0 )); then
    die "$label ($real) is group- or world-writable (mode $mode); refusing to run GRUB regeneration with it"
  fi
  check_acl "$real"
  # The file is only as safe as every directory above it, taken on the REAL
  # path (a symlinked directory component such as /sbin -> usr/sbin resolves to
  # the directory that actually holds the file).
  check_grub_chain "$real"
}

# Everything update-grub sources or runs as root (see the header).
grub_trust_checks() {
  local f t p
  check_grub_dir "$ROOT/etc/default/grub.d"   # update-grub sources it, even when empty
  check_grub_dir "$ROOT/etc/grub.d"
  check_grub_input "$ROOT/etc/default/grub" /etc/default/grub
  for f in "$ROOT"/etc/default/grub.d/*; do
    [[ -e $f || -L $f ]] && check_grub_input "$f"
  done
  for f in "$ROOT"/etc/grub.d/*; do
    [[ -x $f || -L $f ]] && check_grub_input "$f"
  done
  for t in update-grub grub-mkconfig; do
    p=$(command -v "$t") || die "$t not found"
    check_grub_input "$p" "$t"
  done
}

GRUB_TX=0
GRUB_HAD_DROPIN=0
GRUB_TMP=""

grub_rollback() {
  [[ $GRUB_TX == 1 ]] || return 0
  GRUB_TX=0
  printf 'WARNING: rolling back the GRUB change\n' >&2
  [[ -n $GRUB_TMP ]] && rm -f -- "$GRUB_TMP"
  if [[ $GRUB_HAD_DROPIN == 1 ]]; then
    cp -p -- "$GRUB_DROPIN_PREV" "$GRUB_DROPIN" || printf 'WARNING: could not restore %s from %s\n' "$GRUB_DROPIN" "$GRUB_DROPIN_PREV" >&2
  else
    rm -f -- "$GRUB_DROPIN" || printf 'WARNING: could not remove %s\n' "$GRUB_DROPIN" >&2
  fi
  cp -p -- "$GRUB_CFG_SNAP" "$GRUB_CFG" || printf 'WARNING: could not restore %s from %s\n' "$GRUB_CFG" "$GRUB_CFG_SNAP" >&2
}

grub_tx_begin() {
  GRUB_HAD_DROPIN=0
  if [[ -f $GRUB_DROPIN ]]; then
    GRUB_HAD_DROPIN=1
    grun cp -p -- "$GRUB_DROPIN" "$GRUB_DROPIN_PREV"
  fi
  grun cp -p -- "$GRUB_CFG" "$GRUB_CFG_SNAP"
  GRUB_TX=1
  trap grub_rollback EXIT
  trap 'exit 143' TERM
  trap 'exit 130' INT
}

grub_tx_end() {
  GRUB_TX=0
  trap - EXIT TERM INT
}

grub_install() {
  local req
  say "step 10: GRUB boot quirk ($GRUB_DROPIN; takes effect at the next reboot)"
  if [[ -f $GRUB_DROPIN ]] && [[ $(dropin_content) == "$(cat -- "$GRUB_DROPIN")" ]] \
      && grub_cfg_ok "$GRUB_CFG" present "$(grub_required_words "$GRUB_CFG")"; then
    say "already current"
    return 0
  fi
  if [[ $DRY_RUN == 1 ]]; then
    printf 'DRY-RUN: would write %s:\n' "$GRUB_DROPIN"
    dropin_content | sed 's/^/    /'
    printf 'DRY-RUN: would snapshot %s to %s.pre-1242, run update-grub, and verify every non-recovery linux line carries %s (rolling back on failure)\n' "$GRUB_CFG" "$GRUB_CFG" "$QUIRK_TOKEN"
    return 0
  fi
  req=$(grub_required_words "$GRUB_CFG")
  grub_tx_begin
  # Staged beside its destination (same filesystem, so the rename is atomic) under
  # umask 022, with a name update-grub does not source (no .cfg suffix).
  GRUB_TMP=$(umask 022; mktemp "${GRUB_DROPIN%/*}/.99-backup-drive-boot-quirk.XXXXXX")
  dropin_content > "$GRUB_TMP"
  chmod 0644 "$GRUB_TMP"
  grun mv -f -- "$GRUB_TMP" "$GRUB_DROPIN"
  GRUB_TMP=""
  if ! grun update-grub; then
    die "update-grub failed; the drop-in and grub.cfg are being put back"
  fi
  if ! grub_cfg_ok "$GRUB_CFG" present "$req"; then
    die "the new grub.cfg does not carry $QUIRK_TOKEN${req:+ and $req}on every non-recovery linux line; the drop-in and grub.cfg are being put back"
  fi
  grub_tx_end
  say "grub.cfg verified: every non-recovery linux line carries $QUIRK_TOKEN${req:+ and keeps $req}"
}

grub_uninstall() {
  local req
  say "step 3: GRUB boot quirk (remove $GRUB_DROPIN, regenerate grub.cfg)"
  if [[ ! -e $GRUB_DROPIN ]] && grub_cfg_ok "$GRUB_CFG" notoken ""; then
    say "already current"
    return 0
  fi
  if [[ $DRY_RUN == 1 ]]; then
    printf 'DRY-RUN: would remove %s, run update-grub, and verify no linux line carries %s (rolling back on failure)\n' "$GRUB_DROPIN" "$QUIRK_TOKEN"
    return 0
  fi
  req=$(grub_required_words "$GRUB_CFG")
  grub_tx_begin
  [[ -e $GRUB_DROPIN ]] && grun rm -f -- "$GRUB_DROPIN"
  if ! grun update-grub; then
    die "update-grub failed; the drop-in and grub.cfg are being put back, nothing else was removed"
  fi
  if ! grub_cfg_ok "$GRUB_CFG" absent "$req"; then
    die "the regenerated grub.cfg is unusable (still carries $QUIRK_TOKEN, or has no boot entry${req:+, or lost $req}); the drop-in and grub.cfg are being put back, nothing else was removed"
  fi
  grub_tx_end
  say "grub.cfg verified: no linux line carries $QUIRK_TOKEN, boot entries intact${req:+ ($req)}"
}

# Uninstall, after GRUB: clear our entry from the running quirks and re-probe
# the drive's unbound interfaces, so it binds without a reboot.
runtime_release() {
  local cur new d dev="" n=0 i drives=()
  say "step 3b: clear $QUIRK_ENTRY from the running usb-storage quirks and re-probe the drive"
  if [[ -r $QUIRKS_PARAM ]]; then
    cur=$(tr -d '\n' < "$QUIRKS_PARAM")
    new=$(awk -v p="$QUIRK_PREFIX" -v s="$cur" 'BEGIN {
      n = split(s, a, ","); out = ""
      for (i = 1; i <= n; i++) if (a[i] != "" && index(a[i], p) != 1) out = out (out == "" ? "" : ",") a[i]
      printf "%s", out }')
    if [[ $cur == "$new" ]]; then
      say "no $QUIRK_PREFIX entry in the running quirks"
    else
      grun timeout 10 sh -c 'printf "%s" "$1" > "$2"' _ "${new:-$'\n'}" "$QUIRKS_PARAM"
    fi
  else
    say "$QUIRKS_PARAM not present (usb_storage not loaded): nothing to clear"
  fi
  for d in "$USB_DEVICES"/*; do
    [[ -f $d/idVendor && -f $d/idProduct ]] || continue
    [[ $(cat -- "$d/idVendor") == 1058 && $(cat -- "$d/idProduct") == 2625 ]] && drives+=("$d")
  done
  if [[ ${#drives[@]} -ne 1 ]]; then
    say "${#drives[@]} matching USB devices: not re-probing (the recover job's rung 0 does it when exactly one is present)"
    return 0
  fi
  dev=${drives[0]}
  for i in "$dev"/*:*; do
    [[ -d $i && ! -L $i/driver ]] || continue
    grun timeout 10 sh -c 'printf "%s\n" "$1" > "$2"' _ "${i##*/}" "$DRIVERS_PROBE"
    n=$(( n + 1 ))
  done
  say "re-probed $n unbound interface(s)"
}

baseline_steps() {
  cat <<EOF

==> MANUAL: reset the office2 security baselines.
    This was an out-of-band change to system units (enabled-services.txt drifts).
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
    *) usage ;;
  esac
done

# --- 1. root --------------------------------------------------------------------
say "step 1: require root"
[[ $(id -u) == 0 ]] || die "must run as root: sudo bash $0"
[[ $DRY_RUN == 1 ]] && say "DRY-RUN: no changes will be made"

if [[ $UNINSTALL == 0 ]]; then
  # --- 2. checks, before anything changes -----------------------------------------
  say "step 2: checks (nothing changes until all pass)"
  check_tools
  check_checkout

  [[ -f $FSTAB ]] || die "$FSTAB missing"
  n_old=$(count_line "$FSTAB" "$OLD_LINE")
  n_new=$(count_line "$FSTAB" "$NEW_LINE")
  if [[ $n_new == 1 && $n_old == 0 ]]; then
    FSTAB_STATE="done"
    say "fstab already carries the automount line"
  elif [[ $n_old == 1 && $n_new == 0 ]]; then
    FSTAB_STATE=todo
    say "fstab has exactly one expected backups line"
  else
    die "fstab: expected exactly one line '$OLD_LINE' (found $n_old) or '$NEW_LINE' (found $n_new); refusing to edit $FSTAB"
  fi
  PRE_ERRORS=$(verify_errors "$FSTAB")
  [[ $PRE_ERRORS == "?" ]] && die "could not read the findmnt --verify summary for $FSTAB"
  [[ $PRE_ERRORS == 0 ]] || say "note: $FSTAB already has $PRE_ERRORS findmnt --verify error(s); the edit must not add any"

  grub_checks

  [[ -f $LIVE_BACKUP ]] || die "live backup.sh missing: $LIVE_BACKUP"
  if cmp -s "$BACKUP_SRC" "$LIVE_BACKUP"; then
    BACKUP_STATE="done"
    say "live backup.sh already matches the repo version"
  else
    live_hash=$(sha256sum "$LIVE_BACKUP" | awk '{print $1}')
    if [[ $live_hash != "$EXPECTED_PRE_HASH" ]]; then
      die "live backup.sh hash $live_hash is neither the pre-#1181 version ($EXPECTED_PRE_HASH) nor the repo version; refusing to overwrite it. Run the backup-script-drift check and reconcile first"
    fi
    BACKUP_STATE=todo
    say "live backup.sh is the pre-#1181 version"
  fi

  # --- 3. runtime script ----------------------------------------------------------
  say "step 3: $RUNTIME_DEST (root-owned copy, 0755)"
  if [[ ! -L $RUNTIME_DEST && -f $RUNTIME_DEST ]] && cmp -s "$RUNTIME_SRC" "$RUNTIME_DEST" \
      && [[ $(stat -c '%a' "$RUNTIME_DEST") == 755 ]]; then
    say "already current"
  else
    [[ -L $RUNTIME_DEST ]] && run rm -f -- "$RUNTIME_DEST"
    run install -o root -g root -m 0755 "$RUNTIME_SRC" "$RUNTIME_DEST"
  fi

  # --- 4. units -------------------------------------------------------------------
  say "step 4: $SERVICE and $TIMER in $UNIT_DIR"
  for unit in "$SERVICE" "$TIMER"; do
    if [[ -f $UNIT_DIR/$unit ]] && cmp -s "$SCRIPT_DIR/$unit" "$UNIT_DIR/$unit"; then
      say "$unit already current"
    else
      run install -o root -g root -m 0644 "$SCRIPT_DIR/$unit" "$UNIT_DIR/$unit"
    fi
  done

  # --- 5. status directory --------------------------------------------------------
  say "step 5: $STATE_DIR"
  if [[ -d $STATE_DIR ]]; then
    say "already present"
  else
    run install -d -o root -g root -m 0755 "$STATE_DIR"
  fi

  # --- 6. backup.sh ----------------------------------------------------------------
  say "step 6: $LIVE_BACKUP"
  if [[ $BACKUP_STATE == "done" ]]; then
    say "already current"
  else
    run cp -p -- "$LIVE_BACKUP" "$LIVE_BACKUP_PREV"
    install_keeping_mode "$BACKUP_SRC" "$LIVE_BACKUP"
  fi

  # --- 7. fstab --------------------------------------------------------------------
  say "step 7: $FSTAB (takes effect at the next boot; the live mount is left alone)"
  if [[ $FSTAB_STATE == "done" ]]; then
    say "already current"
  else
    [[ -e $FSTAB_SNAPSHOT ]] || run cp -p -- "$FSTAB" "$FSTAB_SNAPSHOT"
    replace_line "$FSTAB" "$OLD_LINE" "$NEW_LINE"
    if [[ $DRY_RUN == 0 ]]; then
      post_errors=$(verify_errors "$FSTAB")
      if [[ $post_errors == "?" || $post_errors -gt $PRE_ERRORS ]]; then
        replace_line "$FSTAB" "$NEW_LINE" "$OLD_LINE"
        die "findmnt --verify reports $post_errors error(s) on the edited $FSTAB (was $PRE_ERRORS); the line was put back"
      fi
    else
      say "DRY-RUN: would run LC_ALL=C findmnt --verify --tab-file $FSTAB"
    fi
  fi

  # --- 8. systemd ------------------------------------------------------------------
  say "step 8: daemon-reload (always), check mnt-backups.automount"
  changed_before_reload=$CHANGED
  run systemctl daemon-reload
  CHANGED=$changed_before_reload
  if [[ $DRY_RUN == 1 ]]; then
    say "DRY-RUN: would check: systemctl cat mnt-backups.automount"
  else
    printf '+ systemctl cat mnt-backups.automount\n'
    systemctl cat mnt-backups.automount >/dev/null 2>&1 \
      || die "mnt-backups.automount was not generated from $FSTAB after daemon-reload"
    say "mnt-backups.automount generated (not started: it takes over at the next boot)"
  fi

  # --- 9. timer ---------------------------------------------------------------------
  say "step 9: enable and start $TIMER"
  if systemctl is-enabled --quiet "$TIMER" 2>/dev/null && systemctl is-active --quiet "$TIMER" 2>/dev/null; then
    say "$TIMER already enabled and active"
  else
    say "on a host up for more than 5 min this also runs the service once, now"
    run systemctl enable --now "$TIMER"
  fi

  # --- 10. GRUB boot quirk (last: the recover script that releases it is in place) ----
  grub_install

  [[ $DRY_RUN == 1 ]] && { say "DRY-RUN complete: nothing was changed"; exit 0; }
  say "done. Check: systemctl list-timers $TIMER; cat /var/lib/backup-drive-recover/last.json"
  say "the boot quirk is not active until the next reboot; see docs/runbooks/restic-backup-ops.md (backup-drive boot quirk) for the test-reboot checklist"
  [[ $CHANGED == 1 ]] && baseline_steps
  exit 0
fi

# ================================ uninstall ===================================

say "step 2: checks (nothing changes until all pass)"
[[ -f $FSTAB ]] || die "$FSTAB missing"
n_old=$(count_line "$FSTAB" "$OLD_LINE")
n_new=$(count_line "$FSTAB" "$NEW_LINE")
if [[ $n_new == 1 && $n_old == 0 ]]; then
  FSTAB_STATE=todo
elif [[ $n_old == 1 && $n_new == 0 ]]; then
  FSTAB_STATE="done"
  say "fstab already has the pre-#1181 line"
else
  die "fstab: expected exactly one line '$NEW_LINE' (found $n_new) or '$OLD_LINE' (found $n_old); refusing to edit $FSTAB. The snapshot $FSTAB_SNAPSHOT is a fallback for a manual restore"
fi

if [[ -e $GRUB_DROPIN ]] && ! dropin_is_ours "$GRUB_DROPIN"; then
  die "$GRUB_DROPIN exists and was not created by this installer (no #1242 marker line); refusing to remove it"
fi
[[ -f $GRUB_CFG ]] || die "$GRUB_CFG missing"
[[ -f $ROOT/etc/default/grub ]] || die "$ROOT/etc/default/grub missing"
grub_trust_checks

grub_uninstall
runtime_release

say "step 3c: disable $TIMER and stop $SERVICE"
if [[ -f $UNIT_DIR/$TIMER ]]; then
  run systemctl disable --now "$TIMER"
else
  say "timer not installed"
fi
# Always stop: a running Type=oneshot service is `activating`, which
# is-active does not count as active. The stop sends SIGTERM; the script puts
# back any USB attribute it changed before it exits. A unit that is not
# loaded makes stop fail, which is fine.
run systemctl stop "$SERVICE" || say "stop returned non-zero (the unit may not be loaded)"
if [[ $DRY_RUN == 0 ]]; then
  state=""
  for _ in $(seq 1 60); do
    state=$(systemctl is-active "$SERVICE" 2>/dev/null || true)
    [[ $state == inactive || $state == failed ]] && break
    sleep 1
  done
  if [[ $state != inactive && $state != failed ]]; then
    die "$SERVICE is still ${state:-in an unknown state} after 60 s; nothing was removed. Check: journalctl -u $SERVICE"
  fi
  say "$SERVICE is $state"
fi

say "step 4: remove units and the runtime script"
for f in "$UNIT_DIR/$TIMER" "$UNIT_DIR/$SERVICE" "$RUNTIME_DEST"; do
  if [[ -e $f || -L $f ]]; then run rm -f -- "$f"; else say "$f already absent"; fi
done

say "step 5: $FSTAB"
if [[ $FSTAB_STATE == todo ]]; then
  pre_errors=$(verify_errors "$FSTAB")
  replace_line "$FSTAB" "$NEW_LINE" "$OLD_LINE"
  if [[ $DRY_RUN == 0 ]]; then
    post_errors=$(verify_errors "$FSTAB")
    if [[ $post_errors == "?" || $pre_errors == "?" || $post_errors -gt $pre_errors ]]; then
      die "findmnt --verify reports $post_errors error(s) on the restored $FSTAB (was $pre_errors); compare it with $FSTAB_SNAPSHOT"
    fi
  fi
else
  say "already current"
fi

say "step 6: daemon-reload (always)"
run systemctl daemon-reload

say "step 7: $LIVE_BACKUP is left as it is"
say "its real-mount check is correct with or without the automount."
[[ -f $LIVE_BACKUP_PREV ]] && say "the pre-#1181 copy is kept at $LIVE_BACKUP_PREV"

say "step 8: $STATE_DIR is kept (it holds the recovery records)"
say "note: an active mnt-backups.automount stays active until the next reboot;"
say "      /mnt/backups keeps working through it until then."
[[ $DRY_RUN == 1 ]] && { say "DRY-RUN complete: nothing was changed"; exit 0; }
say "uninstall done"
say "REBOOT after this uninstall: the running kernel keeps $QUIRK_TOKEN on its command line until the next"
say "reboot (any usb_storage reload before then would hold the drive again, and the recover script that"
say "releases it is gone now). The running quirk entry was cleared and the drive re-probed above."
baseline_steps
exit 0
