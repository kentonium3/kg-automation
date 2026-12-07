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
#   - daemon-reload, a check that mnt-backups.automount was generated, then
#     `enable --now` the timer (enable alone would leave tonight's 03:45 run
#     unarmed). On a host up for more than 5 minutes the OnStartupSec trigger
#     has already passed, so the service runs at once: with the drive mounted
#     that is the `already_mounted` no-op.
# It ends by printing the manual security-baseline reset: a new enabled system
# unit drifts enabled-services.txt, and this install is out-of-band.
#
# --uninstall: disables the timer, stops a running recovery service and waits
# (bounded) for it to end, removes the units and the runtime script, puts the
# fstab line back (byte-exact check) and always runs daemon-reload. backup.sh
# is LEFT AS IT IS: its real-mount check is correct with or without the
# automount (backup.sh.pre-1181 is kept). An automount already active stays so
# until the next reboot. The status directory is kept.
#
# Before anything changes it checks: the tools the runtime script needs exist;
# the checkout is trusted (every source file, the script itself, and every
# directory up to /, owned by root or the sudo user, not world-writable unless
# a root-owned sticky directory, not group-writable unless the group is the
# owner's private group, source files not symlinks); the fstab line; the live
# backup.sh hash. Every change prints itself first and guards on current
# state, so a re-run changes nothing. --dry-run prints the steps and changes
# nothing.
#
# Test seam: with BDR_TEST_MODE=1, BDR_ROOT re-roots every path and
# BDR_PRE_HASH may stand in for the embedded hash below. Either one set
# without BDR_TEST_MODE=1 is refused. Agents never run this script: they
# author and test it against fakes (tests/system/backup_drive_recovery/).
set -euo pipefail

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
say() { printf '==> %s\n' "$*"; }

if [[ ${BDR_TEST_MODE:-} != 1 && ( -n ${BDR_ROOT:-} || -n ${BDR_PRE_HASH:-} ) ]]; then
  die "BDR_ROOT/BDR_PRE_HASH are test seams and need BDR_TEST_MODE=1; refusing to run with them set (unset them, and use plain sudo, which resets the environment)"
fi

# sha256 of scripts/office2/restic-backup.sh at main ac5eb5d78 (the commit
# #1181 was cut from), i.e. the backup.sh office2 runs today. Computed with
#   git show main:scripts/office2/restic-backup.sh | sha256sum
PRE_1181_BACKUP_SHA256=874ea65168dd8fcbc07f67ce2e74bf776f927e47e0b0b7197663bdbf203bf08e

ROOT=${BDR_ROOT:-/}
ROOT=${ROOT%/}
EXPECTED_PRE_HASH=${BDR_PRE_HASH:-$PRE_1181_BACKUP_SHA256}

SELF=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)/$(basename "${BASH_SOURCE[0]}")
SCRIPT_DIR=${SELF%/*}
REPO_DIR=$(cd "$SCRIPT_DIR/../../.." && pwd -P)
RUNTIME_SRC="$SCRIPT_DIR/backup-drive-recover.sh"
SERVICE=backup-drive-recover.service
TIMER=backup-drive-recover.timer
BACKUP_SRC="$REPO_DIR/scripts/office2/restic-backup.sh"
REQUIRED_TOOLS=(usbreset smartctl lsusb findmnt udevadm timeout)

RUNTIME_DEST="$ROOT/usr/local/sbin/backup-drive-recover"
UNIT_DIR="$ROOT/etc/systemd/system"
STATE_DIR="$ROOT/var/lib/backup-drive-recover"
LIVE_BACKUP="$ROOT/data/services/backup/scripts/backup.sh"
LIVE_BACKUP_PREV="$LIVE_BACKUP.pre-1181"
FSTAB="$ROOT/etc/fstab"
FSTAB_SNAPSHOT="$ROOT/etc/fstab.pre-1181"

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

# PATH must be safe for root to install from: owned by root or the sudo user;
# not world-writable (except a root-owned sticky directory such as /tmp, whose
# entries others cannot replace); not group-writable unless the group is the
# owner's private group (group name == owner name).
check_trusted() {
  local path=$1 owner group mode trusted=${SUDO_USER:-root}
  read -r owner group mode < <(stat -c '%U %G %a' -- "$path") || die "cannot stat $path"
  [[ $owner == root || $owner == "$trusted" ]] \
    || die "$path is owned by $owner, not root or $trusted; install from a checkout only you can write (a fresh clone at the reviewed commit)"
  if (( (8#$mode & 8#002) != 0 )); then
    [[ -d $path && $owner == root && $(( 8#$mode & 8#1000 )) -ne 0 ]] \
      || die "$path is world-writable; refusing to install from it"
  fi
  if (( (8#$mode & 8#020) != 0 )) && [[ $group != "$owner" ]]; then
    if [[ -d $path && $owner == root && $(( 8#$mode & 8#1000 )) -ne 0 ]]; then
      return 0   # root-owned sticky directory: entries cannot be replaced by others
    fi
    die "$path is group-writable by group $group (not $owner's private group); refusing to install from it"
  fi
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
    FSTAB_STATE=done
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

  [[ -f $LIVE_BACKUP ]] || die "live backup.sh missing: $LIVE_BACKUP"
  if cmp -s "$BACKUP_SRC" "$LIVE_BACKUP"; then
    BACKUP_STATE=done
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
  if [[ $BACKUP_STATE == done ]]; then
    say "already current"
  else
    run cp -p -- "$LIVE_BACKUP" "$LIVE_BACKUP_PREV"
    install_keeping_mode "$BACKUP_SRC" "$LIVE_BACKUP"
  fi

  # --- 7. fstab --------------------------------------------------------------------
  say "step 7: $FSTAB (takes effect at the next boot; the live mount is left alone)"
  if [[ $FSTAB_STATE == done ]]; then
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
  say "step 8: daemon-reload, check mnt-backups.automount"
  if [[ $CHANGED == 1 ]]; then
    run systemctl daemon-reload
  else
    say "nothing changed; no reload needed"
  fi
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

  [[ $DRY_RUN == 1 ]] && { say "DRY-RUN complete: nothing was changed"; exit 0; }
  say "done. Check: systemctl list-timers $TIMER; cat /var/lib/backup-drive-recover/last.json"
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
  FSTAB_STATE=done
  say "fstab already has the pre-#1181 line"
else
  die "fstab: expected exactly one line '$NEW_LINE' (found $n_new) or '$OLD_LINE' (found $n_old); refusing to edit $FSTAB. The snapshot $FSTAB_SNAPSHOT is a fallback for a manual restore"
fi

say "step 3: disable $TIMER and stop $SERVICE"
if [[ -f $UNIT_DIR/$TIMER ]]; then
  run systemctl disable --now "$TIMER"
else
  say "timer not installed"
fi
if systemctl is-active --quiet "$SERVICE" 2>/dev/null; then
  # A stop sends SIGTERM; the script puts back any USB attribute it changed
  # before it exits.
  run systemctl stop "$SERVICE"
  if [[ $DRY_RUN == 0 ]]; then
    for _ in $(seq 1 60); do
      systemctl is-active --quiet "$SERVICE" 2>/dev/null || break
      sleep 1
    done
    if systemctl is-active --quiet "$SERVICE" 2>/dev/null; then
      die "$SERVICE is still active after 60 s; nothing was removed. Check: journalctl -u $SERVICE"
    fi
  fi
else
  say "$SERVICE not running"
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
baseline_steps
exit 0
