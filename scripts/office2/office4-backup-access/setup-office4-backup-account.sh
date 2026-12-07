#!/usr/bin/env bash
# setup-office4-backup-account.sh — TIER 0. Kent runs this on office2 as kgale:
#
#   sudo bash setup-office4-backup-account.sh [--dry-run] "<ssh-ed25519 public key line>"
#
# Creates the SFTP-only `office4-backup` account and its chroot jail for
# office4's nightly restic backup, stages the sshd drop-in, validates it with
# `sshd -t` and `sshd -T -C …`, reloads ssh if it is active, and only then
# writes authorized_keys (post-merge fix F2): the key is never authorised
# before the confinement that restricts it has been validated.
#
# On a validation failure the previous state is put back: a previous drop-in
# is restored from 20-office4-backup.conf.prev (an identical one is never
# touched), and a drop-in this run added is removed. A previous key is left
# only when a previous drop-in was restored; with no confinement to restore,
# an existing authorized_keys is removed so no key stays authorised unconfined.
#
# Contract: kitty-specs/office4-scheduled-backup-01M8WD9P/contracts/office4-backup-contract.md §4
# and data-model.md ("access account"). Agents never run this script: they
# author and test it against fakes (tests/office2/office4_backup_access/).
#
# Every step prints itself before it runs and guards on current state, so a
# re-run is safe and changes nothing that is already correct. --dry-run prints
# the steps and changes nothing. O4B_ROOT (default /) re-roots every path for
# the test harness.
set -euo pipefail

ACCOUNT=office4-backup
ROOT=${O4B_ROOT:-/}
ROOT=${ROOT%/}
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DROPIN_SRC="$SCRIPT_DIR/20-office4-backup.conf"

BACKUPS="$ROOT/mnt/backups"
JAIL="$BACKUPS/office4"
STATE_DIR="$JAIL/state"
REPO="$JAIL/repo"
INTERIM_REPO="$BACKUPS/office4-restic"
HOME_DIR="$ROOT/home/$ACCOUNT"
SSH_DIR="$HOME_DIR/.ssh"
AUTH_KEYS="$SSH_DIR/authorized_keys"
DROPIN_DIR="$ROOT/etc/ssh/sshd_config.d"
DROPIN_DEST="$DROPIN_DIR/20-office4-backup.conf"
DROPIN_PREV="$DROPIN_DEST.prev"  # not *.conf, so sshd's Include never reads it
SSHD_MATCH_SPEC="user=$ACCOUNT,host=office4,addr=192.168.1.97"

DRY_RUN=0
PREV_DROPIN=none   # none | identical | backed_up: what step 9 found

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
say() { printf '==> %s\n' "$*"; }

# Print a mutating command, then run it (or not, under --dry-run).
run() {
  if [[ $DRY_RUN == 1 ]]; then
    printf 'DRY-RUN: would run:'; printf ' %q' "$@"; printf '\n'
    return 0
  fi
  printf '+'; printf ' %q' "$@"; printf '\n'
  "$@"
}

usage() {
  cat >&2 <<EOF
usage: sudo bash $(basename "$0") [--dry-run] "<ssh-ed25519 public key line>"
EOF
  exit 2
}

# Set owner, group and mode on PATH only where they differ.
ensure_owner_mode() {
  local path=$1 owner=$2 group=$3 mode=$4 cur want
  want="$owner:$group ${mode#0}"
  cur=$(stat -c '%U:%G %a' "$path" 2>/dev/null || true)
  if [[ $cur == "$want" ]]; then
    say "$path already $want"
    return 0
  fi
  [[ ${cur%% *} == "$owner:$group" ]] || run chown "$owner:$group" "$path"
  [[ ${cur#* } == "${mode#0}" ]] || run chmod "$mode" "$path"
}

# Create directory PATH with owner/group/mode, or correct an existing one.
ensure_dir() {
  local path=$1 owner=$2 group=$3 mode=$4
  if [[ -d $path ]]; then
    ensure_owner_mode "$path" "$owner" "$group" "$mode"
  else
    run install -d -o "$owner" -g "$group" -m "$mode" "$path"
  fi
}

# A single ssh-ed25519 public key line: no options prefix, the ed25519 key
# blob (68 base64 chars), and an optional printable comment.
valid_key_line() {
  local key=$1
  [[ $key != *$'\n'* && $key != *$'\r'* ]] || return 1
  [[ $key =~ ^ssh-ed25519\ AAAAC3NzaC1lZDI1NTE5[A-Za-z0-9+/]{48}(\ [[:print:]]*)?$ ]]
}

# Validation failed: put the previous sshd and key state back, then die.
rollback() {
  local why=$1 what
  case $PREV_DROPIN in
    identical)
      what="the previous drop-in, identical to this one, was left in place; authorized_keys unchanged" ;;
    backed_up)
      [[ $DRY_RUN == 1 ]] || mv -f -- "$DROPIN_PREV" "$DROPIN_DEST"
      what="previous drop-in restored from $DROPIN_PREV; authorized_keys unchanged" ;;
    *)
      [[ $DRY_RUN == 1 ]] || rm -f -- "$DROPIN_DEST"
      what="drop-in $DROPIN_DEST removed"
      if [[ -e $AUTH_KEYS ]]; then
        [[ $DRY_RUN == 1 ]] || rm -f -- "$AUTH_KEYS"
        what+="; $AUTH_KEYS removed, because no confinement is in place to restrict it"
      fi ;;
  esac
  die "$why — $what; sshd config left as it was before this run, and ssh was not reloaded"
}

# --- arguments ------------------------------------------------------------
if [[ ${1:-} == --dry-run ]]; then DRY_RUN=1; shift; fi
[[ $# -eq 1 ]] || usage
KEY_LINE=$1

# --- 1. root --------------------------------------------------------------
say "step 1: require root"
[[ $(id -u) == 0 ]] || die "must run as root: sudo bash $(basename "$0") \"<key line>\""

# --- 2. backup mount ------------------------------------------------------
say "step 2: require $BACKUPS to be a real ext4 mount"
# #1181: /mnt/backups is an x-systemd.automount point; an autofs trigger sits
# there even when the drive is absent, and `mountpoint -q` passes on it. Touch
# the path to fire the automount, then require the ext4 filesystem itself.
stat "$BACKUPS/." >/dev/null 2>&1 || true
findmnt -n -t ext4 --mountpoint "$BACKUPS" >/dev/null 2>&1 \
  || die "$BACKUPS is not a mountpoint with the ext4 backup drive on it (an automount trigger alone does not count); refusing to build the jail on the root filesystem"

# --- 3. key ---------------------------------------------------------------
say "step 3: validate the public key line"
valid_key_line "$KEY_LINE" || die "argument is not a single ssh-ed25519 public key line (no options prefix allowed)"
[[ -f $DROPIN_SRC ]] || die "drop-in source missing: $DROPIN_SRC"
[[ $DRY_RUN == 1 ]] && say "DRY-RUN: no changes will be made"

# --- 4. account -----------------------------------------------------------
say "step 4: system account $ACCOUNT"
if id "$ACCOUNT" >/dev/null 2>&1; then
  say "$ACCOUNT already exists"
else
  run useradd --system --create-home --home-dir "$HOME_DIR" \
    --shell /usr/sbin/nologin --user-group "$ACCOUNT"
fi

# --- 5. home and .ssh (the key itself is written last, step 13) -----------
say "step 5: $SSH_DIR (0700); authorized_keys waits until the jail is validated"
if [[ -d $HOME_DIR ]]; then
  ensure_owner_mode "$HOME_DIR" "$ACCOUNT" "$ACCOUNT" 0750
fi
ensure_dir "$SSH_DIR" "$ACCOUNT" "$ACCOUNT" 0700

# --- 6. /mnt/backups ------------------------------------------------------
say "step 6: $BACKUPS root:secondbrain 0750 (a chroot parent must be root-owned)"
ensure_owner_mode "$BACKUPS" root secondbrain 0750

# --- 7. jail --------------------------------------------------------------
say "step 7: jail $JAIL and $STATE_DIR"
ensure_dir "$JAIL" root root 0755
ensure_dir "$STATE_DIR" "$ACCOUNT" claude 2750

# --- 8. repository --------------------------------------------------------
say "step 8: repository $REPO (never overwritten)"
if [[ -e $REPO ]]; then
  say "$REPO already exists; leaving its contents alone"
elif [[ -d $INTERIM_REPO ]]; then
  run mv "$INTERIM_REPO" "$REPO"
else
  run install -d -o "$ACCOUNT" -g "$ACCOUNT" -m 0700 "$REPO"
fi
if [[ $DRY_RUN == 1 && ! -e $REPO ]]; then
  run chown -R "$ACCOUNT:$ACCOUNT" "$REPO"
elif [[ -n $(find "$REPO" \( ! -user "$ACCOUNT" -o ! -group "$ACCOUNT" \) -print -quit) ]]; then
  run chown -R "$ACCOUNT:$ACCOUNT" "$REPO"
else
  say "$REPO already wholly owned by $ACCOUNT"
fi
[[ $DRY_RUN == 1 && ! -e $REPO ]] || ensure_owner_mode "$REPO" "$ACCOUNT" "$ACCOUNT" 0700

# --- 9. sshd drop-in (staged; validated below) -----------------------------
say "step 9: sshd drop-in $DROPIN_DEST"
if [[ -f $DROPIN_DEST ]] && cmp -s "$DROPIN_SRC" "$DROPIN_DEST"; then
  PREV_DROPIN=identical
  say "drop-in already current"
  ensure_owner_mode "$DROPIN_DEST" root root 0644
else
  if [[ -f $DROPIN_DEST ]]; then
    PREV_DROPIN=backed_up
    run cp -p -- "$DROPIN_DEST" "$DROPIN_PREV"
  fi
  run install -m 0644 -o root -g root "$DROPIN_SRC" "$DROPIN_DIR/"
fi

if [[ $DRY_RUN == 1 ]]; then
  run sshd -t
  run sshd -T -C "$SSHD_MATCH_SPEC"
  say "DRY-RUN: would reload ssh if active (systemctl is-active --quiet ssh)"
  if [[ ! -f $AUTH_KEYS || $(cat "$AUTH_KEYS") != "$KEY_LINE" ]]; then
    run install -m 0600 -o "$ACCOUNT" -g "$ACCOUNT" "<key line>" "$AUTH_KEYS"
  fi
  say "DRY-RUN complete: nothing was changed"
  exit 0
fi

# --- 10. sshd -t ----------------------------------------------------------
say "step 10: sshd -t"
printf '+ sshd -t\n'
sshd -t || rollback "sshd -t rejected the configuration"

# --- 11. sshd -T -C -------------------------------------------------------
say "step 11: sshd -T -C $SSHD_MATCH_SPEC"
printf '+ sshd -T -C %s\n' "$SSHD_MATCH_SPEC"
effective=$(sshd -T -C "$SSHD_MATCH_SPEC") || rollback "sshd -T failed"
grep -qx 'chrootdirectory /mnt/backups/office4' <<<"$effective" \
  || rollback "effective config for $ACCOUNT lacks 'chrootdirectory /mnt/backups/office4'"
grep -qx 'forcecommand internal-sftp -u 0027' <<<"$effective" \
  || rollback "effective config for $ACCOUNT lacks 'forcecommand internal-sftp -u 0027'"
say "effective config confirms the jail"

# --- 12. reload -----------------------------------------------------------
say "step 12: reload ssh if active"
if systemctl is-active --quiet ssh; then
  run systemctl reload ssh
  say "ssh.service reloaded; new connections use the validated config"
else
  say "ssh.service not active; a socket-activated sshd reads the config at the next connection"
fi

# --- 13. authorized_keys, last --------------------------------------------
say "step 13: $AUTH_KEYS (0600), written only now that the jail is validated"
if [[ -f $AUTH_KEYS && $(cat "$AUTH_KEYS") == "$KEY_LINE" ]]; then
  say "authorized_keys already holds exactly this key"
  ensure_owner_mode "$AUTH_KEYS" "$ACCOUNT" "$ACCOUNT" 0600
else
  tmp_key=$(mktemp)
  trap 'rm -f -- "$tmp_key"' EXIT
  printf '%s\n' "$KEY_LINE" > "$tmp_key"
  run install -m 0600 -o "$ACCOUNT" -g "$ACCOUNT" "$tmp_key" "$AUTH_KEYS"
fi

# --- 14. next step --------------------------------------------------------
say "done. Next (agent, on office4, after install-office4-backup.sh):"
say "  bash scripts/office2/office4-backup-access/verify-office4-backup-access.sh"
