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
#   0. /mnt/backups really mounted (ext4, not just the autofs trigger)?
#      -> already_mounted. Label present? -> start the mount: mounted_no_reset
#      or mount_failed (a reset cannot fix a filesystem problem).
#   1. Find exactly one 1058:2625 USB device (drive_absent / ambiguous).
#   2. Refuse if any of its block devices or partitions is mounted (in_use),
#      if it reports capacity (not_wedged: not the 0-byte signature), or if
#      its ports cannot be derived consistently from sysfs (port_mismatch).
#   3. Wait (<= ~5 min) until no SCSI command is in flight and no error
#      handling is running (quiesce_timeout), so no write queues behind a
#      pending probe.
#   4. Rung A: USBDEVFS_RESET (usbreset BBB/DDD), then authorized 0 -> 1 for a fresh
#      SCSI probe; wait (<= 4 min) for the label or a definite failure.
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
# atomically on every exit.
#
# Exit 0: already_mounted, mounted_no_reset, recovered_rung_A, recovered_rung_B.
# Exit 1: everything else.
#
# Test seam: BDR_ROOT re-roots /sys, /dev, /proc and /var/lib (commands come
# from PATH). It is IGNORED when running as uid 0 unless BDR_TEST_MODE=1 is
# also set, so a privileged run can never be redirected by its environment
# (pattern: scripts/office2/restic-backup.sh). Tests:
# tests/system/backup_drive_recovery/.
set -uo pipefail

VENDOR=1058
PRODUCT=2625
MOUNT=/mnt/backups
MOUNT_UNIT=mnt-backups.mount
LABEL=backups
POLL=5             # seconds between checks
QUIESCE_TICKS=60   # x POLL = 5 min
OUTCOME_TICKS=48   # x POLL = 4 min
PORT_OFF_SECS=5

log() { printf '[backup-drive-recover] %s\n' "$*"; }

ROOT=""
if [[ -n ${BDR_ROOT:-} ]]; then
  if [[ $(id -u) == 0 && ${BDR_TEST_MODE:-} != 1 ]]; then
    log "BDR_ROOT ignored: running as uid 0 without BDR_TEST_MODE=1; using the real system paths"
  else
    ROOT=${BDR_ROOT%/}
  fi
fi
SYS=$ROOT/sys
DEV=$ROOT/dev
PROC=$ROOT/proc
STATE_DIR=$ROOT/var/lib/backup-drive-recover
STATUS_FILE=$STATE_DIR/last.json
LABEL_PATH=$DEV/disk/by-label/$LABEL

OUTCOME=error      # overwritten by finish(); "error" survives only an unexpected exit
RUNG=""
SMART=""
USB2_FALLBACK=false
EVIDENCE=()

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

trap write_status EXIT

finish() {  # outcome exit-code
  OUTCOME=$1
  log "outcome=$1${RUNG:+ rung=$RUNG}"
  exit "$2"
}

# --- small readers ----------------------------------------------------------

rd() { local v; v=$(cat -- "$1" 2>/dev/null) || v="?"; printf '%s' "${v//$'\n'/ }"; }

real_mounted() {
  stat "$MOUNT/." >/dev/null 2>&1 || true   # fire the automount, if any
  findmnt -n -t ext4 --mountpoint "$MOUNT" >/dev/null 2>&1
}

label_present() { [[ -L $LABEL_PATH || -e $LABEL_PATH ]]; }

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

# No command in flight and no error handling running on block device $1.
quiescent() {
  local state a b
  state=$(rd "$SYS/block/$1/device/state")
  [[ $state == running || $state == offline ]] || return 1
  read -r a b 2>/dev/null < "$SYS/block/$1/inflight" || return 1
  [[ $a == 0 && $b == 0 ]]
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

add_evidence() { EVIDENCE+=("$1"); log "evidence: $1"; }

capture_evidence() {  # tag
  local tag=$1 drive blk line
  scan_drives
  if [[ ${#DRIVES[@]} -ne 1 ]]; then
    add_evidence "$tag: ${#DRIVES[@]} matching USB devices present"
    return 0
  fi
  drive=${DRIVES[0]}
  add_evidence "$tag: usb=${drive##*/} speed=$(rd "$drive/speed")M busnum=$(rd "$drive/busnum") devnum=$(rd "$drive/devnum")"
  line=$(lsusb_line "$(rd "$drive/busnum")" "$(rd "$drive/devpath")" "$(rd "$drive/devnum")")
  add_evidence "$tag: lsusb: ${line:-no matching line}"
  local any=0
  while read -r blk; do
    [[ -n $blk ]] || continue
    any=1
    add_evidence "$tag: blk=$blk size=$(rd "$SYS/block/$blk/size") state=$(rd "$SYS/block/$blk/device/state") ioerr_cnt=$(rd "$SYS/block/$blk/device/ioerr_cnt") iotmo_cnt=$(rd "$SYS/block/$blk/device/iotmo_cnt") inflight=$(rd "$SYS/block/$blk/inflight" | tr -s ' ')"
  done < <(block_devs "$drive")
  [[ $any == 1 ]] || add_evidence "$tag: no block device attached"
}

# Derive the device's port and its USB2/USB3 peer from sysfs and check they
# belong to it. Sets PORT and PEER.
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

quiesce_gate() {  # drive
  local tick blk ok
  for ((tick = 0; tick <= QUIESCE_TICKS; tick++)); do
    ok=1
    while read -r blk; do
      [[ -n $blk ]] || continue
      quiescent "$blk" || ok=0
    done < <(block_devs "$1")
    [[ $ok == 1 ]] && return 0
    [[ $tick == 0 ]] && log "waiting for in-flight I/O and error handling to finish"
    sleep "$POLL"
  done
  return 1
}

sysfs_write() {  # value path
  log "+ echo $1 > $2"
  if ! printf '%s\n' "$1" > "$2" 2>/dev/null; then
    log "WARNING: write of $1 to $2 failed"
    return 1
  fi
}

# Wait for the label (0) or a definite failure: a block device at 0 bytes with
# nothing in flight and no error handling (1). Timeout: 2. Checks only, no
# writes, so nothing queues behind a pending probe.
outcome_wait() {
  local tick blk
  for ((tick = 0; tick < OUTCOME_TICKS; tick++)); do
    sleep "$POLL"
    label_present && return 0
    scan_drives
    [[ ${#DRIVES[@]} -eq 1 ]] || continue
    while read -r blk; do
      [[ -n $blk ]] || continue
      if [[ $(rd "$SYS/block/$blk/size") == 0 ]] && quiescent "$blk"; then
        log "definite failure: $blk attached at 0 bytes and is idle"
        return 1
      fi
    done < <(block_devs "${DRIVES[0]}")
  done
  log "no outcome within $((OUTCOME_TICKS * POLL)) s"
  return 2
}

recovered() {  # rung
  local drive blk line
  scan_drives
  if [[ ${#DRIVES[@]} -eq 1 ]]; then
    drive=${DRIVES[0]}
    if [[ $(rd "$drive/speed") == 480 ]]; then
      USB2_FALLBACK=true
      log "drive came back on USB2 (480M), not SuperSpeed: counted as success, recorded as usb2_fallback"
    fi
  fi
  capture_evidence "after rung $1"
  log "+ systemctl start $MOUNT_UNIT"
  systemctl start "$MOUNT_UNIT" || log "WARNING: systemctl start $MOUNT_UNIT failed"
  real_mounted || finish mount_failed 1
  blk=""
  [[ -n ${drive:-} ]] && blk=$(block_devs "$drive" | head -n 1)
  if [[ -n $blk ]]; then
    log "+ smartctl -H -d sat /dev/$blk (diagnostic only)"
    line=$(smartctl -H -d sat "/dev/$blk" 2>&1 | grep -i 'overall-health' || true)
    SMART=${line##*: }
    SMART=${SMART:-unknown}
    log "SMART health: $SMART"
  fi
  finish "recovered_rung_$1" 0
}

# --- 0. already fine? ---------------------------------------------------------

log "start: looking for $MOUNT (USB $VENDOR:$PRODUCT, label $LABEL)"
if real_mounted; then
  finish already_mounted 0
fi
if label_present; then
  log "label $LABEL present; + systemctl start $MOUNT_UNIT"
  systemctl start "$MOUNT_UNIT" || log "WARNING: systemctl start $MOUNT_UNIT failed"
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
mapfile -t BLKS < <(block_devs "$DRIVE")
capture_evidence "before rung A"

# --- 2. guards ------------------------------------------------------------------

for blk in "${BLKS[@]}"; do
  mapfile -t names < <(printf '%s\n' "$blk"; partitions "$blk")
  for name in "${names[@]}"; do
    if awk -v d="/dev/$name" '$1 == d { found = 1 } END { exit !found }' "$PROC/mounts" 2>/dev/null; then
      log "/dev/$name is mounted; refusing to reset a device in use"
      finish in_use 1
    fi
  done
done
for blk in "${BLKS[@]}"; do
  if [[ $(rd "$SYS/block/$blk/size") != 0 ]]; then
    log "$blk reports capacity but no $LABEL label: not the 0-byte wedge, so no reset"
    finish not_wedged 1
  fi
done
derive_ports "$DRIVE" || finish port_mismatch 1

# --- 3/4. rung A ----------------------------------------------------------------

quiesce_gate "$DRIVE" || finish quiesce_timeout 1
RUNG=A
busnum=$(rd "$DRIVE/busnum")
devnum=$(rd "$DRIVE/devnum")
if [[ $busnum =~ ^[0-9]+$ && $devnum =~ ^[0-9]+$ ]]; then
  # usbutils' usbreset (Ubuntu 24.04) takes BBB/DDD, PPPP:VVVV or a product
  # name, and itself opens /dev/bus/usb/BBB/DDD for USBDEVFS_RESET. A full
  # /dev path would be taken as a product name and match nothing.
  node=$(printf '%03d/%03d' "$((10#$busnum))" "$((10#$devnum))")
  log "rung A: + usbreset $node (USBDEVFS_RESET on /dev/bus/usb/$node)"
  usbreset "$node" || log "WARNING: usbreset exited $?"
else
  log "rung A: busnum/devnum unreadable ('$busnum'/'$devnum'); skipping usbreset"
fi
sleep "$POLL"
label_present && recovered A
# The reset re-probes the device; let that finish before the next write.
scan_drives
if [[ ${#DRIVES[@]} -eq 1 ]] && quiesce_gate "${DRIVES[0]}"; then
  DRIVE=${DRIVES[0]}
  sysfs_write 0 "$DRIVE/authorized"
  sleep 1
  sysfs_write 1 "$DRIVE/authorized"
  outcome_wait && recovered A
else
  log "rung A: device not idle after usbreset; skipping the authorized cycle"
fi
capture_evidence "after rung A"

# --- 5. rung B ------------------------------------------------------------------

scan_drives
[[ ${#DRIVES[@]} -eq 1 ]] || finish needs_physical_replug 1
DRIVE=${DRIVES[0]}
derive_ports "$DRIVE" || finish port_mismatch 1
quiesce_gate "$DRIVE" || finish quiesce_timeout 1
capture_evidence "before rung B"
RUNG=B
log "rung B: port cycle ${PORT##*/} with USB2 peer ${PEER##*/}"
sysfs_write 1 "$PEER/disable"
sysfs_write 1 "$PORT/disable"
sleep "$PORT_OFF_SECS"
# Always re-enable both, whatever the disables did.
sysfs_write 0 "$PORT/disable"
sysfs_write 0 "$PEER/disable"
outcome_wait && recovered B
capture_evidence "after rung B"

finish needs_physical_replug 1
