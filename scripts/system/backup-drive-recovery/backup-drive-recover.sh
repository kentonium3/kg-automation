#!/usr/bin/env bash
# backup-drive-recover — kentonium3/kg-automation#1181. Runs as root on office2
# from backup-drive-recover.service (5 min after systemd starts, and daily at
# 03:45 ahead of the 04:00 restic run). Installed as a root-owned COPY at
# /usr/local/sbin/backup-drive-recover by setup-backup-drive-recovery.sh.
#
# The problem: at boot the WD easystore 2625 (USB 1058:2625) sometimes
# attaches at 0 bytes. Its USB-SATA bridge answers TEST UNIT READY with
# HARDWARE ERROR 44h/81h, the kernel never sends START STOP UNIT, READ
# CAPACITY times out, and sdX attaches empty. A physical replug cures it
# because removing VBUS resets the bridge. office2's xHCI has no port power
# control, so no software path here can cut VBUS.
#
# What this does is therefore a BEST-EFFORT MITIGATION, not the fix (the
# structural fix is a powered hub with per-port power switching). Its
# efficacy is unproven until the next real recurrence. In order:
#
#  R0. RELEASE (kg-automation#1242), first on every run. The installer can
#      put `usb-storage.quirks=1058:2625:ui` on the kernel command line, so
#      neither usb-storage nor uas binds the drive while the kernel boots (a
#      wedged scan at enumeration blocked pid 1 for minutes). This rung then
#      releases it: once the system has finished starting up (the gate:
#      multi-user.target is active and the systemd job queue holds no job but
#      this unit's own start job; `is-system-running` cannot be used, it stays
#      `starting` while this oneshot's own job is queued), polled for at most
#      GATE_SECS = 20 min of wall-clock time (otherwise
#      `release_deferred_not_ready`, nothing touched, the next run retries) it
#      (a) parses /sys/module/usb_storage/parameters/quirks, (b) finds exactly
#      one 1058:2625 device (ambiguous: nothing changed; none: drive_absent,
#      but our quirk entry is still cleared, so a drive plugged in later binds
#      normally),
#      (c) writes the value back with only our entry removed and reads it
#      back (a mismatch is `release_failed`: no rung runs), (d) writes every
#      UNBOUND interface of the drive to /sys/bus/usb/drivers_probe (also the
#      retry for a quirk already cleared whose interface never bound). It never
#      toggles `authorized` and never unbinds. Outcomes: held_released,
#      already_released (nothing to do; the gate is not even consulted),
#      release_deferred_not_ready, release_failed, drive_absent, ambiguous.
#      Result: the `release` object in last.json. After it the flow below
#      runs unchanged and sees a normally probing drive. Residual risk: once
#      probing, a wedged scan is kernel work no timeout cancels, and until its
#      SCSI timeouts expire it can stall later module loads
#      (async_synchronize_full); it can no longer hang the boot itself.
#   0. /mnt/backups really mounted (ext4, not just the autofs trigger)?
#      -> already_mounted. Label present? -> start the mount: mounted_no_reset
#      or mount_failed (a reset cannot fix a filesystem problem).
#   1. Find exactly one 1058:2625 USB device (drive_absent / ambiguous).
#   2. Refuse if any of its block devices or partitions is mounted (in_use;
#      an unreadable /proc/mounts is mounts_unreadable), if it reports
#      capacity (not_wedged: not the 0-byte signature), or if its ports cannot
#      be derived consistently from sysfs (port_mismatch).
#   3. Wait (<= 5 min) for positive evidence of quiescence: a registered sdX,
#      SCSI device running/offline, no command in flight, SCSI host running,
#      and iorequest_cnt unchanged for 15 s (quiesce_timeout otherwise), so no
#      write queues behind a pending probe. The step-2 checks are repeated
#      immediately before EVERY disruptive write: a drive that recovered
#      meanwhile takes the normal mount path; one whose sdX vanished goes back
#      to the bounded wait.
#      One exception, for rung B only: if after this run's usbreset (which
#      must have run and returned 0) no block device
#      exists for the whole wait and no SCSI host of the drive is anything but
#      running, nothing can be mounted from it, so the authorized write is
#      skipped and the port cycle (rung B) runs.
#   4. Rung A: USBDEVFS_RESET (usbreset BBB/DDD), then authorized 0 -> 1 for a
#      fresh SCSI probe; wait (<= 4 min) for the label, or for a definite
#      failure: the new sdX at 0 bytes and idle for 60 s without a break.
#   5. Rung B: disable the USB2 peer port, then the SuperSpeed port; 5 s; enable
#      the SuperSpeed port, then the peer. Same wait. A USB2 (480M) fallback
#      counts as success and is recorded as such.
#   6. On success: start mnt-backups.mount, verify the real mount
#      (recovered_rung_A|B), then smartctl -H as a diagnostic only.
#      Otherwise: needs_physical_replug.
#
# Never used: the USB `remove` attribute, an xHCI unbind, or a hub reset.
#
# Evidence (size, SCSI state, error/timeout counters, the lsusb -t line) is
# captured before and after every rung, printed to the journal, and kept in
# the status file /var/lib/backup-drive-recover/last.json (0644), written
# atomically on every exit (it carries the `release` object from rung 0).
#
# Interruption: every attribute changed (authorized, both port disables) is
# tracked, and the EXIT/TERM/INT handler puts it back (reauthorize; enable the
# SuperSpeed port, then its USB2 peer) before writing the status file. A run
# stopped that way records `interrupted`; a put-back that fails records
# `restore_failed` with an evidence line naming the attribute, and the exit
# status is 1 even if the drive had been recovered.
#
# Time: rung 0 has its own allowance, GATE_SECS = 1200 s of wall-clock time for
# the readiness gate (each query and each sleep is capped at the time left, so
# the gate ends within 10 s of that) plus a few bounded sysfs writes and checks
# (at most 120 s in all), and that time
# is NOT charged to the budget below. Then one overall budget (BUDGET=1500 s).
# Every wait stops at it, and no
# rung starts unless RUNG_RESERVE=480 s remain (`deadline`): rung B's port-off
# 5 s + outcome wait 240 s + mount start 90 s + mount check 15 s + SMART 120 s
# = 470 s. SMART is skipped (smart_health "skipped") when less than 130 s is
# left. usbreset (60 s), udevadm settle (35 s), systemctl start (90 s), the
# mountpoint touch (15 s) and smartctl (120 s) run under `timeout`, so a
# command already running when the budget runs out overruns it by at most its
# own limit. The honest worst case: the budget, plus at most one such limit,
# stays inside the unit's TimeoutStartSec=55min: 1200 + 120 + 1500 + 120 =
# 2940 s = 49 min, with 6 min to spare. That is the hard stop: systemd
# then sends SIGTERM (the handler puts attributes back) and waits
# TimeoutStopSec (default 90 s) before SIGKILL, so the unit ends within
# 56.5 min. A sysfs write the kernel never returns from cannot be bounded from
# userspace at all; only that SIGKILL ends it.
#
# Exit 0: already_mounted, mounted_no_reset, recovered_rung_A, recovered_rung_B.
# Exit 1: everything else (including release_failed and release_deferred_not_ready).
#
# Test seam: BDR_ROOT re-roots /sys, /dev, /proc and /var/lib (commands come
# from PATH); with it, BDR_BUDGET_SECONDS, BDR_SMART_MIN_SECONDS and
# BDR_GATE_SECONDS may replace the budget constants. It is IGNORED when running as uid 0 unless BDR_TEST_MODE=1 is
# also set, so a privileged run can never be redirected by its environment
# (pattern: scripts/office2/restic-backup.sh). Tests:
# tests/system/backup_drive_recovery/.
set -uo pipefail

VENDOR=1058
PRODUCT=2625
MOUNT=/mnt/backups
MOUNT_UNIT=mnt-backups.mount
LABEL=backups
POLL=5               # seconds between checks
QUIESCE_SECS=300     # one quiescence wait
OUTCOME_SECS=240     # one rung's outcome wait
FAIL_HOLD_SECS=60    # a 0-byte idle disk must stay so this long to count as failed
PORT_OFF_SECS=5
BUDGET=1500          # whole run; TimeoutStartSec=30min leaves 300 s for cleanup
RUNG_RESERVE=480     # rung B: port-off + outcome wait + mount + check + SMART (470 s)
SMART_MIN=130        # skip SMART with less than this left
SETTLE_HOLD_SECS=15  # iorequest_cnt must stay unchanged this long
GATE_SECS=1200       # rung 0: wait this long for systemd to be running/degraded
WRITE_LIMIT=10       # rung 0: every sysfs write runs under `timeout` this long
QUIRK_PREFIX="${VENDOR}:${PRODUCT}:"
SELF_UNIT=backup-drive-recover.service

log() { printf '[backup-drive-recover] %s\n' "$*"; }

ROOT=""
if [[ -n ${BDR_ROOT:-} ]]; then
  if [[ $(id -u) == 0 && ${BDR_TEST_MODE:-} != 1 ]]; then
    log "BDR_ROOT ignored: running as uid 0 without BDR_TEST_MODE=1; using the real system paths"
  else
    ROOT=${BDR_ROOT%/}
  fi
fi
if [[ -n $ROOT && ${BDR_BUDGET_SECONDS:-} =~ ^[0-9]+$ ]]; then
  BUDGET=$BDR_BUDGET_SECONDS
fi
if [[ -n $ROOT && ${BDR_SMART_MIN_SECONDS:-} =~ ^[0-9]+$ ]]; then
  SMART_MIN=$BDR_SMART_MIN_SECONDS
fi
if [[ -n $ROOT && ${BDR_GATE_SECONDS:-} =~ ^[0-9]+$ ]]; then
  GATE_SECS=$BDR_GATE_SECONDS
fi
SYS=$ROOT/sys
DEV=$ROOT/dev
PROC=$ROOT/proc
STATE_DIR=$ROOT/var/lib/backup-drive-recover
STATUS_FILE=$STATE_DIR/last.json
LABEL_PATH=$DEV/disk/by-label/$LABEL
QUIRKS_FILE=$SYS/module/usb_storage/parameters/quirks
DRIVERS_PROBE=$SYS/bus/usb/drivers_probe

OUTCOME=error      # overwritten by finish(); "error" survives only an unexpected exit
RUNG=""
SMART=""
USB2_FALLBACK=false
EVIDENCE=()
INTERRUPTED=0
RESTORE_FAILED=0
declare -A DIRTY=()   # sysfs attribute -> value that puts it back
RESTORE_ORDER=()      # attributes in the order they were changed
SLEPT=0
T_OFFSET=0            # time spent in rung 0, not charged to BUDGET
RELEASE_OUTCOME=not_run
RELEASE_QUIRKS_BEFORE=""
RELEASE_QUIRKS_AFTER=""
RELEASE_PROBED=()
RELEASE_MULTI_USER=null
RELEASE_OTHER_JOBS=null
RELEASE_QUIRK_CLEARED=false
RELEASE_DOCKER=null
RELEASE_TAILSCALED=null
RELEASE_UPTIME=""
DRIVE=""
PORT=""
PEER=""

# --- time -------------------------------------------------------------------

# Seconds used so far. SECONDS is wall time; SLEPT counts the sleeps (they are
# the same in production; tests replace sleep with a no-op).
elapsed() { if (( SECONDS > SLEPT )); then echo "$SECONDS"; else echo "$SLEPT"; fi; }
remaining() { echo $(( BUDGET - ( $(elapsed) - T_OFFSET ) )); }
nap() { sleep "$1"; SLEPT=$(( SLEPT + $1 )); }

# --- status file ------------------------------------------------------------

json_str() {
  local s
  s=$(printf '%s' "$1" | tr -d '\000-\010\013\014\016-\037')
  s=${s//\\/\\\\}
  s=${s//\"/\\\"}
  s=${s//$'\t'/\\t}
  s=${s//$'\n'/\\n}
  s=${s//$'\r'/\\r}
  printf '"%s"' "$s"
}

json_or_null() { if [[ -n $1 ]]; then json_str "$1"; else printf 'null'; fi; }

# The `release` object: rung 0's outcome and what it saw and did.
release_json() {
  local i first=1 sd=null jobs_json=null
  # An unknown job count ("?") is JSON null, never a bare token.
  [[ $RELEASE_OTHER_JOBS =~ ^[0-9]+$ ]] && jobs_json=$RELEASE_OTHER_JOBS
  if [[ $RELEASE_OUTCOME == held_released ]]; then
    scan_drives
    sd=false
    [[ ${#DRIVES[@]} -eq 1 && -n $(block_devs "${DRIVES[0]}") ]] && sd=true
  fi
  printf '{"outcome": %s, "quirks_before": %s, "quirks_after": %s, "interfaces_probed": [' \
    "$(json_str "$RELEASE_OUTCOME")" "$(json_str "$RELEASE_QUIRKS_BEFORE")" "$(json_str "$RELEASE_QUIRKS_AFTER")"
  for i in "${RELEASE_PROBED[@]}"; do
    [[ $first == 1 ]] || printf ', '
    first=0
    json_str "$i"
  done
  printf '], "quirk_cleared": %s, "sd_registered": %s, "multi_user_active": %s, "other_jobs": %s, "docker_active": %s, "tailscaled_active": %s, "uptime_seconds": %s}' \
    "$RELEASE_QUIRK_CLEARED" "$sd" "$RELEASE_MULTI_USER" "$jobs_json" "$RELEASE_DOCKER" "$RELEASE_TAILSCALED" "$(json_or_null "$RELEASE_UPTIME")"
}

write_status() {
  local tmp boot_id e first=1
  boot_id=$(cat "$PROC/sys/kernel/random/boot_id" 2>/dev/null || true)
  if ! tmp=$(mktemp "$STATE_DIR/.last.json.XXXXXX" 2>/dev/null); then
    log "WARNING: cannot write $STATUS_FILE ($STATE_DIR missing or unwritable)" >&2
    return 0
  fi
  {
    printf '{\n'
    printf '  "checked_at_utc": %s,\n' "$(json_str "$(date -u +%Y-%m-%dT%H:%M:%SZ)")"
    printf '  "outcome": %s,\n' "$(json_str "$OUTCOME")"
    printf '  "rung": %s,\n' "$(json_or_null "$RUNG")"
    printf '  "usb2_fallback": %s,\n' "$USB2_FALLBACK"
    printf '  "smart_health": %s,\n' "$(json_or_null "$SMART")"
    printf '  "boot_id": %s,\n' "$(json_or_null "$boot_id")"
    printf '  "release": %s,\n' "$(release_json)"
    printf '  "evidence": ['
    for e in "${EVIDENCE[@]}"; do
      [[ $first == 1 ]] || printf ','
      first=0
      printf '\n    %s' "$(json_str "$e")"
    done
    printf '\n  ]\n}\n'
  } > "$tmp"
  chmod 0644 "$tmp"
  mv -f "$tmp" "$STATUS_FILE"
}

add_evidence() { EVIDENCE+=("$1"); log "evidence: $1"; }

# --- sysfs writes and their put-back ------------------------------------------

sysfs_write() {  # value path
  log "+ echo $1 > $2"
  if ! printf '%s\n' "$1" > "$2" 2>/dev/null; then
    log "WARNING: write of $1 to $2 failed"
    return 1
  fi
}

# A write that changes the drive's state; recorded so the exit handler can
# put it back. Recorded BEFORE the write: a write that half-applied still
# gets put back.
disrupt() {  # value restore-value path
  if [[ -z ${DIRTY[$3]+x} ]]; then RESTORE_ORDER+=("$3"); fi
  DIRTY[$3]=$2
  sysfs_write "$1" "$3"
}

undo() {  # path: put it back now, in the normal flow
  local v=${DIRTY[$1]:-}
  [[ -n $v ]] || return 0
  if sysfs_write "$v" "$1"; then unset 'DIRTY[$1]'; else return 1; fi
}

# Put-back order: reauthorize, then the SuperSpeed port, then its USB2 peer
# (the reverse of how rung B turns them off).
restore_attrs() {
  local p order=()
  for p in "${RESTORE_ORDER[@]}"; do [[ $p == */authorized ]] && order+=("$p"); done
  [[ -n $PORT && -n ${DIRTY[$PORT/disable]+x} ]] && order+=("$PORT/disable")
  for p in "${RESTORE_ORDER[@]}"; do
    [[ $p == */authorized || $p == "$PORT/disable" ]] || order+=("$p")
  done
  for p in "${order[@]}"; do
    [[ -n ${DIRTY[$p]:-} ]] || continue
    log "restoring $p to ${DIRTY[$p]}"
    if ! undo "$p"; then
      RESTORE_FAILED=1
      add_evidence "restore failed: could not write ${DIRTY[$p]} to $p"
    fi
  done
}

on_signal() { INTERRUPTED=1; log "received SIG$1; putting changed attributes back"; exit 143; }

on_exit() {
  local rc=$?
  trap '' TERM INT
  restore_attrs
  if [[ $INTERRUPTED == 1 && $OUTCOME == error ]]; then OUTCOME=interrupted; fi
  if [[ $RESTORE_FAILED == 1 ]]; then
    OUTCOME=restore_failed
    log "outcome=restore_failed: a changed attribute could not be put back; see evidence"
  fi
  write_status
  if [[ $RESTORE_FAILED == 1 ]]; then exit 1; fi
  exit "$rc"
}

trap on_exit EXIT
trap 'on_signal TERM' TERM
trap 'on_signal INT' INT

finish() {  # outcome exit-code
  OUTCOME=$1
  log "outcome=$1${RUNG:+ rung=$RUNG}"
  exit "$2"
}

# --- small readers ----------------------------------------------------------

rd() { local v; v=$(cat -- "$1" 2>/dev/null) || v="?"; printf '%s' "${v//$'\n'/ }"; }

real_mounted() {
  timeout 15 stat "$MOUNT/." >/dev/null 2>&1 || true   # fire the automount, if any
  findmnt -n -t ext4 --mountpoint "$MOUNT" >/dev/null 2>&1
}

label_present() { [[ -L $LABEL_PATH || -e $LABEL_PATH ]]; }

# Bounded wait for udev to finish, then the label check.
label_after_settle() {
  timeout 35 udevadm settle --timeout=30 >/dev/null 2>&1 || true
  label_present
}

start_mount() {
  log "+ systemctl start $MOUNT_UNIT"
  timeout 90 systemctl start "$MOUNT_UNIT" || log "WARNING: systemctl start $MOUNT_UNIT failed or timed out"
}

# Sets DRIVES to the real sysfs dirs of every 1058:2625 USB device.
scan_drives() {
  local d
  DRIVES=()
  for d in "$SYS"/bus/usb/devices/*; do
    [[ -f $d/idVendor && -f $d/idProduct ]] || continue
    [[ $(rd "$d/idVendor") == "$VENDOR" && $(rd "$d/idProduct") == "$PRODUCT" ]] || continue
    DRIVES+=("$(readlink -f -- "$d")")
  done
}

# Prints the block device names (sdX) attached under USB device dir $1.
block_devs() {
  local b rp
  for b in "$SYS"/block/*; do
    [[ -e $b ]] || continue
    rp=$(readlink -f -- "$b")
    [[ $rp == "$1"/* ]] && printf '%s\n' "${b##*/}"
  done
}

# Partitions of block device $1.
partitions() {
  local p
  for p in "$SYS/block/$1/$1"*; do
    [[ -f $p/partition ]] && printf '%s\n' "${p##*/}"
  done
}

# The SCSI host (hostN) block device $1 hangs off.
scsi_host_of() {
  local path part
  path=$(readlink -f -- "$SYS/block/$1/device" 2>/dev/null) || return 1
  IFS=/ read -ra parts <<<"$path"
  for part in "${parts[@]}"; do
    [[ $part =~ ^host[0-9]+$ ]] && { printf '%s\n' "$part"; return 0; }
  done
  return 1
}

# Positive evidence that block device $1 is idle: SCSI device running or
# offline, nothing in flight, and its SCSI host running (no error handling).
quiescent() {
  local state a b host
  state=$(rd "$SYS/block/$1/device/state")
  [[ $state == running || $state == offline ]] || return 1
  read -r a b 2>/dev/null < "$SYS/block/$1/inflight" || return 1
  [[ $a == 0 && $b == 0 ]] || return 1
  host=$(scsi_host_of "$1") || return 1
  [[ $(rd "$SYS/class/scsi_host/$host/state") == running ]]
}

lsusb_line() {  # busnum devpath devnum
  local port=${2##*.}
  lsusb -t 2>/dev/null | awk -v bus="$1" -v port="$port" -v dev="$3" '
    /^\/:  Bus/ {
      match($0, /Bus [0-9]+/); b = substr($0, RSTART + 4, RLENGTH - 4) + 0
      inbus = (b == bus + 0); next
    }
    inbus && $0 ~ ("Port 0*" port ": Dev 0*" dev ",") { sub(/^[ |_]+/, ""); print; exit }'
}

capture_evidence() {  # tag
  local tag=$1 drive blk line any=0
  scan_drives
  if [[ ${#DRIVES[@]} -ne 1 ]]; then
    add_evidence "$tag: ${#DRIVES[@]} matching USB devices present"
    return 0
  fi
  drive=${DRIVES[0]}
  add_evidence "$tag: usb=${drive##*/} speed=$(rd "$drive/speed")M busnum=$(rd "$drive/busnum") devnum=$(rd "$drive/devnum")"
  line=$(lsusb_line "$(rd "$drive/busnum")" "$(rd "$drive/devpath")" "$(rd "$drive/devnum")")
  add_evidence "$tag: lsusb: ${line:-no matching line}"
  while read -r blk; do
    [[ -n $blk ]] || continue
    any=1
    add_evidence "$tag: blk=$blk size=$(rd "$SYS/block/$blk/size") state=$(rd "$SYS/block/$blk/device/state") ioerr_cnt=$(rd "$SYS/block/$blk/device/ioerr_cnt") iotmo_cnt=$(rd "$SYS/block/$blk/device/iotmo_cnt") inflight=$(rd "$SYS/block/$blk/inflight" | tr -s ' ')"
  done < <(block_devs "$drive")
  [[ $any == 1 ]] || add_evidence "$tag: no block device attached"
}

# Derive the device's port and its USB2/USB3 peer from sysfs and check they
# belong to it. Sets PORT and PEER.
#
# Only root-hub ports are accepted (port name usb<bus>-port<N>, peer likewise).
# The planned powered hub with per-port power switching (#1185) puts the
# drive behind a hub, whose ports are named <hub>-port<N>; this check, and
# rung B, will need extending for that.
derive_ports() {  # drive
  local drive=$1 name busnum devpath parent expected
  name=${drive##*/}
  busnum=$(rd "$drive/busnum")
  devpath=$(rd "$drive/devpath")
  if [[ $name == *.* ]]; then parent=${name%.*}; else parent="usb$busnum"; fi
  expected="$parent-port${devpath##*.}"
  PORT=$(readlink -f -- "$drive/port" 2>/dev/null) || PORT=""
  PEER=""
  if [[ -z $PORT || ! -d $PORT || ${PORT##*/} != "$expected" || ${PORT%/*/*} != "${drive%/*}" ]]; then
    log "port of $name is '${PORT:-none}', expected $expected under ${drive%/*}"
    return 1
  fi
  PEER=$(readlink -f -- "$PORT/peer" 2>/dev/null) || PEER=""
  if [[ -z $PEER || ! -d $PEER || ! ${PEER##*/} =~ ^usb[0-9]+-port[0-9]+$ ]]; then
    log "port ${PORT##*/} has no usable peer ('${PEER:-none}')"
    return 1
  fi
  if [[ $(readlink -f -- "$PEER/peer" 2>/dev/null) != "$PORT" ]]; then
    log "peer ${PEER##*/} does not point back at ${PORT##*/}"
    return 1
  fi
  if [[ ! -f $PORT/disable || ! -f $PEER/disable ]]; then
    log "port ${PORT##*/} or peer ${PEER##*/} has no disable attribute"
    return 1
  fi
  log "ports: ${PORT##*/} (peer ${PEER##*/}), derived from sysfs"
}

# SCSI hosts of USB device $1 (hostN), registered disk or not.
drive_hosts() {
  local h
  for h in "$1"/*:*/host[0-9]*; do
    [[ -d $h ]] && printf '%s\n' "${h##*/}"
  done
}

# True when no SCSI host of drive $1 is in any state but running (error
# recovery, cancel, deletion). A drive with no host at all passes.
hosts_running() {
  local h
  while read -r h; do
    [[ -n $h ]] || continue
    [[ $(rd "$SYS/class/scsi_host/$h/state") == running ]] || return 1
  done < <(drive_hosts "$1")
  return 0
}

# Wait (bounded by QUIESCE_SECS and the budget) for positive evidence that
# the drive is idle: exactly one drive, at least one registered block device,
# each quiescent, and every iorequest_cnt unchanged for SETTLE_HOLD_SECS. No
# block device is "unknown", not idle. Sets DRIVE.
#
# MODE B only: no block device for the WHOLE wait, with no SCSI host of the
# drive in recovery, also passes (EMPTY_OK=1): nothing can be mounted from it
# and the port cycle is the escalation. When the wait ends in that state in
# any other mode, GATE_EMPTY_STABLE=1 tells the caller.
quiesce_gate() {  # mode: A | B
  local mode=$1 waited=0 blk ok any sig prev="" since=0 empty_all=1 cnt
  EMPTY_OK=0
  GATE_EMPTY_STABLE=0
  while :; do
    scan_drives
    any=0
    if [[ ${#DRIVES[@]} -eq 1 ]]; then
      ok=1 sig=""
      while read -r blk; do
        [[ -n $blk ]] || continue
        any=1
        quiescent "$blk" || ok=0
        cnt=$(rd "$SYS/block/$blk/device/iorequest_cnt")
        [[ $cnt =~ ^(0x)?[0-9a-fA-F]+$ ]] || ok=0
        sig+="$blk=$cnt "
      done < <(block_devs "${DRIVES[0]}")
      if [[ $any == 1 && $ok == 1 ]]; then
        if [[ $sig != "$prev" ]]; then
          prev=$sig
          since=$waited
        elif (( waited - since >= SETTLE_HOLD_SECS )); then
          DRIVE=${DRIVES[0]}
          return 0
        fi
      else
        prev=""
      fi
    else
      prev=""
    fi
    [[ $any == 1 || ${#DRIVES[@]} -ne 1 ]] && empty_all=0
    [[ $waited == 0 ]] && log "waiting for a registered, idle disk (no I/O in flight, no error handling, iorequest_cnt steady for ${SETTLE_HOLD_SECS} s)"
    if (( waited >= QUIESCE_SECS || $(remaining) <= 0 )); then
      if [[ $empty_all == 1 && ${#DRIVES[@]} -eq 1 ]] && hosts_running "${DRIVES[0]}"; then
        if [[ $mode == B ]]; then
          log "no block device for ${waited} s and no SCSI host in recovery: nothing can be mounted; the port cycle may run"
          DRIVE=${DRIVES[0]}
          EMPTY_OK=1
          return 0
        fi
        GATE_EMPTY_STABLE=1
      fi
      log "no positive evidence of quiescence within ${waited} s"
      return 1
    fi
    nap "$POLL"
    waited=$(( waited + POLL ))
  done
}

budget_allows() {  # what
  local r
  r=$(remaining)
  if (( r < RUNG_RESERVE )); then
    log "$1: ${r} s of the ${BUDGET} s budget left, ${RUNG_RESERVE} s needed; not starting it"
    return 1
  fi
}

# The drive is back (label present): mount it the normal way.
take_mount_path() {
  if [[ -z $RUNG ]]; then
    log "label $LABEL present without a reset"
    start_mount
    real_mounted && finish mounted_no_reset 0
    finish mount_failed 1
  fi
  recovered "$RUNG"
}

# Re-check everything that makes a disruptive write safe, immediately before
# it: one drive, label (recovered -> mount path), nothing of it mounted
# (fail closed if /proc/mounts cannot be read), still the 0-byte signature.
# Sets DRIVE. Mode "check" is the first look, before any wait. With no block
# device: mode A returns 3 (back to the bounded wait); mode B returns 0 only
# if the gate established EMPTY_OK and no SCSI host is in recovery, else 3.
pre_write_guards() {  # mode: check | A | B
  local mode=$1 mounts blk name
  scan_drives
  [[ ${#DRIVES[@]} -eq 0 ]] && finish drive_absent 1
  if [[ ${#DRIVES[@]} -gt 1 ]]; then
    log "matching devices: ${DRIVES[*]##*/}"
    finish ambiguous 1
  fi
  DRIVE=${DRIVES[0]}
  label_present && take_mount_path
  if ! mounts=$(cat -- "$PROC/mounts" 2>/dev/null); then
    log "cannot read $PROC/mounts; refusing to reset a device that may be in use"
    finish mounts_unreadable 1
  fi
  mapfile -t BLKS < <(block_devs "$DRIVE")
  if [[ ${#BLKS[@]} -eq 0 && $mode != check ]]; then
    if [[ $mode == B && ${EMPTY_OK:-0} == 1 ]] && hosts_running "$DRIVE"; then
      return 0
    fi
    log "no block device registered now; back to the bounded wait"
    return 3
  fi
  for blk in "${BLKS[@]}"; do
    mapfile -t names < <(printf '%s\n' "$blk"; partitions "$blk")
    for name in "${names[@]}"; do
      if awk -v d="/dev/$name" '$1 == d { found = 1 } END { exit !found }' <<<"$mounts"; then
        log "/dev/$name is mounted; refusing to reset a device in use"
        finish in_use 1
      fi
    done
  done
  for blk in "${BLKS[@]}"; do
    if [[ $(rd "$SYS/block/$blk/size") != 0 ]]; then
      label_after_settle && take_mount_path
      log "$blk reports capacity but no $LABEL label: not the 0-byte wedge, so no reset"
      finish not_wedged 1
    fi
  done
}

# Bounded wait, then the guards, repeated while the guards find no block
# device (each pass costs at least one poll and the gate stops at the budget,
# so this ends). 0: safe to write now. 1: the gate gave up.
prepare() {  # mode: A | B
  local rc
  while :; do
    quiesce_gate "$1" || return 1
    pre_write_guards "$1"
    rc=$?
    [[ $rc == 0 ]] && return 0
    nap "$POLL"
  done
}

# Wait for the label (0) or a definite failure (1): a block device at 0 bytes,
# idle, continuously for FAIL_HOLD_SECS. Timeout or budget: 2. Checks only.
outcome_wait() {
  local waited=0 blk failing since=-1 failing_blk=""
  while (( waited < OUTCOME_SECS && $(remaining) > 0 )); do
    nap "$POLL"
    waited=$(( waited + POLL ))
    label_present && return 0
    failing=""
    scan_drives
    if [[ ${#DRIVES[@]} -eq 1 ]]; then
      while read -r blk; do
        [[ -n $blk ]] || continue
        if [[ $(rd "$SYS/block/$blk/size") == 0 ]] && quiescent "$blk"; then failing=$blk; fi
      done < <(block_devs "${DRIVES[0]}")
    fi
    if [[ -z $failing || $failing != "$failing_blk" ]]; then
      failing_blk=$failing
      since=$waited
      continue
    fi
    if (( waited - since >= FAIL_HOLD_SECS )); then
      log "definite failure: $failing attached at 0 bytes and idle for ${FAIL_HOLD_SECS} s"
      return 1
    fi
  done
  log "no outcome within ${waited} s"
  return 2
}

recovered() {  # rung
  local drive="" blk="" line
  scan_drives
  if [[ ${#DRIVES[@]} -eq 1 ]]; then
    drive=${DRIVES[0]}
    if [[ $(rd "$drive/speed") == 480 ]]; then
      USB2_FALLBACK=true
      log "drive came back on USB2 (480M), not SuperSpeed: counted as success, recorded as usb2_fallback"
    fi
  fi
  capture_evidence "after rung $1"
  log "mounting with $(remaining) s of the ${BUDGET} s budget left"
  start_mount
  real_mounted || finish mount_failed 1
  [[ -n $drive ]] && blk=$(block_devs "$drive" | head -n 1)
  if [[ -n $blk ]] && (( $(remaining) < SMART_MIN )); then
    SMART=skipped
    log "SMART skipped: $(remaining) s of the budget left, ${SMART_MIN} s needed"
  elif [[ -n $blk ]]; then
    log "+ smartctl -H -d sat /dev/$blk (diagnostic only)"
    line=$(timeout 120 smartctl -H -d sat "/dev/$blk" 2>&1 | grep -i 'overall-health' || true)
    SMART=${line##*: }
    SMART=${SMART:-unknown}
    log "SMART health: $SMART"
  fi
  finish "recovered_rung_$1" 0
}

# --- rung 0: release the boot quirk (kg-automation#1242) ------------------------

# A sysfs write that cannot hang the run: under `timeout`, value as is.
# $1 value (printf %s), $2 path. The announcement uses the same "+ echo"
# shape as sysfs_write.
bounded_write() {
  log "+ echo $1 > $2"
  timeout "$WRITE_LIMIT" sh -c 'printf "%s" "$1" > "$2"' _ "$1" "$2" 2>/dev/null
}

# Prints the interface names (<dev>:<cfg>.<n>) of USB device dir $1 that have
# no driver bound.
unbound_interfaces() {
  local i
  for i in "$1"/*:*; do
    [[ -d $i ]] || continue
    [[ -L $i/driver || -e $i/driver ]] || printf '%s\n' "${i##*/}"
  done
}

# Prints $1 (a comma-separated quirks string) without any 1058:2625: entry.
strip_our_entry() {
  local IFS=, e arr=() out=()
  read -ra arr <<<"$1"
  for e in "${arr[@]}"; do
    [[ -z $e || $e == "$QUIRK_PREFIX"* ]] || out+=("$e")
  done
  printf '%s' "${out[*]}"
}

has_our_entry() {
  local IFS=, e arr=()
  read -ra arr <<<"$1"
  for e in "${arr[@]}"; do
    [[ $e == "$QUIRK_PREFIX"* ]] && return 0
  done
  return 1
}

# Number of systemd jobs other than this unit's own start job, or "?" when the
# queue cannot be read. `list-jobs --no-legend` prints "JOB UNIT TYPE STATE"
# rows; only rows whose first field is a number and whose second is a unit name
# count (so a legend or a "N jobs listed." footer never does), whatever the
# column padding.
other_jobs() {  # time limit
  local out
  out=$(timeout "$1" systemctl list-jobs --no-legend 2>/dev/null) || { echo "?"; return 0; }
  awk -v self="$SELF_UNIT" '
    $1 ~ /^[0-9]+$/ && $2 ~ /\.(service|target|timer|socket|mount|automount|path|swap|slice|scope|device)$/ {
      if ($2 != self) n++
    }
    END { print n + 0 }' <<<"$out"
}

# Wait for the system to have finished starting up: multi-user.target active and
# no queued job but our own (`is-system-running` reads "starting" while our own
# oneshot start job is queued, so it would never pass). Bounded by wall-clock
# time (GATE_SECS from now); each query and each sleep is capped at the time
# left. 0 when ready, 1 when the time ran out first. Records what it saw.
readiness_gate() {
  local t0 left lim jobs first=1
  t0=$(elapsed)
  while :; do
    left=$(( GATE_SECS - ( $(elapsed) - t0 ) ))
    (( left <= 0 )) && return 1
    lim=$(( left < WRITE_LIMIT ? left : WRITE_LIMIT ))
    RELEASE_MULTI_USER=false
    jobs="?"
    if timeout "$lim" systemctl is-active --quiet multi-user.target 2>/dev/null; then
      RELEASE_MULTI_USER=true
      left=$(( GATE_SECS - ( $(elapsed) - t0 ) ))
      lim=$(( left < WRITE_LIMIT ? left : WRITE_LIMIT ))
      (( lim < 1 )) && lim=1
      jobs=$(other_jobs "$lim")
      RELEASE_OTHER_JOBS=$jobs
      [[ $jobs == 0 ]] && return 0
    fi
    [[ $first == 1 ]] && log "startup not finished (multi-user.target active: $RELEASE_MULTI_USER, other queued jobs: $jobs); waiting up to ${GATE_SECS} s before releasing the drive"
    first=0
    left=$(( GATE_SECS - ( $(elapsed) - t0 ) ))
    (( left <= 0 )) && return 1
    nap $(( left < POLL ? left : POLL ))
  done
}

release_finish() {  # outcome: record it; for failures the run ends here
  RELEASE_OUTCOME=$1
  log "release: $1"
  case $1 in
    release_failed|release_deferred_not_ready) finish "$1" 1 ;;
  esac
}

release_step() {
  local quirks="" want_clear=0 unbound=() intf n=0 started
  started=$(elapsed)
  if [[ -r $QUIRKS_FILE ]]; then
    quirks=$(cat -- "$QUIRKS_FILE" 2>/dev/null || true)
    quirks=${quirks//$'\n'/}
  else
    log "release: $QUIRKS_FILE is not readable (usb_storage not loaded?); treating the quirks as empty"
  fi
  RELEASE_QUIRKS_BEFORE=$quirks
  RELEASE_QUIRKS_AFTER=$quirks
  RELEASE_UPTIME=$(cut -d' ' -f1 "$PROC/uptime" 2>/dev/null || true)
  scan_drives
  if [[ ${#DRIVES[@]} -gt 1 ]]; then release_finish ambiguous; return 0; fi
  has_our_entry "$quirks" && want_clear=1
  if [[ ${#DRIVES[@]} -eq 0 ]]; then
    # No drive now, but a quirk left set would make a drive plugged in later
    # (while this boot's usb-storage stays loaded) be ignored.
    if [[ $want_clear == 0 ]]; then release_finish drive_absent; return 0; fi
    unbound=()
  else
    mapfile -t unbound < <(unbound_interfaces "${DRIVES[0]}")
  fi
  if [[ $want_clear == 0 && ${#unbound[@]} -eq 0 ]]; then
    release_finish already_released
    return 0
  fi
  add_evidence "release: held_quirk=$want_clear quirks='$quirks' unbound_interfaces='${unbound[*]}' uptime_s=${RELEASE_UPTIME:-?}"
  if ! readiness_gate; then
    release_finish release_deferred_not_ready
    return 0
  fi
  if timeout 10 systemctl is-active --quiet docker.service; then RELEASE_DOCKER=true; else RELEASE_DOCKER=false; fi
  if timeout 10 systemctl is-active --quiet tailscaled.service; then RELEASE_TAILSCALED=true; else RELEASE_TAILSCALED=false; fi
  add_evidence "release: multi_user_active=$RELEASE_MULTI_USER other_jobs=$RELEASE_OTHER_JOBS docker_active=$RELEASE_DOCKER tailscaled_active=$RELEASE_TAILSCALED"
  if [[ $want_clear == 1 ]]; then
    local new back
    new=$(strip_our_entry "$quirks")
    # An empty value is written as a bare newline: a zero-length write may
    # never reach the kernel's store method. The readback strips newlines.
    log "+ quirks <- '$new' (was '$quirks')"
    if ! timeout "$WRITE_LIMIT" sh -c 'printf "%s" "$1" > "$2"' _ "${new:-$'\n'}" "$QUIRKS_FILE" 2>/dev/null; then
      add_evidence "release: could not write the quirks parameter"
      release_finish release_failed
      return 0
    fi
    back=$(cat -- "$QUIRKS_FILE" 2>/dev/null || echo "?unreadable?")
    back=${back//$'\n'/}
    RELEASE_QUIRKS_AFTER=$back
    if [[ $back != "$new" ]]; then
      add_evidence "release: quirks readback '$back' differs from the written '$new'"
      release_finish release_failed
      return 0
    fi
    RELEASE_QUIRK_CLEARED=true
    if [[ ${#DRIVES[@]} -eq 0 ]]; then
      release_finish drive_absent
      return 0
    fi
    # Re-list: the device may have re-enumerated while we waited.
    scan_drives
    if [[ ${#DRIVES[@]} -ne 1 ]]; then
      add_evidence "release: ${#DRIVES[@]} matching devices after clearing the quirk"
      RELEASE_OUTCOME=held_released
      return 0
    fi
    mapfile -t unbound < <(unbound_interfaces "${DRIVES[0]}")
  fi
  # The documented journal marker: kernel attach times are compared against it.
  [[ ${#unbound[@]} -gt 0 ]] && log "release: held_released"
  for intf in "${unbound[@]}"; do
    [[ -n $intf ]] || continue
    if bounded_write "$intf" "$DRIVERS_PROBE"; then
      RELEASE_PROBED+=("$intf")
      n=$(( n + 1 ))
    else
      add_evidence "release: could not write $intf to $DRIVERS_PROBE"
      release_finish release_failed
      return 0
    fi
  done
  add_evidence "release: quirk cleared=$want_clear interfaces_probed=$n (gate+writes took $(( $(elapsed) - started )) s)"
  RELEASE_OUTCOME=held_released
  [[ $n == 0 ]] && log "release: held_released"
}

# --- 0. already fine? ---------------------------------------------------------

log "start: looking for $MOUNT (USB $VENDOR:$PRODUCT, label $LABEL); budget ${BUDGET} s"
release_step
T_OFFSET=$(elapsed)   # rung 0's time (gate wait included) is not charged to BUDGET
if real_mounted; then
  finish already_mounted 0
fi
if label_present; then
  log "label $LABEL present"
  start_mount
  real_mounted && finish mounted_no_reset 0
  finish mount_failed 1
fi

# --- 1. locate the device -----------------------------------------------------

scan_drives
[[ ${#DRIVES[@]} -eq 0 ]] && finish drive_absent 1
if [[ ${#DRIVES[@]} -gt 1 ]]; then
  log "matching devices: ${DRIVES[*]##*/}"
  finish ambiguous 1
fi
DRIVE=${DRIVES[0]}
log "drive: ${DRIVE##*/} ($DRIVE)"
capture_evidence "before rung A"

# --- 2. guards ----------------------------------------------------------------

pre_write_guards check
derive_ports "$DRIVE" || finish port_mismatch 1

# --- 3/4. rung A --------------------------------------------------------------

# Before any reset, the 0-byte disk must be registered: the empty-device
# exception applies only after our own usbreset.
prepare A || finish quiesce_timeout 1
budget_allows "rung A" || finish deadline 1
RUNG=A
USBRESET_OK=0   # set only when this run's usbreset ran and returned 0
busnum=$(rd "$DRIVE/busnum")
devnum=$(rd "$DRIVE/devnum")
if [[ $busnum =~ ^[0-9]+$ && $devnum =~ ^[0-9]+$ ]]; then
  # usbutils' usbreset (Ubuntu 24.04) takes BBB/DDD, PPPP:VVVV or a product
  # name, and itself opens /dev/bus/usb/BBB/DDD for USBDEVFS_RESET. A full
  # /dev path would be taken as a product name and match nothing.
  node=$(printf '%03d/%03d' "$((10#$busnum))" "$((10#$devnum))")
  log "rung A: + usbreset $node (USBDEVFS_RESET on /dev/bus/usb/$node)"
  if timeout 60 usbreset "$node"; then
    USBRESET_OK=1
  else
    log "WARNING: usbreset exited $? (124: timed out)"
  fi
else
  log "rung A: busnum/devnum unreadable ('$busnum'/'$devnum'); skipping usbreset"
fi
nap "$POLL"
label_present && recovered A
# The reset re-probes the device. Wait for that to finish before the next
# write. If no disk comes back at all (and no SCSI host is in recovery), skip
# the authorized write and escalate to the port cycle; otherwise stop.
if prepare A; then
  AUTH="$DRIVE/authorized"
  disrupt 0 1 "$AUTH"
  nap 1
  undo "$AUTH"
  outcome_wait && recovered A
  capture_evidence "after rung A"
elif [[ $GATE_EMPTY_STABLE == 1 && $USBRESET_OK == 1 ]]; then
  capture_evidence "after rung A"
  log "no block device came back after usbreset; skipping the authorized write"
elif [[ $GATE_EMPTY_STABLE == 1 ]]; then
  # The empty-device exception rests on this run's own reset having
  # deregistered the disk. Without it, an empty device is unexplained.
  capture_evidence "after rung A"
  add_evidence "usbreset was not performed (skipped or failed) in this run, so no block device is not explained by it; no port cycle"
  finish quiesce_timeout 1
else
  capture_evidence "after rung A"
  finish quiesce_timeout 1
fi

# --- 5. rung B ----------------------------------------------------------------

capture_evidence "before rung B"
prepare B || finish quiesce_timeout 1
derive_ports "$DRIVE" || finish port_mismatch 1
budget_allows "rung B" || finish deadline 1
RUNG=B
log "rung B: port cycle ${PORT##*/} with USB2 peer ${PEER##*/}"
disrupt 1 0 "$PEER/disable"
disrupt 1 0 "$PORT/disable"
nap "$PORT_OFF_SECS"
# Re-enable the SuperSpeed port first, then the peer; the exit handler
# retries whichever of these fails.
undo "$PORT/disable"
undo "$PEER/disable"
outcome_wait && recovered B
capture_evidence "after rung B"

finish needs_physical_replug 1
